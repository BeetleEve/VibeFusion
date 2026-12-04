"""Build the standalone Windows executable with the checked-in PyInstaller spec."""
from pathlib import Path
import hashlib
import struct
import subprocess
import sys

from PySide6.QtCore import QBuffer, QIODevice, QRect
from PySide6.QtGui import QImage, QPainter

ROOT = Path(__file__).resolve().parents[1]


def create_icon():
    original = QImage(str(ROOT / 'process_modeler/assets/icons/app.png'))
    if original.isNull():
        raise RuntimeError('Application icon not found')
    chunks = []
    for size in (16, 32, 48, 256):
        canvas = QImage(size, size, QImage.Format_ARGB32)
        canvas.fill(0)
        painter = QPainter(canvas)
        painter.drawImage(QRect(0, 0, size, size), original)
        painter.end()
        buffer = QBuffer()
        buffer.open(QIODevice.WriteOnly)
        canvas.save(buffer, 'PNG')
        chunks.append((size, bytes(buffer.data())))
    offset = 6 + 16 * len(chunks)
    directory = bytearray(struct.pack('<HHH', 0, 1, len(chunks)))
    for size, data in chunks:
        directory += struct.pack('<BBBBHHII', size % 256, size % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    path = ROOT / 'packaging/VibeFusion.ico'
    path.write_bytes(directory + b''.join(data for _, data in chunks))


def main():
    if sys.platform != 'win32':
        raise SystemExit('The Windows executable must be built on Windows.')
    create_icon()
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', str(ROOT / 'VibeFusion.spec')], cwd=ROOT, check=True)
    exe = ROOT / 'dist/VibeFusion.exe'
    digest = hashlib.file_digest(exe.open('rb'), 'sha256').hexdigest()
    (ROOT / 'dist/SHA256SUMS.txt').write_text(f'{digest}  VibeFusion.exe\n', encoding='utf-8')
    print(f'Built {exe} ({exe.stat().st_size:,} bytes)')


if __name__ == '__main__':
    main()
