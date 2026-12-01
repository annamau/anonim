# Anonim desktop

The local workflows build is `deliverables/workflows-desktop/dist/Anonim.app`. It bundles cryptography and lxml for password-protected AES-256-GCM mappings and conservative DOCX restoration; there is no document-processing API provider. `--self-test` now exercises an encrypted Spanish mapping and a real OOXML restoration as well as embedded OCR/Lite/QR resources. Mapping/prompt downloads and confirmed Word copies use the native download path. Input Word files, passwords and pending Word previews are kept in memory by this workflow; downloaded files remain where the user saves them. Existing PDF cases still use private temporary files as described below. Full evidence is in `13-local-workflows-evidence.txt`.

The native shell runs the existing loopback API at `127.0.0.1` in a private WebKit window on macOS and a bundled fixed-version WebView2 window on Windows. Lite, Spanish spaCy, Presidio checksum recognizers, ZXing, Tesseract and Spanish/English OCR data are embedded. No customer Python, Tesseract or model download is required. Build machines download public dependencies during setup.

## macOS arm64 build

Run on an arm64 Mac with Python 3.12, build-time Leptonica dependencies and `spa.traineddata` / `eng.traineddata` already available:

```sh
python3.12 -m venv deliverables/desktop/build-venv
deliverables/desktop/build-venv/bin/python -m pip install -r desktop/requirements-build.txt
deliverables/desktop/build-venv/bin/python desktop/build_tesseract_macos.py
deliverables/desktop/build-venv/bin/python desktop/build.py \
  --tesseract deliverables/desktop/tesseract-native/bin/tesseract \
  --tessdata /path/to/tessdata --native-notices deliverables/desktop/tesseract-5.5.4 \
  --output deliverables/desktop/release
```

The release output is `deliverables/desktop/release/dist/Anonim.app`. Building into this separate output preserves an already-running app in the original `deliverables/desktop/dist/` directory. Copy the whole `.app`; resources live inside it. PyInstaller recursively bundles and relocates Tesseract's non-system dylibs. The build runs the packaged executable's synthetic OCR + Lite/Presidio probe; success is written to `deliverables/desktop/release/self-test.json`. This is separate from the required actual native file → review → download acceptance flow.

The app is locally ad-hoc signed by PyInstaller, without a Developer ID signature or notarization. A downloaded copy may need macOS's explicit Open action. Signing, notarization and distribution remain release work. This build targets macOS 15+ on Apple Silicon, measured on macOS 15.7.4. All 129 bundled Mach-O files were inspected: none declares a minimum above 15.0, and no native dependency or rpath points to a developer directory. Intel and older systems are untested. The builder repeats this audit and rejects a newer native minimum or external dependency.

