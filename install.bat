@echo off
cd /d "%~dp0"
echo === Voice Assistant installer ===
where python >nul 2>nul
if errorlevel 1 (
  echo Python was not found. Install Python 3.11 64-bit from python.org and tick Add python.exe to PATH.
  pause
  exit /b 1
)
if not exist venv python -m venv venv
call venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
if errorlevel 1 (
  echo Install failed. Check your internet connection and try again.
  pause
  exit /b 1
)
echo Downloading the speech model, about 500 MB. Please wait...
python -c "from faster_whisper import WhisperModel; WhisperModel('small.en', device='cpu', compute_type='int8', download_root='models'); print('Model ready')"
echo.
echo Done. Double-click run.bat to start the assistant.
pause
