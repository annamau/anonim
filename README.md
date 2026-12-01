# Anonim desktop

Anonim reviews and redacts PDFs locally using the bundled Lite engine and Spanish OCR. Client documents and test exports stay outside this repository.

## Windows installer

Run the **Native desktop build** workflow on GitHub Actions. Supply a Microsoft fixed-version WebView2 x64 CAB URL and its SHA-256. The workflow builds Tesseract x64 with vcpkg by default. A checksum-verified Tesseract binary ZIP is optional.

A successful run uploads the Windows setup executable, its SHA-256, the bundled resource self-test, and the installed-app smoke result. The smoke installs into a temporary directory, starts the bundled WebView2 runtime, tests verified PDF export with a fictional document, and uninstalls the app.

See [desktop build details](desktop/README.md) for other build commands and third-party notices.
