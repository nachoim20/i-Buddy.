@echo off
setlocal DisableDelayedExpansion
set "APP_PYTHON=%~dp0.venv\Scripts\pythonw.exe"
if not exist "%APP_PYTHON%" set "APP_PYTHON=%~dp0..\work\.venv\Scripts\pythonw.exe"
if not exist "%APP_PYTHON%" (
    echo Falta el entorno Python. Segui la instalacion de Windows en README.md.
    pause
    exit /b 1
)

set PYTHONUTF8=1
start "i-Buddy for Teams" "%APP_PYTHON%" -B "%~dp0serve_demo.py" --teams --background
