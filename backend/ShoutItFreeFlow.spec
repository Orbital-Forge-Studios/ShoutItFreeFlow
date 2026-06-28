# -*- mode: python ; coding: utf-8 -*-
import os
from PyInstaller.utils.hooks import collect_all

backend_dir = os.path.abspath(SPECPATH)
project_root = os.path.dirname(backend_dir)

datas = [
    (os.path.join(backend_dir, 'static'), 'static'),
    (os.path.join(backend_dir, 'assets'), 'assets'),
    (os.path.join(backend_dir, 'bin'), 'bin'),
    (os.path.join(backend_dir, 'models'), 'models'),
]
binaries = []
hiddenimports = []

for pkg in ['faster_whisper', 'ctranslate2', 'sounddevice', 'pynput', 'pystray', 'pycaw', 'comtypes', 'PIL', 'websockets', 'tkinter']:
    tmp_ret = collect_all(pkg)
    datas += tmp_ret[0]
    binaries += tmp_ret[1]
    hiddenimports += tmp_ret[2]


a = Analysis(
    ['engine.py'],
    pathex=[backend_dir],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='ShoutItFreeFlow',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
