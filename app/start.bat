@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Starting WatchMark ...
python main.py
if errorlevel 1 (
    echo.
    echo Failed to start. Please make sure Python 3.9+ is installed and run:
    echo     pip install -r ..\requirements.txt
    pause
)
