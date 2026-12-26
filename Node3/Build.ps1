$ErrorActionPreference = 'Stop'

$profile = Join-Path $PSScriptRoot 'include/profiles/node3_end.h'
if (-not (Test-Path -LiteralPath $profile -PathType Leaf)) {
    throw 'Missing Node 3 profile. From the repository root, run: python tools/provision.py'
}

$environment = 'nucleo_l476rg_sx1262'
& platformio run --project-dir $PSScriptRoot -e $environment
if ($LASTEXITCODE -ne 0) { throw "Node 3 PlatformIO build failed (exit $LASTEXITCODE)." }

$buildDir = Join-Path $PSScriptRoot 'build'
New-Item -ItemType Directory -Path $buildDir -Force | Out-Null
$elfFile = Join-Path $PSScriptRoot ".pio/build/$environment/firmware.elf"
$outputFile = Join-Path $buildDir 'STM32L476_Node3_Ra01SH.elf'
Copy-Item -LiteralPath $elfFile -Destination $outputFile -Force

Write-Host "Node 3 firmware: $outputFile"
