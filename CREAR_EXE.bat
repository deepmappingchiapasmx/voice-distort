@echo off
cd /d "%~dp0"
title VozLoca - crear .exe
if not exist ".venv\Scripts\python.exe" (
  echo Primero abre INICIAR.bat una vez para instalar todo.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m pip install pyinstaller
".venv\Scripts\pyinstaller.exe" --noconfirm --clean --windowed --name VozLoca vozloca.py
if errorlevel 1 (echo ERROR al crear el .exe & pause & exit /b 1)
echo.
echo Listo: dist\VozLoca\VozLoca.exe
echo (los proyectos y presets se guardan en esta misma carpeta)
pause
