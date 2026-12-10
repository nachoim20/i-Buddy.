@echo off
setlocal DisableDelayedExpansion
set "APP_VENV=%~dp0.venv"
if not exist "%APP_VENV%\Scripts\pythonw.exe" set "APP_VENV=%~dp0..\work\.venv"
if not exist "%APP_VENV%\Scripts\pythonw.exe" goto invalid_environment
"%APP_VENV%\Scripts\python.exe" -I -V >nul 2>&1
if errorlevel 1 goto invalid_environment

set PYTHONUTF8=1
start "i-Buddy for Teams" "%APP_VENV%\Scripts\pythonw.exe" -B "%~dp0serve_demo.py" --teams --background
exit /b %errorlevel%

:invalid_environment
echo El entorno de Python no puede iniciarse. Recrealo con el Python instalado en Windows segun README.md.
pause
exit /b 1
