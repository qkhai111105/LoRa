@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
python launch.py %*
set "platform_status=%ERRORLEVEL%"
popd
if not "%platform_status%"=="0" pause
exit /b %platform_status%
