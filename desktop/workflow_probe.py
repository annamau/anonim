"""Small fictional probe for the packaged crypto and OOXML dependencies."""
import io
import zipfile


def probe():
    from anonim_core.mappings import encrypt_mapping, decrypt_mapping
    from anonim_core.word_restore import restore_docx

    token = 'A' * 32
    marker = '[ANONIM_CASO_' + token + ']'
    mapping = {'version':1, 'case_token':token, 'pdf_sha256':'b' * 64,
               'replacements':{'PERSONA_1':'José Muñoz Peña'}}
    password = 'Prueba local de equivalencias 2026'
    encrypted = encrypt_mapping(mapping, password)
    decoded = decrypt_mapping(encrypted, password)
    if decoded != mapping or 'José'.encode() in encrypted:
        raise RuntimeError('Packaged mapping probe failed')
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w', zipfile.ZIP_DEFLATED) as package:
        package.writestr('[Content_Types].xml', '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        package.writestr('_rels/.rels', '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="r1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        package.writestr('word/document.xml', '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>'+marker+'</w:t></w:r><w:r><w:t>[PERSONA_1] · 12/11/2026 · 125,50 EUR</w:t></w:r></w:p></w:body></w:document>')
    output, report = restore_docx(stream.getvalue(), decoded)
    with zipfile.ZipFile(io.BytesIO(output)) as package:
        restored = package.read('word/document.xml').decode()
    if (report['replacements'] != 1 or 'José Muñoz Peña' not in restored
            or '125,50 EUR' not in restored or '[PERSONA_1]' in restored):
        raise RuntimeError('Packaged Word restoration probe failed')
    return {'protected_mapping':True, 'word_restoration':True}
