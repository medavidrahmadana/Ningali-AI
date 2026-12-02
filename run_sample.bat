@echo off
setlocal
cd /d "%~dp0"
call .venv\Scripts\activate.bat || goto :error
python tools\make_sample_video.py || goto :error
python -m src.main --dry-run --ignore-schedule --video data/sample_yard.mp4 --no-preview --max-frames 120
endlocal
exit /b 0

:error
echo Jalankan setup.bat dulu.
endlocal
exit /b 1
