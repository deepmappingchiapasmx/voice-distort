@echo off
cd /d "%~dp0"
title VozLoca Studio
if exist ".venv\Scripts\pythonw.exe" goto run

echo ============================================
echo  VozLoca Studio - preparacion (solo 1 vez)
echo ============================================
set "PY="
if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set PY="%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" set PY="%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" set PY="%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
if not defined PY (where py >nul 2>&1 && set "PY=py -3")
if not defined PY (
  echo No encontre Python. Instala Python 3.12 desde https://www.python.org
  echo y marca la casilla "Add Python to PATH". Luego vuelve a abrir este archivo.
  pause
  exit /b 1
)
echo Creando entorno con %PY% ...
%PY% -m venv .venv
if errorlevel 1 (echo ERROR creando el entorno de Python. & pause & exit /b 1)
echo Instalando librerias (necesita internet, tarda 1-3 minutos)...
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
  echo ERROR instalando librerias. Revisa tu conexion a internet y vuelve a intentar.
  rmdir /s /q .venv
  pause
  exit /b 1
)
echo Listo.

:run
start "" ".venv\Scripts\pythonw.exe" "%~dp0vozloca.py"
exit /b 0
