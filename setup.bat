@echo off
setlocal
cd /d "%~dp0"

if not exist .venv (
  echo Membuat virtual environment...
  python -m venv .venv || goto :error
)
call .venv\Scripts\activate.bat || goto :error

python -m pip install --upgrade pip
echo Memasang PyTorch CPU (gratis, tanpa CUDA)...
python -m pip install torch --index-url https://download.pytorch.org/whl/cpu
echo Memasang dependency lainnya...
python -m pip install -r requirements.txt || goto :error

if not exist .env copy .env.example .env >nul
echo.
echo SETUP SELESAI.
echo Edit .env kalau perlu, lalu jalankan run_sample.bat atau:
echo   .venv\Scripts\python -m src.main --dry-run --ignore-schedule --max-frames 120
endlocal
exit /b 0

:error
echo SETUP GAGAL. Pastikan Python 3.10+ sudah terpasang.
endlocal
exit /b 1
