# -*- mode: python ; coding: utf-8 -*-
"""
VozLoca Studio - PyInstaller spec file.
Genera un .exe de ventana única con todas las dependencias empaquetadas.
"""
import os
import sys
import glob

block_cipher = None

a = Analysis(
    ["vozloca.py"],
    pathex=["."],
    binaries=[],
    datas=[
        # Archivos de datos que la app necesita en tiempo de ejecución
        ("requirements.txt", "."),
        ("LEEME.md", "."),
        ("guion_ejemplo.txt", "."),
    ],
    hiddenimports=[
        "numpy",
        "numpy.core",
        "numpy.fft",
        "numpy.linalg",
        "numpy.random",
        "scipy",
        "scipy.signal",
        "scipy.ndimage",
        "sounddevice",
        "soundfile",
        "multiprocessing",
        "multiprocessing.reduction",
        "multiprocessing.spawn",
        "tkinter",
        "tkinter.ttk",
        "ctypes",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

# Agregar DLLs de scipy/sounddevice que a veces PyInstaller no detecta
try:
    import scipy
    scipy_dir = os.path.dirname(scipy.__file__)
    for root, dirs, files in os.walk(os.path.join(scipy_dir, ".libs")):
        for f in files:
            a.binaries.append((os.path.join(root, f), os.path.relpath(os.path.join(root, f), scipy_dir)))
except Exception:
    pass

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="VozLoca",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,          # ventana sin consola (pythonw)
    disabled_windowed=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,              # poner una ruta a .ico si se desea: icon="icono.ico"
    version="version.txt",  # metadatos de Windows (propiedades del archivo)
)

app = BUNDLE(
    exe,
    name="VozLoca.app",
    bundle_identifier=None,
) if sys.platform == "darwin" else None
