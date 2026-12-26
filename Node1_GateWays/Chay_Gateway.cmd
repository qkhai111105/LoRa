@echo off
setlocal
pushd "%~dp0app" || exit /b 1
set "PYTHONUTF8=1"
python launch.py %*
set "gateway_status=%ERRORLEVEL%"
popd
if not "%gateway_status%"=="0" pause
exit /b %gateway_status%
