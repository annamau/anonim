"""Conservative local OOXML restoration, preserving package parts and run styles."""
import io
import posixpath
import re
from urllib.parse import unquote, urlsplit
import zipfile

from lxml import etree

from .mappings import validate_mapping

MAX_DOCX_BYTES = 10 * 1024**2
MAX_ENTRIES = 1000
MAX_EXPANDED_BYTES = 32 * 1024**2
MAX_XML_BYTES = 4 * 1024**2
W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
REL = 'http://schemas.openxmlformats.org/package/2006/relationships'
CT = 'http://schemas.openxmlformats.org/package/2006/content-types'
OFFICE = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
PACKAGE = 'http://schemas.openxmlformats.org/package/2006/relationships/'
TAG = lambda local: '{' + W + '}' + local
STORY = re.compile(r'word/(?:document|header[0-9]+|footer[0-9]+|footnotes|endnotes)\.xml\Z')
CASE_MARKER = re.compile(r'\[ANONIM_CASO_[^\]\r\n]*\]')
NUMERIC_LABEL = re.compile(r'\[[A-Z][A-Z0-9_]{0,78}_[0-9]+\]')
TOKEN_FRAGMENT = re.compile(r'\[(?:ANONIM_CASO_|[A-Z][A-Z0-9_]*$)|\b[A-Z0-9_]+_[0-9]+\]')
PASSIVE_XML_REL = {
    OFFICE + 'customXml', OFFICE + 'customXmlProps',
    'http://schemas.microsoft.com/office/2007/relationships/stylesWithEffects',
}
SAFE_REL = {
    OFFICE + name for name in ('officeDocument', 'styles', 'numbering', 'settings', 'webSettings', 'fontTable',
                              'theme', 'header', 'footer', 'footnotes', 'endnotes', 'comments', 'image',
                              'hyperlink', 'extended-properties', 'custom-properties', 'glossaryDocument')
} | {PACKAGE + 'metadata/core-properties', PACKAGE + 'metadata/thumbnail'} | PASSIVE_XML_REL
MESSAGE = 'El Word no es compatible o no corresponde a este mapa protegido.'


class WordRestoreError(ValueError):
    """Public error contains no submitted values or parser details."""


def _fail():
    raise WordRestoreError(MESSAGE) from None


def _has_token(text, replacements):
    return bool(text and replacements.search(text))


def _parse(data):
    if len(data) > MAX_XML_BYTES:
        _fail()
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False,
                             huge_tree=False, remove_blank_text=False, strip_cdata=False)
    root = etree.fromstring(data, parser)
    if root.getroottree().docinfo.doctype or any(isinstance(node, etree._Entity) for node in root.iter()):
        _fail()
    return root


def _part_path(name):
    if (not name or '\\' in name or '\x00' in name or ':' in name or name.startswith('/')
            or any(part in ('', '.', '..') for part in name.rstrip('/').split('/'))):
        _fail()
    decoded = unquote(name)
    if decoded != name:
        _part_path(decoded)
    return name


def _read_package(data):
    if not isinstance(data, bytes) or not 1 <= len(data) <= MAX_DOCX_BYTES:
        _fail()
    parts, infos = {}, []
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        if not 1 <= len(entries) <= MAX_ENTRIES or sum(item.file_size for item in entries) > MAX_EXPANDED_BYTES:
            _fail()
        seen = set()
        for item in entries:
            name = _part_path(item.filename)
            canonical = unquote(name).casefold()
            if canonical in seen or item.flag_bits & 1 or item.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                _fail()
            seen.add(canonical)
            lower = name.lower()
            if (any(term in lower for term in ('vbaproject', '/embeddings/', 'activex', 'altchunk', 'attachedtemplate'))
                    or (item.external_attr >> 16) & 0o170000 == 0o120000):
                _fail()
            if name.endswith(('.xml', '.rels')) or name == '[Content_Types].xml':
                if item.file_size > MAX_XML_BYTES:
                    _fail()
            value = archive.read(item)
            if len(value) != item.file_size:
                _fail()
            parts[name] = value
            infos.append(item)
    if not {'[Content_Types].xml', '_rels/.rels', 'word/document.xml'} <= parts.keys():
        _fail()
    return parts, infos


