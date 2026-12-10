# RipFin One USB-to-SPI firmware

One source tree builds UF2 files for the Waveshare RP2350-Zero and RP2040-Zero in the RipFin One U4 socket. Each image embeds the Analog Devices TMC9660 SPI addon v1.0.0 and can install it in the driver's SRAM over SPI. The module starts with chip select idle and waits for a USB command. The printer supplies STEP, DIR and EN on P19.

## Board connections

| Role | U4 socket | RP GPIO | TMC9660 GPIO |
| --- | --- | --- | --- |
| MISO | 5 | GP4 | 9 |
| CSN, active low | 6 | GP5 | 12 |
| SCK | 7 | GP6 | 11 |
| MOSI | 8 | GP7 | 10 |

The firmware uses SPI0, mode 3, MSB first, at a nominal 1 MHz. It holds CSN low for each complete datagram. It drives GP2 low to disable the UART translator during SPI use. U14 handles translation between the module and TMC9660 I/O supplies. [TMC9660 data sheet](https://www.analog.com/media/en/technical-documentation/data-sheets/tmc9660.pdf)

## Flash and check from a Raspberry Pi

Use a USB data cable from the Pi to the Waveshare module. Put `ripfin_spi.py`, the matching UF2 and a `picotool` executable for the Pi in `~/ripfin-spi`. The CLI uses Python 3 and pyserial. [Raspberry Pi picotool releases](https://github.com/raspberrypi/pico-sdk-tools/releases)

For the initial flash, hold the module's BOOT button while plugging in its USB cable. Release BOOT once the module is connected. Check that the intended module is the only device in BOOTSEL, then load and verify its UF2.

```bash
cd ~/ripfin-spi
sudo ./picotool info
sudo ./picotool load --verify --execute ./ripfin-one-spi-rp2350.uf2
```

For the RP2040-Zero, use `ripfin-one-spi-rp2040.uf2` in the load command. The module restarts into the SPI firmware and appears as a USB serial device. With the motor unplugged and P19 EN low, apply the driver supply at P10.

```bash
python3 ripfin_spi.py info
python3 ripfin_spi.py boot-info
python3 ripfin_spi.py start-params
```

`start-params` should print `Addon 9660 v1.0.0`. Run it again from the TMC9660 bootloader after cycling power at P10. The client auto-selects a single connected Ripfin SPI bridge. With multiple bridges use `--port` before the command and pass the desired `/dev/serial/by-id/` path. [Klipper USB serial guidance](https://www.klipper3d.org/FAQ.html#wheres-my-serial-port)

## Flash and check from Windows

1. Use BOOTSEL on the Waveshare module and copy the matching `ripfin-one-spi-rp2350.uf2` or `ripfin-one-spi-rp2040.uf2` to the BOOTSEL drive. Reconnect to the module's USB serial port. [RP2350-Zero](https://www.waveshare.com/wiki/RP2350-Zero) · [RP2040-Zero](https://www.waveshare.com/wiki/RP2040-Zero)
2. Keep the motor unplugged and P19 EN low. Apply the board's normal current-limited DC supply to P10. USB powers the RP module. The board supply powers the TMC9660 and its side of U14.
3. On the host, install `pyserial` and identify the USB serial port. Run the following from the repository root, replacing `COM7` with the module's port.

```powershell
python -m pip install pyserial
python -m serial.tools.list_ports
python firmware/usb-spi/ripfin_spi.py --port COM7 info
python firmware/usb-spi/ripfin_spi.py --port COM7 boot-info
python firmware/usb-spi/ripfin_spi.py --port COM7 start-params
python firmware/usb-spi/ripfin_spi.py --port COM7 get 4
```

`boot-info` expects chip ID `0x544D0001` in TMC9660 bootloader mode. `start-params` installs the embedded addon, checks the configured SPI pins, starts Parameter mode using the current bootstrap profile, and reads back the addon ID and version. For an upload check while staying in bootloader mode, use `load-addon`. `param-info` checks the addon when Parameter mode is already running. `get 4` reads the commutation mode. A value of 0 means SYSTEM_OFF. [ADI SPI integration guide](https://www.analog.com/en/resources/app-notes/an-2629.html) · [ADI addon guide](https://www.analog.com/en/resources/app-notes/an-2630.html)

The addon is volatile in the TMC9660. After a driver power cycle, run `start-params` from bootloader mode. The flash image on the RP retains its embedded copy. The bring-up commands use SRAM and volatile configuration registers.

Before motion commissioning, merge the RipFin One SPI and IO settings into the complete profile for the board's power stage and motor. UBLTools can load the merged profile with `write config --no-boot` through the USB-to-UART firmware. Reflash the RP module with the SPI UF2 while leaving the TMC9660 powered to retain the volatile profile, then run `start-params`. The SPI CDC port uses the command protocol below. Use the UART bridge for a host configured for direct TMCL/UART. [RipFin One SPI settings](ripfin-one-spi.toml) · [UART firmware](../usb-uart/) · [ADI bootstrap configuration](https://www.analog.com/en/resources/app-notes/an-2601.html)

## Build from source

Use Pico SDK 2.3.1 with its TinyUSB submodule, an ARM GNU toolchain, CMake 3.24 or later, Ninja and Python 3. Set `PICO_SDK_PATH` to your SDK checkout. Obtain the official `tmc9660-addon_v1.0.0.hex` from ADI and pass its path as `RIPFIN_ADDON_HEX`. The build checks the decoded image against the v1.0.0 SHA-256 before embedding it. [ADI addon download](https://www.analog.com/en/resources/evaluation-hardware-and-software/embedded-development-software/software-download.html?swpart=SD_9ZA888V) · [Pico SDK](https://github.com/raspberrypi/pico-sdk/tree/2.3.1)

```powershell
$addon = 'C:/path/to/tmc9660-addon_v1.0.0.hex'
cmake -S firmware/usb-spi -B firmware/usb-spi/build/rp2350 -G Ninja -DPICO_BOARD=waveshare_rp2350_zero "-DRIPFIN_ADDON_HEX=$addon"
cmake --build firmware/usb-spi/build/rp2350
cmake -S firmware/usb-spi -B firmware/usb-spi/build/rp2040 -G Ninja -DPICO_BOARD=waveshare_rp2040_zero "-DRIPFIN_ADDON_HEX=$addon"
cmake --build firmware/usb-spi/build/rp2040
```

Each build folder contains its board-specific UF2.

## USB command protocol

Open the CDC port with DTR asserted. Send ASCII commands terminated by LF or CRLF and wait for each reply before issuing the next command.

| Request | Reply |
| --- | --- |
| `INFO` | `OK RIPFIN_ONE_SPI/1 rp2350` or `OK RIPFIN_ONE_SPI/1 rp2040` |
| `XFER <hex>` | `OK <hex>` with one MISO byte per transmitted byte. Accepts one to eight bytes, with no spaces between bytes. |
| `LOAD-ADDON` | `OK ADDON 9660 1.0.0` after bootloader verification |

Errors return `ERR <message>`. The SPI response belongs to the previous full command in both TMC9660 protocols. The host tool handles the bootloader's five-byte command/reply pair and Parameter mode's eight-byte request, ready polling and reply. `xfer` provides raw datagrams for custom clients.
