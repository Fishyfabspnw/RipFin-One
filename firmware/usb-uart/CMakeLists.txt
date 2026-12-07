cmake_minimum_required(VERSION 3.24)
set(PICO_BOARD waveshare_rp2350_zero CACHE STRING "RP2350-Zero module")
include("$ENV{PICO_SDK_PATH}/external/pico_sdk_import.cmake")
project(adrd3161_usb_uart LANGUAGES C CXX ASM)
set(CMAKE_C_STANDARD 11)
pico_sdk_init()

add_executable(adrd3161_usb_uart main.c)
set(sdk_usb "${PICO_SDK_PATH}/src/rp2_common/pico_stdio_usb")
target_sources(adrd3161_usb_uart PRIVATE "${sdk_usb}/stdio_usb_descriptors.c")
target_include_directories(adrd3161_usb_uart PRIVATE "${CMAKE_CURRENT_LIST_DIR}" "${sdk_usb}/include")
target_compile_definitions(adrd3161_usb_uart PRIVATE
    PICO_STDIO_USB_USE_DEFAULT_DESCRIPTORS=1
    PICO_STDIO_USB_ENABLE_RESET_VIA_VENDOR_INTERFACE=0
    USBD_PRODUCT="ADRD3161 UART")
target_link_libraries(adrd3161_usb_uart PRIVATE
    pico_stdlib pico_unique_id pico_usb_reset_interface_headers hardware_uart tinyusb_device)
pico_add_extra_outputs(adrd3161_usb_uart)
