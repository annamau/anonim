"""Fresh raster export: selected-region checks, never exhaustive anonymity."""
import hashlib
import io
import math
import os
from pathlib import Path
import re
import shutil
import tempfile
import zlib

from PIL import Image, ImageDraw, ImageFont
import pymupdf as fitz
from pypdf import PdfReader
from pypdf.generic import ContentStream, NumberObject, FloatObject, IndirectObject

from .ocr import recognise
from .spanish_geography import numbered_street_key
from .text import normalise_with_offsets, rule_spans


MAX_PIXELS = 25_000_000
MAX_BYTES = 256 * 1024**2
CRITICAL = {'PERSONA', 'EMPRESA', 'DNI_NIF', 'NSS', 'CUENTA', 'CODIGO', 'REFERENCIA', 'EMAIL', 'TELEFONO'}
FAILURE = 'No se ha podido verificar la exportación. Revise las regiones seleccionadas.'


def _normalise(value):
    return normalise_with_offsets(value)[0]


def _sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def _rect(value):
    if (not isinstance(value, (list, tuple)) or len(value) != 4
            or any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x)
                   for x in value)):
        raise ValueError(FAILURE)
    x0, y0, x1, y1 = value
    if not 0 <= x0 < x1 <= 1 or not 0 <= y0 < y1 <= 1:
        raise ValueError(FAILURE)
    return tuple(value)


def _validate_page(page):
    if type(page.get('index')) is not int or not 0 <= page['index'] < 50:
        raise ValueError(FAILURE)
    for key in ('width', 'height'):
        value = page.get(key)
        if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value) or value <= 0:
            raise ValueError(FAILURE)
    for region in page.get('regions', []):
        _rect(region.get('rect'))
        if (type(region.get('selected')) is not bool
                or not isinstance(region.get('value'), str)
                or not isinstance(region.get('category'), str)
                or not isinstance(region.get('label'), str)
                or re.fullmatch(r'[A-Z][A-Z0-9_]{0,79}', region['label']) is None):
            raise ValueError(FAILURE)
    image_path = Path(page.get('image_path', ''))
    if (not image_path.is_absolute() or not image_path.is_file()
            or image_path.stat().st_size > MAX_BYTES
            or not isinstance(page.get('image_sha256'), str)
            or _sha(image_path) != page['image_sha256']):
        raise ValueError(FAILURE)
    return image_path


def _load_image(path, page):
    with Image.open(path) as source:
        width, height = source.size
        if source.format != 'PNG' or width * height > MAX_PIXELS or width <= 0 or height <= 0:
            raise ValueError(FAILURE)
        # The reviewed bitmap contract is the displayed page at 200 dpi.
        if abs(width - page['width'] * 200 / 72) > 2 or abs(height - page['height'] * 200 / 72) > 2:
            raise ValueError(FAILURE)
        if source.mode == 'RGBA' or 'transparency' in source.info:
            rgba = source.convert('RGBA')
            result = Image.new('RGB', source.size, 'white')
            result.paste(rgba, mask=rgba.getchannel('A'))
            rgba.close()
            return result
        return source.convert('RGB')


def _pixel_rect(rect, size):
    width, height = size
    x0, y0, x1, y1 = rect
    return (max(0, math.floor(x0 * width) - 2), max(0, math.floor(y0 * height) - 2),
            min(width, math.ceil(x1 * width) + 2), min(height, math.ceil(y1 * height) + 2))


