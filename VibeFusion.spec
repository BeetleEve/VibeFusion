# Build with: python -m PyInstaller --noconfirm VibeFusion.spec
from pathlib import Path
import sys

root = Path(SPECPATH)
a = Analysis(
    [str(root / 'main.py')],
    pathex=[str(root)],
    binaries=[],
    datas=[(str(root / 'process_modeler' / 'assets'), 'process_modeler/assets'),
           (str(root / 'THIRD_PARTY_NOTICES.md'), '.')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets',
              'PySide6.QtQml', 'PySide6.QtQuick', 'PySide6.QtQuickWidgets'],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas,
    [], name='VibeFusion', debug=False, bootloader_ignore_signals=False,
    strip=False, upx=False, console=False, disable_windowed_traceback=False,
    version=str(root / 'packaging' / 'windows-version.txt') if sys.platform == 'win32' else None,
    icon=str(root / 'packaging' / 'VibeFusion.ico') if sys.platform == 'win32' else None,
)
