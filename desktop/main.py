"""Anonim executable entrypoint. Workers dispatch before any GUI imports."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile
import threading

from desktop.runtime import Lifecycle, bundle_root, case_root, configure_environment, dispatch_worker


def write_report(path, payload):
    if path:
        from anonim_core.process import private_json
        private_json(path, payload)
    if sys.stdout:
        print(json.dumps(payload, ensure_ascii=False), flush=True)


def main():
    configure_environment()
    if dispatch_worker(sys.argv[1:]):
        return
    parser = argparse.ArgumentParser(description='Anonim — procesamiento local')
    parser.add_argument('--self-test', action='store_true')
    parser.add_argument('--report', type=Path)
    parser.add_argument('--startup-report', type=Path)
    parser.add_argument('--port', type=int, default=0)
    parser.add_argument('--install-specialist-profile', action='store_true')
    parser.add_argument('--specialist-python', type=Path)
    parser.add_argument('--specialist-model', type=Path)
    args = parser.parse_args()
    from desktop.specialist_profile import ProfileError, configure, install
    if args.install_specialist_profile:
        if args.self_test or args.specialist_python is None or args.specialist_model is None:
            parser.error('Indica el entorno y el modelo local de Especialista para guardar su perfil.')
        try:
            write_report(args.report, {'specialist_profile':install(args.specialist_python, args.specialist_model)})
        except ProfileError as error:
            parser.error(str(error))
        return
    if args.specialist_python is not None or args.specialist_model is not None:
        parser.error('Usa --install-specialist-profile para guardar los dos recursos locales.')
    if args.self_test:
        from desktop.selftest import probe
        write_report(args.report, probe())
        return
    specialist_profile = configure()
    import webview
    from werkzeug.serving import WSGIRequestHandler, make_server
    from anonim_core.models import ModelPaths
    from prototipo.server import create_app

    class QuietHandler(WSGIRequestHandler):
        def log(self, *_):
            pass  # Request paths can contain case identifiers; no access log.

    root = case_root()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    root.chmod(0o700)
    directory = Path(tempfile.mkdtemp(prefix='session-', dir=root))
    app = create_app({'CASE_ROOT': directory, 'SPECIALIST_PROFILE':specialist_profile})
    paths = ModelPaths.default()
    available = paths.available()
    if not available['lite'] or not available['ocr']:
        app.extensions['cases'].close()
        import shutil
        shutil.rmtree(directory, ignore_errors=True)
        raise RuntimeError('Faltan recursos locales de Anonim. Reinstale la aplicación completa.')
    server = make_server('127.0.0.1', args.port, app, threaded=True, request_handler=QuietHandler)
    controller = Lifecycle(server, app.extensions['cases'], directory)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f'http://127.0.0.1:{server.server_port}'
    webview.settings.update(ALLOW_DOWNLOADS=True, ALLOW_FILE_URLS=False, OPEN_EXTERNAL_LINKS_IN_BROWSER=False)
    if sys.platform == 'win32':
        runtime = bundle_root() / 'resources/webview2'
        if not (runtime / 'msedgewebview2.exe').is_file():
            controller.close()
            raise RuntimeError('Falta el navegador local incluido. Reinstale Anonim.')
        webview.settings['WEBVIEW2_RUNTIME_PATH'] = str(runtime)
    window = webview.create_window('Anonim', url, width=1440, height=1000, min_size=(800, 640),
                                  text_select=True, background_color='#F5F4F0')
    window.events.closed += controller.close
    write_report(args.startup_report, {'url': url, 'pid': os.getpid(), 'frozen': bool(getattr(sys, 'frozen', False)),
                                      'resources': available, 'case_directory': str(directory),
                                      'specialist_profile':specialist_profile})
    try:
        webview.start(private_mode=True, storage_path=str(directory / 'webview'),
                      gui='edgechromium' if sys.platform == 'win32' else None,
                      localization={'global.quit': 'Salir', 'global.quitConfirmation': '¿Cerrar Anonim?'})
    finally:
        controller.close()


if __name__ == '__main__':
    main()