def _draw_label(image, box, label):
    left, top, right, bottom = box
    available = (right - left - 4, bottom - top - 4)
    text = '[' + label + ']'
    for rotated in (False, True):
        width, height = available[::-1] if rotated else available
        if min(width, height) <= 0:
            continue
        for size in range(min(36, height + 4), 19, -1):
            font = ImageFont.load_default(size=size)
            bounds = font.getbbox(text)
            tw, th = bounds[2] - bounds[0], bounds[3] - bounds[1]
            if tw > width or th > height:
                continue
            tile = Image.new('RGB', (tw + 2, th + 2), 'white')
            ImageDraw.Draw(tile).text((1 - bounds[0], 1 - bounds[1]), text, font=font, fill='black')
            if rotated:
                turned = tile.transpose(Image.Transpose.ROTATE_90)
                tile.close()
                tile = turned
            image.paste(tile, (left + (right - left - tile.width) // 2,
                               top + (bottom - top - tile.height) // 2))
            tile.close()
            return True
    return False


def _sanitise(image, regions, cover_style="white", *, tokens=False):
    selected = [region for region in regions if region['selected']]
    boxes = [_pixel_rect(region['rect'], image.size) for region in selected]
    draw = ImageDraw.Draw(image)
    # All masks precede all labels, so overlap can never reintroduce source pixels.
    for left, top, right, bottom in boxes:
        draw.rectangle((left, top, right - 1, bottom - 1), fill='white' if tokens else cover_style)
    if tokens:
        return sum(not _draw_label(image, box, region['label']) for box, region in zip(boxes, selected))
    return 0


def _number(value):
    return format(float(value), '.8f').rstrip('0').rstrip('.')


class _RasterPDF:
    """Minimal PDF writer; source objects and PNG metadata have no input route."""
    def __init__(self, path, count):
        self.stream = path.open('wb')
        self.offsets = [0] * (3 + count * 3)
        self.stream.write(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n')
        self.object(1, b'<< /Type /Catalog /Pages 2 0 R >>')
        kids = ' '.join(f'{3 + index * 3} 0 R' for index in range(count))
        self.object(2, f'<< /Type /Pages /Kids [{kids}] /Count {count} >>'.encode())

    def object(self, number, data):
        self.offsets[number] = self.stream.tell()
        self.stream.write(f'{number} 0 obj\n'.encode() + data + b'\nendobj\n')
        if self.stream.tell() > MAX_BYTES:
            raise ValueError(FAILURE)

    def page(self, position, page, image):
        number = 3 + position * 3
        width, height = _number(page['width']), _number(page['height'])
        self.object(number, (f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {width} {height}] '
                             f'/Resources << /XObject << /Im0 {number + 1} 0 R >> >> '
                             f'/Contents {number + 2} 0 R >>').encode())
        pixels = image.tobytes()
        pixel_hash = hashlib.sha256(pixels).hexdigest()
        compressed = zlib.compress(pixels, level=6)
        del pixels
        self.object(number + 1, (f'<< /Type /XObject /Subtype /Image /Width {image.width} '
                                 f'/Height {image.height} /ColorSpace /DeviceRGB /BitsPerComponent 8 '
                                 f'/Filter /FlateDecode /Length {len(compressed)} >>\nstream\n').encode()
                    + compressed + b'\nendstream')
        content = f'q\n{width} 0 0 {height} 0 0 cm\n/Im0 Do\nQ\n'.encode()
        self.object(number + 2, f'<< /Length {len(content)} >>\nstream\n'.encode() + content + b'endstream')
        return {'width': image.width, 'height': image.height, 'hash': pixel_hash,
                'points': (float(width), float(height)), 'index': page['index']}

    def finish(self):
        start = self.stream.tell()
        self.stream.write(f'xref\n0 {len(self.offsets)}\n0000000000 65535 f \n'.encode())
        for offset in self.offsets[1:]:
            self.stream.write(f'{offset:010} 00000 n \n'.encode())
        self.stream.write((f'trailer\n<< /Size {len(self.offsets)} /Root 1 0 R >>\n'
                           f'startxref\n{start}\n%%EOF\n').encode())
        self.stream.close()


def _keys(value, expected):
    if set(value.keys()) != set(expected):
        raise ValueError(FAILURE)


def _reference(value, number):
    if not isinstance(value, IndirectObject) or value.idnum != number or value.generation != 0:
        raise ValueError(FAILURE)


def _verify_structure(path, expected):
    """Independent parser rejects every object outside the fresh image-only grammar."""
    reader = PdfReader(path, strict=True)
    _keys(reader.trailer, {'/Root', '/Size'})
    count = len(expected)
    if reader.is_encrypted or len(reader.pages) != count or int(reader.trailer['/Size']) != 3 + count * 3:
        raise ValueError(FAILURE)
    object_ids = {key for generation, objects in reader.xref.items() for key in objects
                  if generation != 65535}
    if object_ids != set(range(1, 3 + count * 3)) or reader.xref_objStm:
        raise ValueError(FAILURE)
    _reference(reader.trailer.raw_get('/Root'), 1)
    catalog = reader.trailer['/Root']
    _keys(catalog, {'/Type', '/Pages'})
    if catalog['/Type'] != '/Catalog':
        raise ValueError(FAILURE)
    _reference(catalog.raw_get('/Pages'), 2)
    tree = catalog['/Pages']
    _keys(tree, {'/Type', '/Kids', '/Count'})
    if tree['/Type'] != '/Pages' or tree['/Count'] != count or len(tree['/Kids']) != count:
        raise ValueError(FAILURE)
    for position, (page, spec) in enumerate(zip(reader.pages, expected)):
        number = 3 + position * 3
        _reference(tree['/Kids'][position], number)
        _reference(page.indirect_reference, number)
        _reference(page.raw_get('/Parent'), 2)
        _reference(page.raw_get('/Contents'), number + 2)
        _keys(page, {'/Type', '/Parent', '/MediaBox', '/Resources', '/Contents'})
        if page['/Type'] != '/Page' or list(map(float, page['/MediaBox'])) != [0, 0, *spec['points']]:
            raise ValueError(FAILURE)
        resources = page['/Resources']
        _keys(resources, {'/XObject'})
        images = resources['/XObject']
        _keys(images, {'/Im0'})
        _reference(images.raw_get('/Im0'), number + 1)
        image = images['/Im0']
        _keys(image, {'/Type', '/Subtype', '/Width', '/Height', '/ColorSpace', '/BitsPerComponent', '/Filter'})
        if (image['/Type'] != '/XObject' or image['/Subtype'] != '/Image'
                or image['/Width'] != spec['width'] or image['/Height'] != spec['height']
                or image['/ColorSpace'] != '/DeviceRGB' or image['/BitsPerComponent'] != 8
                or image['/Filter'] != '/FlateDecode'):
            raise ValueError(FAILURE)
        contents = page['/Contents']
        _keys(contents, set())
        operations = ContentStream(contents, reader).operations
        if [operation for _, operation in operations] != [b'q', b'cm', b'Do', b'Q']:
            raise ValueError(FAILURE)
        if operations[0][0] or operations[3][0] or operations[2][0] != ['/Im0']:
            raise ValueError(FAILURE)
        matrix = operations[1][0]
        if (len(matrix) != 6 or any(not isinstance(x, (NumberObject, FloatObject)) for x in matrix)
                or list(map(float, matrix)) != [spec['points'][0], 0, 0, spec['points'][1], 0, 0]):
            raise ValueError(FAILURE)
        if page.extract_text():
            raise ValueError(FAILURE)


def _unmasked_ocr_words(page):
    selected = [region['rect'] for region in page.get('regions', []) if region['selected']]
    count = 0
    for word in page.get('channels', {}).get('ocr', {}).get('words', []):
        if not str(word.get('text', '')).strip():
            continue
        box = _rect(word.get('box'))
        if not any(box[0] < r[2] and box[2] > r[0] and box[1] < r[3] and box[3] > r[1] for r in selected):
            count += 1
    return count


def _selected_needles(pages):
    needles, labels = set(), set()
    for page in pages:
        for region in page.get('regions', []):
            if not region['selected']:
                continue
            labels.add(_normalise(region['label']))
            value = region['value']
            category = region['category'].upper()
            if category not in CRITICAL and not (category == 'DIRECCION' and numbered_street_key(value)):
                continue
            values = [value] + [value[span['start']:span['end']] for span in rule_spans(value)]
            needles.update(_normalise(value) for value in values if len(_normalise(value)) >= 8)
    return needles, labels


def _check_residual(text, needles, labels):
    # Remove only generated complete bracketed labels, never arbitrary substrings.
    text = re.sub(r'\[([A-Z][A-Z0-9_]{0,79})\]',
                  lambda match: '' if _normalise(match.group(1)) in labels else match.group(), text)
    normalised = _normalise(text)
    if any(value in normalised for value in needles):
        raise ValueError(FAILURE)


def _check_visible_source_residual(pages, needles):
    """Cross-check known values without requiring a second perfect OCR reading.

    Native text alone can be hidden under an existing cover. Only consider
    unmasked native words corroborated by matching displayed-page OCR text.
    This is an additional selected-value check, not exhaustive detection.
    """
    def overlaps(left, right):
        return left[0] < right[2] and left[2] > right[0] and left[1] < right[3] and left[3] > right[1]

    def same_word(left, right):
        if left == right:
            return bool(left)
        # One OCR edit is evidence only for longer words; short tokens must
        # match exactly. This never adds masks or merges different identities.
        if min(len(left), len(right)) < 4 or abs(len(left) - len(right)) > 1:
            return False
        if len(left) == len(right):
            return sum(a != b for a, b in zip(left, right)) <= 1
        if len(left) > len(right):
            left, right = right, left
        for index, (a, b) in enumerate(zip(left, right)):
            if a != b:
                return left[index:] == right[index + 1:]
        return True

    if not needles:
        return
    for page in pages:
        channels = page.get('channels', {})
        native = channels.get('native', {})
        masks = [region['rect'] for region in page.get('regions', []) if region['selected']]
        visible = [(_rect(word['box']), _normalise(word['text'])) for word in channels.get('ocr', {}).get('words', [])
                   if str(word.get('text', '')).strip()]
        uncovered = []
        for word in native.get('words', []):
            box = _rect(word['box'])
            if (not any(overlaps(box, mask) for mask in masks)
                    and any(overlaps(box, other) and same_word(_normalise(word['text']), text)
                            for other, text in visible)):
                uncovered.append((word['start'], word['end']))
        if not uncovered:
            continue
        text, offsets = normalise_with_offsets(native.get('text', ''))
        for needle in needles:
            position = 0
            while (position := text.find(needle, position)) >= 0:
                start, end = offsets[position], offsets[position + len(needle) - 1] + 1
                if any(left < end and right > start for left, right in uncovered):
                    raise ValueError(FAILURE)
                position += len(needle)


def _private_budget(directory):
    if sum(path.stat().st_size for path in directory.iterdir() if path.is_file()) > MAX_BYTES:
        raise ValueError(FAILURE)


def _remove_publication(directory):
    for path in [directory / 'reviewed.pdf', directory / 'reviewed.txt', *directory.glob('clean-*.png')]:
        if path.is_file() or path.is_symlink():
            path.unlink()


def export_case(pages, output_dir, tessdata, on_progress=None, check_cancelled=None, recognise_fn=None,
                *, cover_style="white"):
    """Publish reviewed.pdf/txt and reopened clean-{index}.png only on full success.

    Parent process owns immutable review revisions, job limits and download gating.
    Exceptions deliberately omit source strings and OCR output.
    """
    output = Path(output_dir)
    if output.is_symlink():
        raise ValueError(FAILURE)
    output.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not output.is_dir():
        raise ValueError(FAILURE)
    staging = None
    writer = None
    cancellation_error = None

    def cancel():
        nonlocal cancellation_error
        if check_cancelled:
            try:
                check_cancelled()
            except Exception as error:
                cancellation_error = error
                raise

    try:
        if cover_style not in ("black", "white"):
            _remove_publication(output)
            raise ValueError(FAILURE)
        if any(output.iterdir()):
            _remove_publication(output)
            raise ValueError(FAILURE)
        if not isinstance(pages, (list, tuple)) or not 0 < len(pages) <= 50:
            raise ValueError(FAILURE)
        if len({page['index'] for page in pages}) != len(pages):
            raise ValueError(FAILURE)
        staging = Path(tempfile.mkdtemp(prefix='.export-', dir=output))
        candidate = staging / 'reviewed.pdf'
        expected = []
        missing_labels = 0
        selected = 0
        writer = _RasterPDF(candidate, len(pages))
        for position, page in enumerate(pages):
            cancel()
            path = _validate_page(page)
            with _load_image(path, page) as image:
                # Token pixels are private and never enter the PDF writer. Both
                # rasters begin with the exact same displayed source bitmap.
                with image.copy() as token_image:
                    missing_labels += _sanitise(token_image, page.get('regions', []), tokens=True)
                    token_image.save(staging / f"tokens-{page['index']}.png", format='PNG')
                _sanitise(image, page.get('regions', []), cover_style)
                selected += sum(region['selected'] for region in page.get('regions', []))
                expected.append(writer.page(position, page, image))
            _private_budget(staging)
        writer.finish()
        writer = None
        needles, labels = _selected_needles(pages)
        _check_visible_source_residual(pages, needles)
        _verify_structure(candidate, expected)
        texts, visual_texts = [], []
        with fitz.open(candidate) as doc:
            for position, (page, spec) in enumerate(zip(pages, expected)):
                cancel()
                pdf_page = doc[position]
                images = pdf_page.get_images(full=True)
                if len(images) != 1 or pdf_page.get_text().strip():
                    raise ValueError(FAILURE)
                pixmap = fitz.Pixmap(doc, images[0][0])
                if (pixmap.width != spec['width'] or pixmap.height != spec['height']
                        or pixmap.n != 3 or pixmap.alpha or hashlib.sha256(pixmap.samples).hexdigest() != spec['hash']):
                    raise ValueError(FAILURE)
                clean = staging / f"clean-{spec['index']}.png"
                with Image.frombytes('RGB', (pixmap.width, pixmap.height), pixmap.samples) as image:
                    image.save(clean, format='PNG')
                del pixmap
                result = (recognise_fn or recognise)(clean.read_bytes(), tessdata, threads=1, timeout=60)
                if not isinstance(result, tuple) or len(result) != 2 or not isinstance(result[0], str):
                    raise ValueError(FAILURE)
                text = result[0]
                if not text.strip() and _unmasked_ocr_words(page) > 0:
                    raise ValueError(FAILURE)
                visual_texts.append(text)
                token_path = staging / f"tokens-{spec['index']}.png"
                result = (recognise_fn or recognise)(token_path.read_bytes(), tessdata, threads=1, timeout=60)
                token_path.unlink()
                if not isinstance(result, tuple) or len(result) != 2 or not isinstance(result[0], str):
                    raise ValueError(FAILURE)
                if not result[0].strip() and _unmasked_ocr_words(page) > 0:
                    raise ValueError(FAILURE)
                texts.append(result[0])
                _private_budget(staging)
                if on_progress:
                    on_progress(position + 1, len(pages))
        text = '\n\n'.join(texts)
        # The visual PDF contains no generated labels: bracketed text here
        # can only be source content and must never gain a token exemption.
        _check_residual('\n\n'.join(visual_texts), needles, set())
        _check_residual(text, needles, labels)
        (staging / 'reviewed.txt').write_text(text, encoding='utf-8')
        _private_budget(staging)
        cancel()
        report = {'verified': True, 'pages': len(pages), 'selected_regions': selected,
                  'pdf_sha256': _sha(candidate), 'cover_style': cover_style, 'checks': {'fresh_pdf': True, 'no_text_layer': True,
                  'images_match': True, 'ocr_completed': True, 'selected_values_absent': True,
                  'ia_ocr_completed': True, 'ia_selected_values_absent': True},
                  'text_available': bool(text.strip()), 'labels_without_space': missing_labels,
                  'scope': 'selected_regions_only'}
        # The parent keeps the directory unavailable until this function returns.
        for path in staging.iterdir():
            os.replace(path, output / path.name)
        return report
    except Exception:
        _remove_publication(output)
        if cancellation_error is not None:
            raise cancellation_error from None
        raise ValueError(FAILURE) from None
    finally:
        if writer is not None:
            writer.stream.close()
        if staging is not None:
            shutil.rmtree(staging, ignore_errors=True)