def _content_types(parts, roots):
    root = roots['[Content_Types].xml']
    if root.tag != '{' + CT + '}Types':
        _fail()
    defaults, overrides = {}, {}
    for node in root:
        if node.tag == '{' + CT + '}Default' and set(node.attrib) == {'Extension', 'ContentType'}:
            key, table = node.get('Extension'), defaults
            if not re.fullmatch('[a-zA-Z0-9]+', key):
                _fail()
        elif node.tag == '{' + CT + '}Override' and set(node.attrib) == {'PartName', 'ContentType'}:
            key, table = node.get('PartName'), overrides
            if not key.startswith('/') or _part_path(key[1:]) not in parts:
                _fail()
        else:
            _fail()
        value = node.get('ContentType')
        if key in table or any(term in value.lower() for term in ('macro', 'vba', 'oleobject', 'activex', 'ms-office', 'html', 'template')):
            _fail()
        table[key] = value
    if overrides.get('/word/document.xml') != 'application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml':
        _fail()
    for name in parts:
        if name.endswith('/') or name == '[Content_Types].xml':
            continue
        value = overrides.get('/' + name, defaults.get(name.rsplit('.', 1)[-1]))
        if not value:
            _fail()
        if name.endswith('.rels') and value != 'application/vnd.openxmlformats-package.relationships+xml':
            _fail()
        # An alternate main part, even under an innocent filename, is not accepted.
        if 'wordprocessingml.document.main' in value and name != 'word/document.xml':
            _fail()
        if value.endswith('+xml') or value in ('application/xml', 'text/xml'):
            if name not in roots:
                roots[name] = _parse(parts[name])


def _relationships(parts, roots, replacements):
    main = 0
    for name, root in roots.items():
        if not name.endswith('.rels'):
            continue
        if root.tag != '{' + REL + '}Relationships':
            _fail()
        if name == '_rels/.rels':
            base = ''
        else:
            folder, file = name.rsplit('/_rels/', 1) if '/_rels/' in name else ('', '')
            source = posixpath.join(folder, file[:-5])
            if not file or source not in parts:
                _fail()
            base = posixpath.dirname(source)
        seen = set()
        for node in root:
            if node.tag != '{' + REL + '}Relationship' or not {'Id', 'Type', 'Target'} <= set(node.attrib) or set(node.attrib) - {'Id', 'Type', 'Target', 'TargetMode'}:
                _fail()
            identifier, kind, target, mode = (node.get(key) for key in ('Id', 'Type', 'Target', 'TargetMode'))
            if not identifier or identifier in seen or kind not in SAFE_REL or not target or any(ord(c) < 32 for c in target):
                _fail()
            seen.add(identifier)
            if _has_token(unquote(target), replacements) or 'ANONIM_CASO_' in target:
                _fail()
            if mode == 'External':
                parsed = urlsplit(target)
                if kind != OFFICE + 'hyperlink' or parsed.scheme.lower() not in ('http', 'https', 'mailto'):
                    _fail()
                if parsed.scheme.lower() in ('http', 'https') and not parsed.hostname:
                    _fail()
            elif mode in (None, 'Internal'):
                if '\\' in target or urlsplit(target).scheme or target.startswith('/'):
                    _fail()
                resolved = posixpath.normpath(posixpath.join(base, unquote(target.split('#', 1)[0])))
                if resolved.startswith('../') or resolved not in parts:
                    _fail()
                if kind in PASSIVE_XML_REL and resolved not in roots:
                    _fail()
                if kind == OFFICE + 'officeDocument':
                    if name != '_rels/.rels' or resolved != 'word/document.xml':
                        _fail()
                    main += 1
            else:
                _fail()
    if main != 1:
        _fail()


