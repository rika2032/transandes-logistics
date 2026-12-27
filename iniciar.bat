@echo off
chcp 65001 >nul
set "PYTHONUTF8=1"
title TransAndes
cd /d "%~dp0"
set "PY=%LOCALAPPDATA%\Programs\Python\Launcher\py.exe"
if not exist "%PY%" set "PY=py"
"%PY%" --version >nul 2>nul
if errorlevel 1 (
  echo Falta instalar Python. Copia este comando en PowerShell:
  echo winget install -e --id Python.Python.3.13 --source winget
  pause
  exit /b 1
)
"%PY%" -c "import flask, openpyxl, waitress" 2>nul
if errorlevel 1 "%PY%" -m pip install --disable-pip-version-check -r requirements.txt
if not exist transandes.db "%PY%" crear_base.py
"%PY%" app.py --abrir
echo.
pause
