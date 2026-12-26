@echo off
setlocal
set "PYTHONUTF8=1"
python "%~dp0Node1_GateWays\server.py" --replay --port 8770 --open-browser %*
set "demo_status=%ERRORLEVEL%"
if not "%demo_status%"=="0" pause
exit /b %demo_status%
