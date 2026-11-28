@echo off
setlocal
for %%I in ("%~dp0..\..") do set "ROOT=%%~fI"
cd /d "%ROOT%"
echo ==========================================
echo LERRY CLIPPER - LOCAL WINDOWS STARTUP
echo No VPS. No Ubuntu. Local PC only.
echo ==========================================
where python >nul 2>nul || (echo Python tidak ditemukan. Install Python 3.11 atau 3.12, lalu ulangi.& pause & exit /b 1)
python -c "import sys; raise SystemExit(0 if (3,11) <= sys.version_info[:2] < (3,13) else 1)" || (echo Gunakan Python 3.11 atau 3.12 64-bit untuk Faster-Whisper.& pause & exit /b 1)
where node >nul 2>nul || (echo Node.js tidak ditemukan. Install Node.js 20 LTS, lalu ulangi.& pause & exit /b 1)
where npm >nul 2>nul || (echo npm tidak ditemukan.& pause & exit /b 1)
python services\local\bootstrap.py
if errorlevel 1 (echo Bootstrap gagal.& pause & exit /b 1)
where ffmpeg >nul 2>nul || (echo FFmpeg belum ditemukan. Pasang FFmpeg dan pastikan ffmpeg serta ffprobe ada di PATH.& echo Panduan: services\local\README.md& pause & exit /b 1)
where ffprobe >nul 2>nul || (echo FFprobe belum ditemukan. Pasang FFmpeg lengkap dan ulangi.& pause & exit /b 1)
echo.
echo [1/4] Install Master dependencies...
python -m pip install -r services\master\requirements.txt || (echo Instalasi Master gagal.& pause & exit /b 1)
echo.
echo [2/4] Install Worker dependencies...
python -m pip install -r services\worker\requirements.txt || (echo Instalasi Worker gagal.& pause & exit /b 1)
echo.
if not exist node_modules (
  echo [3/4] Install dashboard dependencies...
  call npm install || (echo npm install gagal.& pause & exit /b 1)
) else (
  echo [3/4] node_modules sudah tersedia.
)
echo [4/4] Menyalakan Master, Worker, dan Dashboard...
start "Lerry Master - Local API" "%ComSpec%" /k ""%ROOT%\services\local\start-master.bat""
timeout /t 3 /nobreak >nul
start "Lerry Worker - 7 Staff" "%ComSpec%" /k ""%ROOT%\services\local\start-worker.bat""
start "Lerry Dashboard - Local" "%ComSpec%" /k ""%ROOT%\services\local\start-dashboard.bat""
timeout /t 8 /nobreak >nul
start "" http://127.0.0.1:3000/clipper
echo.
echo Lerry Clipper sedang dimulai di PC ini.
echo Dashboard: http://127.0.0.1:3000/clipper
echo Master health: http://127.0.0.1:8000/health
echo Tutup jendela Master, Worker, dan Dashboard untuk menghentikan mesin.
pause
