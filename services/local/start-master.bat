@echo off
setlocal
for %%I in ("%~dp0..\..") do set "ROOT=%%~fI"
cd /d "%ROOT%\services\master"
python -m uvicorn main:app --host 127.0.0.1 --port 8000
pause
