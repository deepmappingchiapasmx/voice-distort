"""Rutas de VozLoca: todo vive junto al programa (carpeta del proyecto de desarrollo)."""
import os
import sys


def app_dir():
    if getattr(sys, "frozen", False):
        d = os.path.dirname(os.path.abspath(sys.executable))
        # el .exe de PyInstaller queda en <carpeta>\dist\VozLoca: usar <carpeta>
        parts = os.path.normcase(d).rstrip("\\/").split(os.sep)
        if len(parts) >= 2 and parts[-2] == "dist":
            d = os.path.dirname(os.path.dirname(d))
        return d
    return os.path.dirname(os.path.abspath(__file__))


APP_DIR = app_dir()
PROJECTS_DIR = os.path.join(APP_DIR, "Proyectos")
PROCESSED_DIR = os.path.join(APP_DIR, "Procesados")
USER_PRESETS = os.path.join(APP_DIR, "mis_presets.json")
ERROR_LOG = os.path.join(APP_DIR, "vozloca_error.log")
