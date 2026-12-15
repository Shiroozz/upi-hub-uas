@echo off
cd /d "%~dp0"

where python >nul 2>&1
if errorlevel 1 (
  echo [UPI-Hub] Python 3.10+ tidak ditemukan di PATH.
  echo Pasang Python terlebih dahulu atau gunakan installer UPI-Hub-Setup-1.0.1.exe.
  pause
  exit /b 1
)

python -c "import PySide6" >nul 2>&1
if errorlevel 1 (
  echo [UPI-Hub] Modul PySide6 belum terpasang.
  echo Jalankan: pip install -r requirements.txt
  pause
  exit /b 1
)

if not exist "engine.exe" (
  call build.bat
  if errorlevel 1 (
    echo [UPI-Hub] Gagal mengompilasi engine.exe.
    pause
    exit /b 1
  )
)

where pythonw >nul 2>&1
if errorlevel 1 (
  start "" python app.py
) else (
  start "" pythonw app.py
)
