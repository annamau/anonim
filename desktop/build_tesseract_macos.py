"""Build the official pinned OCR release with a measured macOS 15 target."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import time
import urllib.request

URL = 'https://github.com/tesseract-ocr/tesseract/archive/refs/tags/5.5.4.tar.gz'
SHA256 = 'a8dbf8b8c8ee427ff6ad1d99116502feaf59440af1adb893caf60a6576826cf4'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=Path('deliverables/desktop'))
    parser.add_argument('--dependency-prefix', type=Path, default=Path('/opt/homebrew'))
    args = parser.parse_args()
    if sys.platform != 'darwin':
        raise SystemExit('This OCR source build requires a native arm64 Mac')
    if os.uname().machine != 'arm64':
        raise SystemExit('This recipe targets arm64; Intel requires a separate native build')
    started = time.monotonic()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    archive = output / 'tesseract-5.5.4.tar.gz'
    if not archive.is_file():
        urllib.request.urlretrieve(URL, archive)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA256:
        raise SystemExit('Official source archive hash mismatch')
    with tarfile.open(archive) as source:
        source.extractall(output, filter='data')
    tools = Path(sys.executable).parent
    cmake, ninja = tools / 'cmake', tools / 'ninja'
    if not cmake.is_file() or not ninja.is_file():
        raise SystemExit('Install desktop/requirements-build.txt in this Python environment')
    install = output / 'tesseract-native'
    build = output / 'tesseract-build'
    command = [str(cmake), '-S', str(output / 'tesseract-5.5.4'), '-B', str(build), '-G', 'Ninja',
               f'-DCMAKE_MAKE_PROGRAM={ninja}', '-DCMAKE_BUILD_TYPE=Release',
               '-DCMAKE_OSX_DEPLOYMENT_TARGET=15.0', '-DCMAKE_OSX_ARCHITECTURES=arm64',
               f'-DCMAKE_INSTALL_PREFIX={install}', f'-DCMAKE_INSTALL_RPATH={install / "lib"}',
               f'-DCMAKE_PREFIX_PATH={args.dependency_prefix}', '-DBUILD_SHARED_LIBS=ON',
               '-DBUILD_TRAINING_TOOLS=OFF', '-DBUILD_TESTS=OFF', '-DGRAPHICS_DISABLED=ON',
               '-DOPENMP_BUILD=OFF', '-DENABLE_NATIVE=OFF', '-DDISABLE_ARCHIVE=ON', '-DDISABLE_CURL=ON']
    subprocess.run(command, check=True)
    subprocess.run([str(cmake), '--build', str(build), '--parallel', '6'], check=True)
    subprocess.run([str(cmake), '--install', str(build)], check=True)
    print(f'OCR source build completed in {time.monotonic() - started:.2f}s: {install / "bin/tesseract"}')


if __name__ == '__main__':
    main()
