@echo off
cd /d "%~dp0"
title VozLoca - crear ejecutable e instalador

echo ============================================
echo  VozLoca Studio - generador de .exe e instalador
echo ============================================
echo.

:: Verificar entorno virtual
if not exist ".venv\Scripts\python.exe" (
  echo ERROR: Primero abre INICIAR.bat una vez para instalar todo.
  pause
  exit /b 1
)

:: Instalar/actualizar PyInstaller si hace falta
echo [1/4] Verificando PyInstaller...
".venv\Scripts\python.exe" -c "import PyInstaller" >nul 2>&1
if errorlevel 1 (
  echo Instalando PyInstaller...
  ".venv\Scripts\python.exe" -m pip install pyinstaller
  if errorlevel 1 (echo ERROR instalando PyInstaller. & pause & exit /b 1)
)

:: Limpiar builds anteriores
echo [2/4] Limpiando builds anteriores...
if exist "build" rmdir /s /q "build"
if exist "dist" rmdir /s /q "dist"

:: Crear .exe con PyInstaller
echo [3/4] Creando VozLoca.exe (esto puede tardar un par de minutos)...
".venv\Scripts\pyinstaller.exe" --noconfirm --clean VozLoca.spec
if errorlevel 1 (echo ERROR al crear el .exe. & pause & exit /b 1)

:: Verificar que el exe se creo
if not exist "dist\VozLoca.exe" (
  echo ERROR: No se encontro dist\VozLoca.exe
  pause
  exit /b 1
)

echo.
echo ============================================
echo  LISTO: dist\VozLoca.exe
echo ============================================
echo.
echo Para crear un instalador profesional (setup.exe) para Windows:
echo   1. Instala Inno Setup desde https://jrsoftware.org/is.php
echo   2. Ejecuta:  iscc VozLoca_installer.iss
echo.
echo Los proyectos y presets se guardan en la misma carpeta donde ejecutes VozLoca.exe
echo.
pause
exit /b 0
