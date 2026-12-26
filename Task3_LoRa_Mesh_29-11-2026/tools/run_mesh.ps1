param([string]$RadioPort='COM10',[string]$DebugPort='COM12',[int]$WebPort=8766,[switch]$NoBrowser)
$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent $PSScriptRoot
$runtimeRoot=Join-Path $env:ProgramFiles 'WindowsApps'
$candidate=@(Get-ChildItem -LiteralPath $runtimeRoot -Directory -Filter 'OpenAI.CodexPrimaryRuntime*' -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | ForEach-Object { Join-Path $_.FullName 'dependencies\python\python.exe' } | Where-Object { Test-Path -LiteralPath $_ }) | Select-Object -First 1
if(-not $candidate){$candidate=(Get-Command python.exe -ErrorAction SilentlyContinue).Source}
if(-not $candidate){throw 'Can Python 3 voi cryptography va pyserial; xem requirements.txt'}
$script=Join-Path $projectRoot 'host\dashboard.py'
$task3Args=@('-X','utf8',$script,'--radio-port',$RadioPort,'--debug-port',$DebugPort,'--port',[string]$WebPort)
if($NoBrowser){$task3Args+='--no-browser'}
& $candidate @task3Args
