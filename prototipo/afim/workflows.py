"""Verified-revision mapping generation; no plaintext mapping is persisted."""
import copy
import hashlib
import os
import secrets

from anonim_core.mappings import encrypt_mapping, make_mapping, mapping_candidates

ARTIFACTS = {'pdf': ('reviewed.pdf', 'application/pdf', 'afim-revisado.pdf'),
             'text': ('reviewed.txt', 'text/plain; charset=utf-8', 'afim-revisado.txt'),
             'mapping': ('mapping.anonim', 'application/octet-stream', 'afim-mapa.anonim'),
             'prompt': ('prompt.txt', 'text/plain; charset=utf-8', 'afim-instrucciones.txt')}


def verified(store, sid, payload):
    case = store.checked(sid, payload)
    # Independently validate BOTH verified export inputs each time.
    store.artifact(sid, case.id, case.revision, 'pdf')
    store.artifact(sid, case.id, case.revision, 'text', allow_empty=True)
    return case


def candidates(store, sid, payload):
    with store.lock:
        case = verified(store, sid, payload)
        return {'candidates': mapping_candidates(case.pages), 'pdf_sha256': case.artifact_hashes['pdf']}


def prepare_mapping(store, sid, payload):
    from .state import StateError
    with store.lock:
        case = verified(store, sid, payload)
        if payload.get('mapping_reviewed') is not True:
            raise StateError('Confirme la revisión de todos los valores del mapa.', 422)
        if case.workflow_busy or not store.job.acquire(blocking=False):
            raise StateError('Hay otro proceso local en curso.')
        case.workflow_busy = True
        revision, directory = case.revision, case.export_directory
        snapshot = copy.deepcopy(case.pages)
        hashes = {kind: case.artifact_hashes[kind] for kind in ('pdf', 'text')}
        # Existing generation becomes unavailable immediately, including failed attempts.
        for kind in ('mapping', 'prompt'):
            case.artifact_hashes.pop(kind, None)
            (directory / ARTIFACTS[kind][0]).unlink(missing_ok=True)
    try:
        try:
            token = secrets.token_hex(16).upper()
            mapping = make_mapping(snapshot, token, hashes['pdf'], payload.get('replacements'))
            encrypted = encrypt_mapping(mapping, payload.get('password'))
        except Exception:
            raise ValueError('No se pudo preparar el mapa. Revise los valores y use una contraseña de 12 a 1024 caracteres.') from None
        with store.lock:
            if (not store.current(sid, case) or case.revision != revision
                    or case.export_directory != directory or case.verified_revision != revision):
                raise StateError('El documento ha cambiado. Vuelva a preparar el mapa.')
            verified(store, sid, {'document_id':case.id, 'revision':revision})
            if any(case.artifact_hashes.get(kind) != digest for kind, digest in hashes.items()):
                raise StateError('La copia verificada ha cambiado.')
            # Read only the verified OCR companion; never source/native text.
            redacted = (directory / 'reviewed.txt').read_bytes()
            if hashlib.sha256(redacted).hexdigest() != hashes['text']:
                store._invalidate_export(case)
                raise StateError('La copia verificada ha cambiado.')
            prompt = (f'[ANONIM_CASO_{token}]\nConserve exactamente el marcador de caso y las etiquetas entre corchetes en el Word.\n\n'.encode('utf-8') + redacted)
            written = []
            try:
                for kind, data in (('mapping', encrypted), ('prompt', prompt)):
                    path = directory / ARTIFACTS[kind][0]
                    with open(path, 'xb') as handle:
                        os.chmod(path, 0o600)
                        handle.write(data)
                    written.append(path)
                # Authenticate originals again immediately before publication.
                verified(store, sid, {'document_id':case.id, 'revision':revision})
                case.artifact_hashes.update(mapping=hashlib.sha256(encrypted).hexdigest(), prompt=hashlib.sha256(prompt).hexdigest())
            except Exception:
                for path in written:
                    path.unlink(missing_ok=True)
                raise
    finally:
        with store.lock:
            case.workflow_busy = False
        store.job.release()
    return store.status(sid)
