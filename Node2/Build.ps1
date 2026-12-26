$ErrorActionPreference = 'Stop'

$sourceDir = Join-Path $PSScriptRoot 'firmware'
$buildDir = Join-Path $PSScriptRoot 'build/cmake'
$profile = Join-Path $sourceDir 'app/profiles/node2_relay.h'
if (-not (Test-Path -LiteralPath $profile -PathType Leaf)) {
    throw 'Missing Node 2 profile. From the repository root, run: python tools/provision.py'
}

$configureArgs = @(
    '-S', $sourceDir,
    '-B', $buildDir,
    '-G', 'Ninja',
    '-DCMAKE_BUILD_TYPE=debug_GCC_NUCLEO-C562RE',
    '-DTOOLCHAIN_FILE=GCC.14.3.1.cmake',
    '-DLORA_ENABLE_SERVO=OFF',
    '-DLORA_PROFILE=node2_relay',
    '-DLORA_RF_FREQUENCY_HZ=922000000'
)
& cmake @configureArgs
if ($LASTEXITCODE -ne 0) { throw "Node 2 CMake configure failed (exit $LASTEXITCODE)." }

& cmake --build $buildDir
if ($LASTEXITCODE -ne 0) { throw "Node 2 build failed (exit $LASTEXITCODE)." }

$elfFile = Join-Path $buildDir 'STM32C562_Lierda_WB2.elf'
$hexFile = Join-Path $PSScriptRoot 'build/STM32C562_Node2_Relay_WB26.hex'
& arm-none-eabi-objcopy -O ihex $elfFile $hexFile
if ($LASTEXITCODE -ne 0) { throw "Node 2 HEX export failed (exit $LASTEXITCODE)." }

Write-Host "Node 2 firmware: $hexFile"
