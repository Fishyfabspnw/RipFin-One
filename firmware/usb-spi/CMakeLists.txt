cmake_minimum_required(VERSION 3.24)
set(PICO_BOARD waveshare_rp2350_zero CACHE STRING "Waveshare Zero module in the RipFin One socket")
if(PICO_BOARD STREQUAL "waveshare_rp2350_zero")
    set(ripfin_chip rp2350)
elseif(PICO_BOARD STREQUAL "waveshare_rp2040_zero")
    set(ripfin_chip rp2040)
else()
    message(FATAL_ERROR "Select waveshare_rp2350_zero or waveshare_rp2040_zero")
endif()

if(NOT PICO_SDK_PATH)
    set(PICO_SDK_PATH "$ENV{PICO_SDK_PATH}")
endif()
include("${PICO_SDK_PATH}/external/pico_sdk_import.cmake")
project(ripfin_one_spi LANGUAGES C CXX ASM)
set(CMAKE_C_STANDARD 11)
pico_sdk_init()

set(RIPFIN_ADDON_HEX "" CACHE FILEPATH "ADI tmc9660-addon_v1.0.0.hex")
if(NOT EXISTS "${RIPFIN_ADDON_HEX}")
    message(FATAL_ERROR "Set RIPFIN_ADDON_HEX to the official ADI tmc9660-addon_v1.0.0.hex")
endif()
find_package(Python3 REQUIRED COMPONENTS Interpreter)
set(addon_source "${CMAKE_CURRENT_BINARY_DIR}/embedded_addon.c")
add_custom_command(OUTPUT "${addon_source}"
    COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_LIST_DIR}/embed_addon.py"
        "${RIPFIN_ADDON_HEX}" "${addon_source}"
    DEPENDS "${RIPFIN_ADDON_HEX}" "${CMAKE_CURRENT_LIST_DIR}/embed_addon.py"
    VERBATIM)

set(bridge ripfin-one-spi-${ripfin_chip})
set(sdk_usb "${PICO_SDK_PATH}/src/rp2_common/pico_stdio_usb")
add_executable(${bridge} main.c bridge_protocol.c tmc9660_addon.c
    "${addon_source}" "${sdk_usb}/stdio_usb_descriptors.c")
target_include_directories(${bridge} PRIVATE "${CMAKE_CURRENT_LIST_DIR}" "${sdk_usb}/include")
target_compile_definitions(${bridge} PRIVATE
    PICO_STDIO_USB_USE_DEFAULT_DESCRIPTORS=1
    PICO_ENABLE_USB_RESET_VIA_VENDOR_INTERFACE=0
    RIPFIN_CHIP="${ripfin_chip}"
    USBD_PRODUCT="RipFin One SPI")
target_link_libraries(${bridge} PRIVATE
    pico_stdlib pico_unique_id pico_usb_reset_headers hardware_spi tinyusb_device)
pico_enable_stdio_uart(${bridge} 0)
pico_set_program_name(${bridge} "RipFin One SPI")
pico_set_program_version(${bridge} "1.0")
pico_add_extra_outputs(${bridge})
