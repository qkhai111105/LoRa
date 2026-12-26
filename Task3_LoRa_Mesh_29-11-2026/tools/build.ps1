param([ValidatePattern('^node[2-6]_(end|relay)$')][string]$Profile='node2_relay',[switch]$Flash,[string]$StLinkSerial='0024002F3335510433383531')
$ErrorActionPreference='Stop'
$projectRoot=Split-Path -Parent $PSScriptRoot
$pluginRoot='D:\Riot Games\STM32CubeIDE_2.2.0\STM32CubeIDE\plugins'
$gcc=Join-Path $pluginRoot 'com.st.stm32cube.ide.mcu.externaltools.gnu-tools-for-stm32.14.3.rel1.win32_1.0.100.202602081740\tools\bin'
$ninja=Join-Path $pluginRoot 'com.st.stm32cube.ide.mcu.externaltools.ninja.win32_1.1.200.202606260906\tools\bin'
$cmake=Join-Path $pluginRoot 'com.st.stm32cube.ide.mcu.externaltools.cmake.win32_1.1.200.202605190741\tools\bin\cmake.exe'
$env:PATH="$gcc;$ninja;$env:PATH"
$firmwareRoot=Join-Path $projectRoot 'firmware'
$buildRoot=Join-Path $firmwareRoot ('build\'+$Profile)
& $cmake --fresh -S $firmwareRoot -B $buildRoot -G Ninja '-DCMAKE_BUILD_TYPE=debug_GCC_NUCLEO-C562RE' '-DTOOLCHAIN_FILE=GCC.14.3.1.cmake' '-DLORA_ENABLE_SERVO=OFF' ("-DLORA_PROFILE="+$Profile)
if($LASTEXITCODE -ne 0){throw 'Configure failed'}
& $cmake --build $buildRoot --parallel 6
if($LASTEXITCODE -ne 0){throw 'Build failed'}
$elf=Join-Path $buildRoot 'STM32C562_Lierda_WB2.elf'
$images=Join-Path $projectRoot 'firmware_images'
Copy-Item -LiteralPath $elf -Destination (Join-Path $images ($Profile+'.elf'))
& (Join-Path $gcc 'arm-none-eabi-objcopy.exe') -O binary $elf (Join-Path $images ($Profile+'.bin'))
if($LASTEXITCODE -ne 0){throw 'Objcopy failed'}
& (Join-Path $gcc 'arm-none-eabi-size.exe') $elf
if($Flash){
 if($StLinkSerial -notmatch '^[0-9A-Fa-f]{24}$'){throw 'Specify exact ST-Link serial'}
 $programmer=Join-Path $pluginRoot 'com.st.stm32cube.ide.mcu.externaltools.cubeprogrammer.win32_2.2.500.202603051304\tools\bin\STM32_Programmer_CLI.exe'
 & $programmer -c port=SWD mode=UR ("sn="+$StLinkSerial) -d $elf -v -rst
 if($LASTEXITCODE -ne 0){throw 'Flash verification failed'}
}
