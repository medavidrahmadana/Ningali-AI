@echo off
setlocal
cd /d "%~dp0"
call .venv\Scripts\activate.bat || goto :error
python -m src.main --env .env.webcam --dry-run --no-preview --max-frames 60
echo.
echo === Snapshot terbaru di folder outputs ===
powershell -NoProfile -Command "Get-ChildItem -LiteralPath 'outputs' -File | Sort-Object LastWriteTime -Descending | Select-Object -First 5 Name,Length,LastWriteTime | Format-Table -AutoSize"
endlocal
exit /b 0

:error
echo Jalankan setup.bat dulu.
endlocal
exit /b 1
