"""Explicit optional local Specialist paths; no discovery, downloads or Lite overrides."""
import json
import os
from pathlib import Path
import tempfile

KEYS = {'specialist_python', 'specialist_model'}
ENV_KEYS = {'ANONIM_SPECIALIST_PYTHON', 'ANONIM_SPECIALIST_MODEL'}
MISSING_MESSAGE = 'Especialista necesita una instalación local adicional. Configura su perfil y vuelve a abrir Anonim.'
INVALID_MESSAGE = 'El perfil local de Especialista está incompleto. Vuelve a configurarlo y abre Anonim de nuevo.'


class ProfileError(ValueError):
    pass


def profile_path():
    from desktop.runtime import case_root
    return case_root().parent / 'specialist.json'


def validated(values):
    if not isinstance(values, dict) or set(values) != KEYS:
        raise ProfileError(INVALID_MESSAGE)
    if any(not isinstance(value, str) or not value or '\0' in value for value in values.values()):
        raise ProfileError(INVALID_MESSAGE)
    python, model = Path(values['specialist_python']), Path(values['specialist_model'])
    if not python.is_absolute() or not model.is_absolute():
        raise ProfileError(INVALID_MESSAGE)
    if not python.is_file() or (os.name == 'posix' and not os.access(python, os.X_OK)):
        raise ProfileError(INVALID_MESSAGE)
    if not all((model / name).is_file() for name in ['model.safetensors', 'config.json', 'tokenizer.json']):
        raise ProfileError(INVALID_MESSAGE)
    return {'specialist_python':str(python), 'specialist_model':str(model)}


def configure(path=None, *, environ=None):
    environment = os.environ if environ is None else environ
    if ENV_KEYS.intersection(environment):
        try:
            validated({'specialist_python':environment.get('ANONIM_SPECIALIST_PYTHON'),
                       'specialist_model':environment.get('ANONIM_SPECIALIST_MODEL')})
        except (ProfileError, OSError):
            return {'status':'invalid', 'message':INVALID_MESSAGE}
        return {'status':'explicit', 'message':''}
    path = Path(path) if path is not None else profile_path()
    try:
        if not path.exists():
            return {'status':'missing', 'message':MISSING_MESSAGE}
        with path.open('r', encoding='utf-8') as handle:
            text = handle.read(16385)
        if len(text) > 16384:
            raise ProfileError(INVALID_MESSAGE)
        values = validated(json.loads(text))
    except (OSError, ValueError, TypeError):
        return {'status':'invalid', 'message':INVALID_MESSAGE}
    environment.update(ANONIM_SPECIALIST_PYTHON=values['specialist_python'],
                       ANONIM_SPECIALIST_MODEL=values['specialist_model'])
    return {'status':'configured', 'message':''}


def install(python, model, *, path=None):
    try:
        values = validated({'specialist_python':os.fspath(python), 'specialist_model':os.fspath(model)})
    except (OSError, TypeError):
        raise ProfileError(INVALID_MESSAGE) from None
    path = Path(path) if path is not None else profile_path()
    temporary = None
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.parent.chmod(0o700)
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', prefix='.specialist-',
                                         dir=path.parent, delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(values, handle, ensure_ascii=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except OSError:
        raise ProfileError('No se pudo guardar el perfil local de Especialista. Comprueba los permisos y vuelve a intentarlo.') from None
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
    return {'status':'configured', 'message':''}
