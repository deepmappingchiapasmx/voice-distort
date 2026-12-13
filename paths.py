"""Rutas de VozLoca: todo vive junto al programa (carpeta del proyecto de desarrollo)."""
import os
import sys


def app_dir():
    """Devuelve la carpeta base de la aplicacion.
    - En desarrollo: la carpeta que contiene este archivo.
    - En .exe (PyInstaller): la carpeta padre de dist (donde esta el exe),
      o la carpeta del exe si no sigue esa estructura."""
    if getattr(sys, "frozen", False):
        d = os.path.dirname(os.path.abspath(sys.executable))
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

# Carpetas de sesiones de podcast (dentro del proyecto activo)
def sessions_dir(project_folder):
    return os.path.join(project_folder, "sesiones")

# Ruta al icono de la app (opcional)
def icon_path():
    return os.path.join(APP_DIR, "icono.ico")