def _validate_xml(roots, replacements):
    for name, root in roots.items():
        for node in root.iter():
            if not isinstance(node.tag, str):
                if _has_token(node.text, replacements):
                    _fail()
                continue
            local = etree.QName(node).localname
            if local in ('altChunk', 'object', 'oleObject', 'OLEObject', 'control', 'attachedTemplate'):
                _fail()
            if any(_has_token(value, replacements) for value in list(node.attrib.values()) + list(node.nsmap.values())):
                _fail()
            if node.tag == TAG('fldSimple'):
                if node.get(TAG('instr'), '').strip() not in ('PAGE', 'NUMPAGES'):
                    _fail()
            if _has_token(node.tail, replacements):
                _fail()
            if _has_token(node.text, replacements) and (not STORY.fullmatch(name) or node.tag != TAG('t')):
                _fail()


def _validate_fields(roots, tokens):
    """Only complete, unnested PAGE/NUMPAGES fields are safe to preserve."""
    for root in roots.values():
        current = None
        for node in root.iter():
            if node.tag == TAG('fldSimple'):
                if current is not None or any(child.tag in (TAG('fldSimple'), TAG('fldChar'), TAG('instrText')) for child in node.iterdescendants()):
                    _fail()
                if _has_token(''.join(node.itertext()), tokens):
                    _fail()
            elif node.tag == TAG('fldChar'):
                kind = node.get(TAG('fldCharType'))
                if kind == 'begin' and current is None:
                    current = {'instruction': [], 'text': [], 'result': False}
                elif kind == 'separate' and current is not None and not current['result']:
                    if ''.join(current['instruction']).strip() not in ('PAGE', 'NUMPAGES'):
                        _fail()
                    current['result'] = True
                elif kind == 'end' and current is not None:
                    if ''.join(current['instruction']).strip() not in ('PAGE', 'NUMPAGES') or _has_token(''.join(current['text']), tokens):
                        _fail()
                    current = None
                else:
                    _fail()
            elif node.tag == TAG('instrText'):
                if current is None or current['result']:
                    _fail()
                current['instruction'].append(node.text or '')
            elif current is not None and node.tag == TAG('t'):
                current['text'].append(node.text or '')
        if current is not None:
            _fail()


BARRIERS = {TAG(name) for name in ('tab', 'br', 'cr', 'fldChar', 'instrText', 'fldSimple', 'del', 'ins',
                                 'moveFrom', 'moveTo', 'delText', 'sym', 'drawing', 'pict', 'txbxContent')}


HIDDEN = {TAG(name) for name in ('vanish', 'webHidden', 'specVanish')}
REVISIONS = {TAG(name) for name in ('ins', 'del', 'moveFrom', 'moveTo')}


def _hidden_styles(roots):
    styles, hidden, default_hidden = {}, set(), False
    for root in roots.values():
        for style in root.iter(TAG('style')):
            identifier = style.get(TAG('styleId'))
            based = style.find(TAG('basedOn'))
            styles[identifier] = based.get(TAG('val')) if based is not None else None
            if any(node.tag in HIDDEN for node in style.iter()):
                hidden.add(identifier)
                if style.get(TAG('default')) in ('1', 'true', 'on'):
                    default_hidden = True
        for defaults in root.iter(TAG('docDefaults')):
            if any(node.tag in HIDDEN for node in defaults.iter()):
                default_hidden = True
    for _ in range(len(styles)):
        added = {identifier for identifier, base in styles.items() if base in hidden}
        if added <= hidden:
            break
        hidden.update(added)
    return hidden, default_hidden


def _hidden(node, hidden_styles, default_hidden):
    if default_hidden:
        return True
    properties = node.find(TAG('rPr') if node.tag == TAG('r') else TAG('pPr'))
    if properties is None:
        return False
    return any(child.tag in HIDDEN or (child.tag in (TAG('rStyle'), TAG('pStyle')) and child.get(TAG('val')) in hidden_styles)
               for child in properties.iter())


def _segments(paragraph, hidden_styles, default_hidden):
    segment = []
    def walk(node):
        nonlocal segment
        for child in node:
            if child.tag == TAG('p') or child.tag in BARRIERS or (child.tag == TAG('r') and _hidden(child, hidden_styles, default_hidden)):
                if segment:
                    yield segment
                    segment = []
                continue
            if child.tag == TAG('t'):
                segment.append(child)
            else:
                yield from walk(child)
    yield from walk(paragraph)
    if segment:
        yield segment


