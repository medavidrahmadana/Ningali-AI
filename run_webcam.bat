@echo off
setlocal
cd /d "%~dp0"
call .venv\Scripts\activate.bat || goto :error
python -m src.main --env .env.webcam --dry-run
endlocal
exit /b 0

:error
echo Jalankan setup.bat dulu.
endlocal
exit /b 1
