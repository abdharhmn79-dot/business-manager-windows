@echo off
cd /d "%~dp0"
py -m venv .venv || goto :err
.venv\Scripts\python -m pip install -r requirements.txt pyinstaller || goto :err
.venv\Scripts\pyinstaller --noconfirm --onefile --windowed --icon app.ico --name BusinessManager main.py || goto :err
echo Done: dist\BusinessManager.exe
pause
exit /b 0
:err
echo Build failed
pause
exit /b 1