def _replace_segment(nodes, regex, replacements, marker, report):
    before = ''.join(node.text or '' for node in nodes)
    matches = list(regex.finditer(before))
    if not matches:
        return 0
    spans, offset = [], 0
    for node in nodes:
        length = len(node.text or '')
        spans.append((offset, offset + length))
        offset += length
    edits = [[] for _ in nodes]
    after, cursor, markers = [], 0, 0
    for match in matches:
        label = match.group()[1:-1]
        if match.group() == marker:
            value = ''
            markers += 1
        elif label in replacements:
            value = replacements[label]
            report['per_label'][label] += 1
            report['replacements'] += 1
        else:
            _fail()
        after.extend((before[cursor:match.start()], value))
        cursor = match.end()
        inserted = False
        for index, (start, end) in enumerate(spans):
            if end <= match.start() or start >= match.end():
                continue
            edits[index].append((max(0, match.start() - start), min(end, match.end()) - start, value if not inserted else ''))
            inserted = True
    after.append(before[cursor:])
    for node, node_edits in zip(nodes, edits):
        value = node.text or ''
        for start, end, replacement in reversed(node_edits):
            value = value[:start] + replacement + value[end:]
        node.text = value
        if value[:1].isspace() or value[-1:].isspace():
            node.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
    if len(report['previews']) < 30 and any(match.group() != marker for match in matches):
        # Bounded snippets stay only in the caller's short-lived local preview.
        report['previews'].append({'before': before[:300], 'after': ''.join(after)[:500]})
    return markers


def restore_docx(data, mapping):
    try:
        mapping = validate_mapping(mapping)
        replacements = mapping['replacements']
        parts, infos = _read_package(data)
        roots = {name: _parse(value) for name, value in parts.items() if name.endswith(('.xml', '.rels'))}
        _content_types(parts, roots)
        marker = '[ANONIM_CASO_' + mapping['case_token'] + ']'
        patterns = [re.escape('[' + label + ']') for label in replacements]
        patterns.extend((CASE_MARKER.pattern, NUMERIC_LABEL.pattern))
        regex = re.compile('|'.join(patterns))
        _relationships(parts, roots, regex)
        _validate_xml(roots, regex)
        _validate_fields(roots, regex)
        report = {'replacements': 0, 'per_label': {label: 0 for label in replacements}, 'unused_labels': [], 'previews': []}
        markers = 0
        hidden_styles, default_hidden = _hidden_styles(roots)
        for name, root in roots.items():
            if not STORY.fullmatch(name):
                continue
            for paragraph in root.iter(TAG('p')):
                if (any(ancestor.tag in REVISIONS
                        or (ancestor.tag in (TAG('r'), TAG('p')) and _hidden(ancestor, hidden_styles, default_hidden))
                        for ancestor in paragraph.iterancestors())
                        or _hidden(paragraph, hidden_styles, default_hidden)):
                    continue
                for nodes in _segments(paragraph, hidden_styles, default_hidden):
                    markers += _replace_segment(nodes, regex, replacements, marker, report)
        if not markers:
            _fail()
        # Reject hidden, unsupported, split-across-boundary or unknown tokens.
        for root in roots.values():
            for node in root.iter():
                if _has_token(node.text, regex) or _has_token(node.tail, regex):
                    _fail()
            full_text = ''.join(root.itertext())
            if _has_token(full_text, regex):
                _fail()
        # A partial token cannot silently cross a tab, break, field, paragraph or revision.
        for name, root in roots.items():
            if STORY.fullmatch(name):
                for node in root.iter(TAG('t')):
                    if TOKEN_FRAGMENT.search(node.text or ''):
                        _fail()
        report['unused_labels'] = [label for label, count in report['per_label'].items() if count == 0]
        output = io.BytesIO()
        with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
            for info in infos:
                value = parts[info.filename]
                if STORY.fullmatch(info.filename):
                    value = etree.tostring(roots[info.filename], encoding='UTF-8', xml_declaration=True)
                archive.writestr(info, value)
        result = output.getvalue()
        if len(result) > MAX_DOCX_BYTES:
            _fail()
        return result, report
    except WordRestoreError:
        raise
    except Exception:
        _fail()
