@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo Primera ejecucion: preparando Python dentro de esta carpeta...
  py -3 -m venv .venv
  if errorlevel 1 goto :python_error
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 goto :install_error
)

".venv\Scripts\python.exe" -m software --images "..\muestra\imagenes"
if errorlevel 1 pause
exit /b 0

:python_error
echo No se encontro Python 3. Instale Python 3 y vuelva a abrir este archivo.
pause
exit /b 1

:install_error
echo No se pudieron instalar las dependencias. Revise la conexion y requirements.txt.
pause
exit /b 1
