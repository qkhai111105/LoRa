# file-format: 1.0.0
cmake_minimum_required(VERSION 3.30)

set(CMAKE_EXPORT_COMPILE_COMMANDS TRUE)
set(CMAKE_C_COMPILER_FORCED TRUE)
set(CMAKE_CXX_COMPILER_FORCED TRUE)

include(cmake/target.cmake)
include(cmake/${TOOLCHAIN_FILE})

project(STM32C562_Lierda_WB2)
add_executable(STM32C562_Lierda_WB2)
enable_language(C CXX ASM)
include(cmake/files.cmake)
include(cmake/flags.cmake)
include(cmake/components.cmake)

# CubeMX references syscalls 2.0.0; the installed package exports 2.0.2.
if(NOT TARGET STMicroelectronics_syscalls_2_0_0
   AND TARGET STMicroelectronics_syscalls_2_0_2)
  add_library(STMicroelectronics_syscalls_2_0_0
    ALIAS STMicroelectronics_syscalls_2_0_2)
endif()

# Stubs to be able to add compiler flag overrides, e.g. -Os
target_sources(${CMAKE_PROJECT_NAME} PRIVATE
  # Add additional source files here
)

target_include_directories(${CMAKE_PROJECT_NAME} PUBLIC
  # Add additional include directories here
)

target_compile_definitions(${CMAKE_PROJECT_NAME} PUBLIC
  # Add additional defined symbols here
)

target_compile_options(${CMAKE_PROJECT_NAME} PUBLIC
  # Add additional compiler flags here
)

target_link_options(${CMAKE_PROJECT_NAME} PUBLIC
  # Add additional linker flags here
)

target_link_directories(${CMAKE_PROJECT_NAME} PUBLIC
  # Add additional linker search directories here
)

target_link_libraries(${CMAKE_PROJECT_NAME} PUBLIC
  # Add additional linker libraries here
)

# Application modules, vendor HAL2 ADC/RNG and the reviewed AES-CCM library.
set(MBED_ROOT ${CMAKE_CURRENT_SOURCE_DIR}/third_party/mbedtls-3.6.8)
target_sources(${CMAKE_PROJECT_NAME} PRIVATE
  app/mesh.c app/board.c app/selftest.c app/app_crypto.c
  stm32c5xx_drivers/hal/stm32c5xx_hal_adc.c
  stm32c5xx_drivers/hal/stm32c5xx_hal_rng.c
  ${MBED_ROOT}/library/aes.c ${MBED_ROOT}/library/ccm.c
  ${MBED_ROOT}/library/cipher.c ${MBED_ROOT}/library/cipher_wrap.c
  ${MBED_ROOT}/library/platform.c ${MBED_ROOT}/library/platform_util.c
  ${MBED_ROOT}/library/constant_time.c)
target_include_directories(${CMAKE_PROJECT_NAME} PRIVATE app ${MBED_ROOT}/include ${MBED_ROOT}/library)
target_compile_definitions(${CMAKE_PROJECT_NAME} PRIVATE MBEDTLS_CONFIG_FILE="lora_crypto_config.h")

# Temperature-only build explicitly disables the actuator and leaves PA8 analog.
option(LORA_ENABLE_SERVO "Enable the SG90 PWM example" OFF)
target_compile_definitions(${CMAKE_PROJECT_NAME} PRIVATE LORA_ENABLE_SERVO=$<BOOL:${LORA_ENABLE_SERVO}>)
set(LORA_PROFILE "node2_relay" CACHE STRING "Task3 node identity and role")
target_compile_definitions(${CMAKE_PROJECT_NAME} PRIVATE LORA_PROVISIONING_FILE="profiles/${LORA_PROFILE}.h")

set(LORA_RF_FREQUENCY_HZ "868000000" CACHE STRING "WB26 private-LoRa frequency in Hz (850000000..960000000)")
if(NOT "${LORA_RF_FREQUENCY_HZ}" MATCHES "^[0-9]+$")
  message(FATAL_ERROR "LORA_RF_FREQUENCY_HZ must be an integer frequency in Hz")
endif()
if(LORA_RF_FREQUENCY_HZ LESS 850000000 OR LORA_RF_FREQUENCY_HZ GREATER 960000000)
  message(FATAL_ERROR "LORA_RF_FREQUENCY_HZ must be in 850000000..960000000")
endif()
target_compile_definitions(${CMAKE_PROJECT_NAME} PRIVATE LORA_RF_FREQUENCY_HZ=${LORA_RF_FREQUENCY_HZ})

