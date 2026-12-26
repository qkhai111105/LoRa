@echo off
setlocal
pushd "%~dp0" || exit /b 1
python wb26_cli.py --port COM10 --frequency 922000000 --interactive %*
set "gateway_status=%ERRORLEVEL%"
popd
if not "%gateway_status%"=="0" pause
exit /b %gateway_status%
