# RipFin One firmware and configuration

| Connection | Use | Files |
| --- | --- | --- |
| **USB-to-UART, RP2350-Zero** | First setup with TMCL-IDE or UBLTools and normal Klipper/Mainsail tuning | [Flashable UF2](usb-uart/adrd3161_usb_uart.uf2) Â· [Source](usb-uart/) Â· [UART and motion interface TOML](tmc9660-interface.toml) |
| **USB-to-SPI, RP2350-Zero or RP2040-Zero** | SPI bench setup with the TMC9660 addon and the RipFin One host tool | [Build, flash and SPI bring-up](usb-spi/README.md) Â· [SPI and motion interface TOML](usb-spi/ripfin-one-spi.toml) |
| **Klipper and Mainsail** | Tuning and diagnostics on an existing printer over the UART bridge | [Installer, tuning guide and uninstall](mainsail/README.md) |

The UART bridge uses RP GP0 for TX, GP1 for RX and GP2 for translator enable. Its default is 115,200 baud, 8 data bits, no parity and 1 stop bit. Flash with P10 unpowered. [Manual p. 11 Â· Flash the bridge](../docs/manual/page-11-flash-the-bridge.pdf) Â· [Waveshare RP2350-Zero reference](https://www.waveshare.com/wiki/RP2350-Zero)

Merge the chosen interface fragment into the complete approved bootstrap profile for your board. Keep the profileâ€™s power-stage, supply, clock and startup settings. Use RAM for first commissioning and reload volatile settings after a power cycle. [Manual p. 13 Â· Bootstrap](../docs/manual/page-13-bootstrap.pdf) Â· [ADI AN-2601](https://www.analog.com/en/resources/app-notes/an-2601.html)

## Build the UART bridge

Set `PICO_SDK_PATH` to an initialized Pico SDK checkout. Use CMake 3.24 or later and the Pico ARM toolchain.

```sh
cmake -S firmware/usb-uart -B firmware/usb-uart/build
cmake --build firmware/usb-uart/build
```

[Pico SDK](https://github.com/raspberrypi/pico-sdk) Â· [RP2350 datasheet](https://pip.raspberrypi.com/documents/RP-008373-DS-rp2350-datasheet.pdf)
