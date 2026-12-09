# Rev 1 firmware and configuration

| File | Purpose |
| --- | --- |
| [RP2350 USB-to-UART bridge source](usb-uart/) | Firmware for the socketed Waveshare RP2350-Zero |
| [Existing bridge UF2](usb-uart/adrd3161_usb_uart.uf2) | Binary for the RP2350 module |
| [Rev 1 interface TOML](tmc9660-interface.toml) | UART, ABN1 and STEP/DIR settings to merge with the TMC9660 bootstrap profile |
| [TMC9660 Mainsail tuning guide](mainsail/README.md) | Install, autotune, compare field weakening, view live graphs, and troubleshoot |

The bridge defaults to 115,200 baud, 8 data bits, no parity and 1 stop bit. Use the supply and power-stage values from the driver’s bootstrap profile. [Bridge UART source](usb-uart/main.c) · [Waveshare RP2350-Zero guide](https://www.waveshare.com/wiki/RP2350-Zero) · [ADI configuration and bootstrapping](https://www.analog.com/en/resources/app-notes/an-2601.html)

## Build the USB bridge

Set `PICO_SDK_PATH` to an initialized Pico SDK checkout. With CMake 3.24 or later and the Pico toolchain installed, run these commands from the repository root.

```sh
cmake -S firmware/usb-uart -B firmware/usb-uart/build
cmake --build firmware/usb-uart/build
```

[Pico SDK](https://github.com/raspberrypi/pico-sdk) · [RP2350 datasheet](https://pip.raspberrypi.com/documents/RP-008373-DS-rp2350-datasheet.pdf)