The pinned [official Tesseract 5.5.4 source](https://github.com/tesseract-ocr/tesseract/archive/refs/tags/5.5.4.tar.gz) has SHA-256 `a8dbf8b8c8ee427ff6ad1d99116502feaf59440af1adb893caf60a6576826cf4`. The source build explicitly targets macOS 15.0 and keeps Apache-2.0 notices. Direct Homebrew Tesseract 5.5.4 was rejected because its executable and library declare macOS 15.8.1. Optional archive/curl integrations and training tools are disabled; OCR still reads the app’s PNG raster and Spanish trained data locally. The source build measured 19.88 seconds in this session.

The rounded-background doodled A PNG, `static/brand/anonim-icon.png`, is converted into native ICNS/ICO formats without redrawing it. The embedded source hash manifest collects static files recursively, including the brand images.

The app includes `resources/notices/`: CPython license, installed package metadata/licenses, model notices and OCR dependency notices, with a manifest. Leptonica’s full BSD notice is retained from its public header where its package omits a separate license file. PyMuPDF/MuPDF declares AGPL-3.0 or Artifex commercial licensing in its included metadata/COPYING.

## Windows x64 build

Build on Windows x64 with Python 3.12, Inno Setup 6, native Tesseract with its DLLs, trained data and exact third-party notices, and Microsoft's fixed-version x64 WebView2 runtime with its redistribution terms unpacked to a folder containing `msedgewebview2.exe`:

```powershell
python -m pip install -r desktop/requirements-build.txt
python desktop/build.py --tesseract C:\inputs\ocr\tesseract.exe --tessdata C:\inputs\ocr\tessdata --webview2 C:\inputs\webview2
& 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe' desktop/windows.iss
```

The [private GitHub workflow](https://github.com/annamau/anonim/actions/workflows/desktop.yml) is manually dispatched. It requires a Microsoft fixed-version WebView2 x64 CAB URL and SHA-256. It builds Tesseract x64 with vcpkg's core features and uses the Spanish and English OCR data in the build snapshot. A Tesseract ZIP with its checksum can be supplied instead.

The workflow builds the per-user offline installer and checks the installed executable. It verifies that the bundled WebView2 runtime is running, runs Lite and OCR on a fictional native and scanned document, downloads a verified PDF, and uninstalls the application. Successful runs upload the installer, its checksum, and machine-readable test reports. This GitHub test exercises the installed app through its loopback server. A native file picker and Save dialog walkthrough on the client's Windows version remains a separate check.

## Diagnostics and optional Specialist

```sh
'/path/Anonim.app/Contents/MacOS/Anonim' --self-test --report /absolute/probe.json
'/path/Anonim.app/Contents/MacOS/Anonim' --port 8766 --startup-report /absolute/startup.json
```

The explicit startup report contains only loopback URL, PID, resource booleans and a temporary session directory; no document names, text or code payloads. It is optional. Cases live in a user-local cache (`~/Library/Caches/Anonim/cases` or `%LOCALAPPDATA%\Anonim\cases`) with a private directory for each app session. Closing the native window cancels jobs, kills child process trees, shuts down the service and removes its session directory. Forced termination may leave local temporary files. Saved downloads remain where the user chooses.

Specialist remains an optional external installation, absent from the portable Lite payload. An already-installed compatible environment and local checkpoint can be saved for double-click launches:

```sh
python -m desktop.main --install-specialist-profile \
  --specialist-python /absolute/path/to/specialist/python \
  --specialist-model /absolute/path/to/local/model
```

The same flags work on the packaged executable once it contains this profile adapter; the currently running older app is unaffected. Reopen the updated app after setup. The command validates existing files and writes only the two Specialist paths; it does not install or download models. Its JSON report contains status, without the configured paths. The model directory must contain `model.safetensors`, `config.json` and `tokenizer.json`.

The profile is `~/Library/Caches/Anonim/specialist.json` on macOS, `%LOCALAPPDATA%\Anonim\specialist.json` on Windows, or `$XDG_CACHE_HOME/Anonim/specialist.json` on Linux (default `~/.cache`). It is outside temporary case sessions, so normal case cleanup keeps it. The installer writes atomically, with file mode0600 and parent0700 on POSIX. To remove the saved selection, remove this profile file.

Explicit `ANONIM_SPECIALIST_PYTHON` and `ANONIM_SPECIALIST_MODEL` environment variables take priority. If either is present, the saved profile cannot supply the other half. Missing profiles keep Lite-only operation. Invalid profiles set no paths and return a static help message through `app.config['SPECIALIST_PROFILE']`; the server/UI can show it as the unavailable-engine detail. No developer cache is scanned or selected implicitly.

The bundle includes core worker sources for the external interpreter. Lite and OCR paths in a frozen app always use embedded resources; the profile accepts no Lite/OCR settings. A configured local profile does not make the portable customer bundle contain Specialist.

## Source references

- [pywebview native engines](https://pywebview.flowrl.com/guide/web_engine.html): macOS uses system WKWebView; Windows supports fixed WebView2 runtime paths through [settings](https://pywebview.flowrl.com/api/).
- [pywebview freezing](https://pywebview.flowrl.com/guide/freezing.html) recommends py2app for macOS. This project uses PyInstaller only after measuring its actual Mac build and embedded probes; the recipe alone is not acceptance evidence.
- [PyInstaller runtime](https://pyinstaller.org/en/stable/runtime-information.html) and [spec files](https://pyinstaller.org/en/stable/spec-files.html) define embedded paths, binary dependency discovery and UTF-8 interpreter options.
