"""Score the local Lite app against predeclared synthetic PDF fields."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import platform
import subprocess
import time
import unicodedata
from urllib.parse import urlsplit

import numpy as np
import pymupdf as fitz
from PIL import Image
from pypdf import PdfReader
import requests


class Pilot:
    def __init__(self, report, *, allow_source=False):
        url = urlsplit(report['url'])
        if url.scheme != 'http' or url.hostname != '127.0.0.1' or not url.port:
            raise ValueError('Provide an application startup report with a local loopback URL')
        if not report['frozen'] and not allow_source:
            raise ValueError('Use --allow-source explicitly to test an unpackaged build')
        self.base = f'http://127.0.0.1:{url.port}'
        self.session = requests.Session()
        self.session.trust_env = False
        self.request('GET', '/')
        config = self.request('GET', '/api/config').json()
        if not config['engines']['lite']['available'] or not config['ocr_available']:
            raise RuntimeError('The packaged Lite or OCR resource is unavailable')
        self.session.headers['X-Anonim-Token'] = config['token']

    def request(self, method, path, **kwargs):
        response = self.session.request(method, self.base + path, timeout=30, **kwargs)
        response.raise_for_status()
        return response

    def state(self):
        return self.request('GET', '/api/status').json()

    def wait(self, *states):
        end = time.monotonic() + 100
        while time.monotonic() < end:
            status = self.state()
            if status['state'] in {*states, 'failed'}:
                return status
            time.sleep(.25)
        raise TimeoutError(f'Case did not reach {states}')

    @staticmethod
    def token(status):
        return {key: status[key] for key in ('document_id', 'revision')}

    def analyse(self, path):
        with path.open('rb') as pdf:
            self.request('POST', '/api/analyze', files={'pdf': (path.name, pdf, 'application/pdf')},
                         data={'engine': 'lite', 'threads': '1'})
        return self.wait('ready')

    def change(self, status, **operation):
        return self.request('POST', '/api/region', json=self.token(status) | operation).json()

    def clear(self):
        status = self.state()
        if status.get('document_id'):
            self.request('DELETE', '/api/document', json=self.token(status))
            self.wait('empty')

    def images(self, status):
        return [image_array(self.request('GET', f'/api/page/{page["index"]}',
                                        params=self.token(status)).content) for page in status['pages']]

    def export(self, status, style):
        if not any(r['selected'] for page in status['pages'] for r in page['regions']):
            return {'state': 'no_marks'}, None
        for page in status['pages']:
            self.request('POST', '/api/review', json=self.token(status) | {
                'page': page['index'], 'ocr_confirmed': True,
            })
        self.request('POST', '/api/export', json=self.token(status) | {'cover_style': style})
        result = self.wait('verified')
        if result['state'] != 'verified':
            return result, None
        return result, self.request('GET', '/api/download/pdf', params=self.token(result)).content


def image_array(data):
    with Image.open(io.BytesIO(data)) as image:
        return np.asarray(image.convert('RGB'))


def bounds(rect, image):
    height, width = image.shape[:2]
    left, top, right, bottom = rect
    return (slice(max(0, round(top*height)), min(height, round(bottom*height))),
            slice(max(0, round(left*width)), min(width, round(right*width))))


def field_scores(annotations, originals, *, selections=None, exported=None, style='white'):
    coverage = []
    for field in annotations:
        source = originals[field['page']]
        roi = bounds(field['rect'], source)
        original = source[roi]
        foreground = original.mean(axis=2) < 160
        count = int(foreground.sum())
        row = {key: field[key] for key in ('page', 'kind', 'field')}
        if count < 10:
            coverage.append(row | {'verdict': 'ink_not_measurable'})
            continue
        if exported is None:
            edited = np.zeros(source.shape[:2], dtype=bool)
            for region in selections[field['page']]['regions']:
                if region['selected']:
                    edited[bounds(region['rect'], source)] = True
            changed = edited[roi]
        else:
            output = exported[field['page']][roi]
            if field['kind'] == 'remove':
                changed = (output.min(axis=2) >= 245 if style == 'white' else output.max(axis=2) <= 10)
            else:
                changed = np.max(np.abs(original.astype(np.int16)-output), axis=2) > 24
        fraction = float(changed[foreground].mean())
        result = (('covered' if fraction >= .995 else 'missed_or_partial') if field['kind'] == 'remove'
                  else ('touched' if fraction > .01 else 'preserved'))
        coverage.append(row | {'verdict': result, 'edited_ink_pct': round(100*fraction, 2)})
    return coverage


def folded(value):
    return ''.join(char for char in unicodedata.normalize('NFKD', value.casefold()) if char.isalnum())


def independent_audit(data, expected, originals, style, tessdata):
    reader = PdfReader(io.BytesIO(data), strict=True)
    root = reader.trailer['/Root']
    active = sorted(key for key in ('/AcroForm', '/OpenAction', '/AA', '/Names', '/Metadata') if key in root)
    images, transcripts, structural = [], [], []
    if len(reader.pages) != expected['pages'] or active:
        structural.append('page count or root properties')
    with fitz.open(stream=data, filetype='pdf') as pdf:
        if len(pdf) != len(originals) or pdf.embfile_count():
            structural.append('page count or embedded file')
        for ordinal, page in enumerate(pdf):
            if page.get_text().strip() or '/Annots' in reader.pages[ordinal] or '/AA' in reader.pages[ordinal]:
                structural.append(f'page {ordinal+1} carries text, annotations or active actions')
            entries = page.get_images(full=True)
            if len(entries) != 1:
                raise ValueError(f'Page {ordinal+1} is not a single-image PDF')
            image = pdf.extract_image(entries[0][0])['image']
            pixels = image_array(image)
            if pixels.shape != originals[ordinal].shape:
                raise ValueError(f'Pixel dimensions changed on page {ordinal+1}')
            images.append(pixels)
            # Render the whole delivered page independently of the embedded bitmap.
            rendered = page.get_pixmap(dpi=200, alpha=False).tobytes('png')
            result = subprocess.run(['tesseract', 'stdin', 'stdout', '--tessdata-dir', str(tessdata),
                                     '-l', 'spa+eng', '--psm', '11'], input=rendered, capture_output=True,
                                    check=True, timeout=35)
            transcripts.append(folded(result.stdout.decode()))
    leakage = [{'page': field['page'], 'field': field['field']} for field in expected['annotations']
               if field['kind'] == 'remove' and len(folded(field['value'])) >= 5
               and folded(field['value']) in transcripts[field['page']]]
    metadata = b'FICTICIO-METADATOS-E8P1' in data or b'FICTICIO-ADJUNTO-Z7C5' in data or b'FICTICIO-COMENTARIO-Q9K2' in data
    return {'structure_ok': not structural and not metadata, 'structural_failures': structural,
            'hidden_fixture_marker_found': metadata, 'ocr_visible_sensitive': leakage,
            'fields': field_scores(expected['annotations'], originals, exported=images, style=style)}


def audit_text(data, annotations):
    content = folded(data.decode('utf-8'))
    by_value = {(field['kind'], folded(field['value'])): field['field'] for field in annotations}
    return [
        {'kind': kind, 'field': label, 'literal_found': value in content}
        for (kind, value), label in by_value.items() if len(value) >= 5
    ]


def evaluate(pilot, expected, inputs, exports, tessdata):
    path = inputs / expected['file']
    original_hash = hashlib.sha256(path.read_bytes()).hexdigest()
    if original_hash != expected['sha256']:
        raise ValueError(f'Input checksum mismatch: {path.name}')
    row = {'file': path.name, 'pages': expected['pages'], 'layout': expected['layout']}
    status = pilot.analyse(path)
    row['analysis'] = status['state']
    if status['state'] == 'failed':
        return row | {'error': status.get('error')}
    if len(status['pages']) != expected['pages']:
        raise ValueError('Analyzed page count disagrees with fixture')
    row['suggested_regions'] = sum(r['selected'] for page in status['pages'] for r in page['regions'])
    if not expected['annotations']:
        return row | {'blank_form_review': [
            {'page': page['index'], 'category': region['category'], 'value': region['value']}
            for page in status['pages'] for region in page['regions'] if region['selected']]}
    originals = pilot.images(status)
    row['suggestion_fields'] = field_scores(expected['annotations'], originals, selections=status['pages'])
    for pass_name, style in [('automatic', 'white'), ('reviewed', 'black')]:
        if pass_name == 'reviewed':
            status = pilot.state()
            for page in status['pages']:
                ids = [region['id'] for region in page['regions']]
                if ids:
                    status = pilot.change(status, op='delete_many', page=page['index'], ids=ids)
            for field in expected['annotations']:
                if field['kind'] == 'remove':
                    # A review action with a small margin around the predeclared box.
                    a, b, c, d = field['rect']
                    box = [max(0, a-.0015), max(0, b-.0015), min(1, c+.0015), min(1, d+.0015)]
                    status = pilot.change(status, op='add', page=field['page'], category='OTRO', rect=box)
            pilot.images(status)
        result, data = pilot.export(status, style)
        checks = {'state': result['state'], 'error': result.get('error')}
        if data:
            exported = exports / pass_name / path.name
            exported.parent.mkdir(parents=True, exist_ok=True)
            exported.write_bytes(data)
            checks.update(independent_audit(data, expected, originals, style, tessdata))
            if result['export']['text_available']:
                transcript = pilot.request('GET', '/api/download/text', params=pilot.token(result)).content
                exported.with_suffix('.txt').write_bytes(transcript)
                checks['text_literal_checks'] = audit_text(transcript, expected['annotations'])
        row[pass_name] = checks
    row['source_unchanged'] = hashlib.sha256(path.read_bytes()).hexdigest() == original_hash
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--startup', type=Path, required=True)
    parser.add_argument('--tessdata', type=Path, required=True)
    parser.add_argument('--allow-source', action='store_true', help='Permit benchmarking a development server')
    parser.add_argument('--output-folder', type=Path, help='Save this run separately from earlier results')
    parser.add_argument('--synthetic-only', action='store_true', help='Exercise only the annotated generated documents')
    args = parser.parse_args()
    raw = (args.folder / 'expected.json').read_bytes()
    expected = json.loads(raw)
    if args.synthetic_only:
        expected = [case for case in expected if case['annotations']]
    startup = json.loads(args.startup.read_text())
    pilot = Pilot(startup, allow_source=args.allow_source)
    output = args.output_folder or args.folder
    output.mkdir(parents=True, exist_ok=True)
    results = []
    for item in expected:
        try:
            row = evaluate(pilot, item, args.folder / 'inputs', output / 'exports', args.tessdata)
        except (ValueError, requests.RequestException, TimeoutError, subprocess.SubprocessError) as error:
            row = {'file': item['file'], 'analysis': 'harness_error', 'error': str(error)}
        finally:
            pilot.clear()
        results.append(row)
        print(json.dumps({key: row.get(key) for key in ('file', 'analysis', 'suggested_regions')}
                         | {mode: row.get(mode, {}).get('state') for mode in ('automatic', 'reviewed')}
                         | {'error': row.get('error')}, ensure_ascii=False), flush=True)
    system = platform.system()
    platform_label = 'macOS' if system == 'Darwin' else system
    build = 'frozen pilot' if startup['frozen'] else 'source'
    (output / 'results.json').write_text(json.dumps({
        'expected_sha256': hashlib.sha256(raw).hexdigest(), 'engine': 'lite',
        'platform': f'{platform_label} {build}', 'synthetic_only': args.synthetic_only,
        'cases': results,
    }, ensure_ascii=False, indent=2)+'\n')
    if any(row['analysis'] == 'harness_error' for row in results):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
