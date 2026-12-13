# Changelog

Las fechas usan el formato `AAAA-MM-DD`.

## [2.0.0] — 2026-12-13

### Añadido
- **Expander** (`dsp.Expander`) y **De-clipper** (`dsp.DeClipper`) en la cadena de limpieza, con controles en la ventana de *Limpieza* (umbral y ratio del expander; cantidad del de-clipper). Desactivados por defecto.
- **Copias de seguridad rotativas**: hasta 5 copias con marca de tiempo (`proyecto.vozloca.bak.AAAAMMDD_HHMMSS`) tras cada guardado.
- **Menú Ayuda**: *Acerca de VozLoca Studio…* e *Información del sistema y audio*.
- `paths.sessions_dir()` y `paths.icon_path()`.
- Archivos de empaquetado: `VozLoca.spec` (PyInstaller), `version.txt` (metadatos de Windows) y `VozLoca_installer.iss` (borrador de Inno Setup).
- `RESUMEN_MEJORAS.md` con el análisis y las mejoras de esta versión.

### Corregido
- `CREAR_EXE.bat` usaba opciones de PyInstaller incompatibles con un `.spec`; ahora usa `VozLoca.spec` y comprueba que se generó `dist\VozLoca.exe`.
- Posición de la rejilla de los controles de zumbido eléctrico en la ventana de *Limpieza*.
- Detección de la carpeta de la aplicación al ejecutarse como .exe de PyInstaller.

## Publicación inicial
- Código publicado como proyecto open source (MIT) con guía de instalación paso a paso y capturas.
