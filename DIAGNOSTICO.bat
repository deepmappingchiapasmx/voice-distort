@echo off
cd /d "%~dp0"
title VozLoca - diagnostico
echo === Abre VozLoca mostrando los errores en esta ventana ===
if not exist ".venv\Scripts\python.exe" (
  echo Aun no esta instalado. Abre primero INICIAR.bat
  pause
  exit /b 1
)
".venv\Scripts\python.exe" --version
".venv\Scripts\python.exe" -c "import numpy, scipy, sounddevice, soundfile; print('Librerias OK'); print(sounddevice.query_devices())"
echo.
echo Abriendo VozLoca... (si algo falla, el error aparece aqui abajo)
".venv\Scripts\python.exe" vozloca.py
echo.
echo VozLoca se cerro. Si hubo un error, toma foto de esta ventana o
echo revisa el archivo vozloca_error.log en esta carpeta.
pause
