"""Memory-only, fixed-deadline restoration owned by an existing browser session."""
import hashlib
import secrets
import time

from anonim_core.mappings import MAX_ENVELOPE_BYTES, decrypt_mapping
from anonim_core.word_restore import MAX_DOCX_BYTES, restore_docx

TTL = 300
MESSAGE = 'No se pudo restaurar el Word. Compruebe el mapa, la contraseña y el documento (.docx hasta 10 MiB).'


def invalidate(session):
    session['epoch'] = secrets.token_hex(16)
    session['restoration'] = None


def expire_preview(session):
    preview = session.get('restoration')
    deadline = session.get('restoration_deadline')
    if deadline is not None and time.monotonic() >= deadline:
        invalidate(session)
        session.pop('restoration_deadline', None)
    return session.get('restoration')


def begin(store, sid):
    with store.lock:
        store.get(sid)
        session = store.sessions[sid]
        invalidate(session)  # Failed or busy attempts also discard the earlier preview.
        if not store.job.acquire(blocking=False):
            from .state import StateError
            raise StateError('Hay otro proceso local en curso.')
        session['restoration_deadline'] = time.monotonic() + TTL
        return session, session['epoch']


def prepare(store, sid, session, epoch, mapping, password, word):
    """Caller admits the global job BEFORE reading multipart inputs."""
    from .state import StateError
    try:
        if not mapping or not word or len(mapping) > MAX_ENVELOPE_BYTES or len(word) > MAX_DOCX_BYTES:
            raise ValueError(MESSAGE)
        try:
            payload = decrypt_mapping(mapping, password)
            output, report = restore_docx(word, payload)
            if len(output) > MAX_DOCX_BYTES:
                raise ValueError(MESSAGE)
        except Exception:
            raise ValueError(MESSAGE) from None
        with store.lock:
            store.expire()
            expire_preview(session)
            if (store.sessions.get(sid) is not session or session['epoch'] != epoch
                    or store.closed.is_set()):
                raise StateError('La vista previa ya no está vigente.')
            token = secrets.token_urlsafe(32)
            session['restoration'] = {'token': token, 'data': output, 'report': report,
                'sha256': hashlib.sha256(output).hexdigest(), 'confirmed': False}
            return {'token': token, 'report': report, 'expires_in': TTL}
    finally:
        store.job.release()


def checked(store, sid, token):
    from .state import StateError
    store.get(sid)
    value = expire_preview(store.sessions[sid])
    if not value or not isinstance(token, str) or not secrets.compare_digest(token, value['token']):
        raise StateError('La vista previa ya no está vigente.')
    if hashlib.sha256(value['data']).hexdigest() != value['sha256']:
        invalidate(store.sessions[sid])
        raise StateError('La vista previa ha cambiado. Vuelva a prepararla.')
    return value
