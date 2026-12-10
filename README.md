# RipFin One

**Rev 1 Â· Beta Release v1**

RipFin One is a TMC9660 closed-loop NEMA 17 stepper driver with a motor-mounted HT-06A magnetic encoder. The driver corrects motor tracking locally. The printer controller supplies STEP, DIR and EN, and a removable Waveshare module provides USB access for commissioning and diagnostics. [TMC9660 datasheet](https://www.analog.com/media/en/technical-documentation/data-sheets/tmc9660.pdf)

![RipFin One driver wired to a NEMA 17 motor with its HT-06A encoder and cover installed](docs/renders/ripfin-one-wired-assembly.png)

The render shows the **106.00 Ã— 45.75 mm** driver layout.

[First setup](#first-setup) Â· [Manual](docs/manual/README.md) Â· [Hardware](#hardware) Â· [Firmware](#firmware) Â· [Mainsail](#mainsail) Â· [Fabrication](#fabrication) Â· [Verification](#verification) Â· [Datasheets](#datasheets)

## First setup

Youâ€™ll need an assembled RipFin One driver, an HT-06A, a compatible rear-shaft NEMA 17 motor, the diametric shaft magnet and mounting hardware, two isolated motor winding pairs, the encoder and controller harnesses, a fused current-limited DC supply set for your hardware, and an RP2350-Zero with a USB data cable. A blank TMC9660 also needs the complete approved board bootstrap profile. [Manual p. 2 Â· Setup order](docs/manual/page-02-setup-order.pdf)

1. **Fit the encoder.** Dry-fit the Ã˜6 Ã— 4 mm diametric SmCo magnet and center it on the rear shaft with the jig. Let the adhesive fully cure. Fit the encoder on four 4 mm spacers with its sensor facing the magnet. Use the modeled 0.9 mm gap as a fit reference and turn the shaft by hand to check clearance before fitting the cover. [Manual p. 5 Â· Shaft magnet](docs/manual/page-05-shaft-magnet.pdf) Â· [Manual p. 6 Â· Encoder and cover](docs/manual/page-06-encoder-mounting.pdf)
2. **Wire with DC and USB disconnected.** Identify the two isolated motor winding pairs with a meter. On this board, P10 is **1 GND, 2 VIN+**. P3B is **1 Aâˆ’, 2 A+** and P3A is **1 Bâˆ’, 2 B+**. Wire HT-06A J1 to P16 pin-for-pin. Positions 1â€“5 are **+5 V, GND, A, B, Z**. Leave positions 6â€“8 open. P19 takes **1 STEP, 2 DIR, 3 active-high EN, 4 GND** at 3.3 V logic. Hold EN low for bring-up. [Manual p. 3 Â· Driver pinouts](docs/manual/page-03-driver-pinouts.pdf) Â· [Manual p. 9 Â· Encoder cable](docs/manual/page-09-encoder-cable.pdf) Â· [Wiring guide](docs/wiring.md)
3. **Flash and connect the RP2350-Zero.** With P10 unpowered, seat the module in U4 with USB-C facing outward. Hold BOOT while attaching the USB cable, then copy the UART UF2 to the BOOTSEL drive. Identify the serial port after reboot. Secure the motor, keep EN low, apply the approved DC supply at P10, and verify about **+5 V** across P16 pins 1 and 2 with a breakout. Open TMCL-IDE on the bridge at **115,200 baud, 8N1, device ID 1**. [UART bridge UF2](firmware/usb-uart/adrd3161_usb_uart.uf2) Â· [Manual p. 11 Â· Flash the bridge](docs/manual/page-11-flash-the-bridge.pdf) Â· [Manual p. 12 Â· First power](docs/manual/page-12-first-power.pdf)
4. **Start Parameter Mode.** A commissioned board can proceed once TMCL-IDE connects in Parameter Mode. For a blank device, use UBLTools and the complete approved profile with the boardâ€™s power-stage, clock, supply and boot settings. Merge in the RipFin One UART, ABN1 and STEP/DIR settings, write the profile to RAM, then start Parameter Mode. [Interface TOML](firmware/tmc9660-interface.toml) Â· [Manual p. 13 Â· Bootstrap](docs/manual/page-13-bootstrap.pdf) Â· [ADI configuration and bootstrapping](https://www.analog.com/en/resources/app-notes/an-2601.html)
5. **Check feedback, then make the first motor move.** With EN low, turn the shaft by hand. Verify **4,096 decoded counts and one index pulse per turn** and set the driveâ€™s ABN1 counts to match. In TMCL-IDE, enter the motor data and confirm current offsets, phase mapping, gain and a conservative phase-current limit. Make a short, low-current open-loop jog with clear travel. Confirm encoder direction, then run ABN alignment and confirm it completes before tuning current, velocity and position. Save the stable tune. [Manual p. 14 Â· Encoder check](docs/manual/page-14-encoder-check.pdf) Â· [Manual p. 15 Â· First motor tune](docs/manual/page-15-motor-tuning.pdf)
6. **Hand motion control to the printer.** Match the driveâ€™s STEP/DIR divider to the host microsteps. Verify endstop state and motor direction before homing. Command a short move at low speed, measure the travel, then dry-run and check the drive after a restart. For Klipper users, add the Mainsail tuning panel after the axis passes first motion. [Manual p. 17 Â· Printer motion](docs/manual/page-17-printer-motion.pdf) Â· [Manual p. 18 Â· Mainsail install](docs/manual/page-18-mainsail-install.pdf)

If a check fails, disable the drive and return to the last step that passed. [Manual p. 26 Â· Troubleshooting](docs/manual/page-26-troubleshooting.pdf) Â· [Download the full 28-page manual](docs/manual/RipFin-One-Setup-Manual.pdf)

## Hardware

| Assembly | Details | Files |
| --- | --- | --- |
| **RipFin One driver** | 106.00 Ã— 45.75 mm, four-layer 1.60 mm PCB. TMC9660, four MOSFET half-bridges, two windings, and a removable U4 bridge. | [KiCad project](hardware/driver/RipFin-One.kicad_pro) Â· [PCB](hardware/driver/RipFin-One.kicad_pcb) Â· [Schematic](hardware/driver/RipFin-One.kicad_sch) |
| **HT-06A encoder** | Motor-mounted AS5047U-HTSM with buffered A/B/Z feedback and a five-wire Micro-Fit harness. | [KiCad project](hardware/encoder/NEMA17-HT-Encoder-HT-06A.kicad_pro) Â· [Schematic PDF](docs/encoder-schematic.pdf) Â· [Mechanical files](mechanical/README.md) |

[Board and motor views](docs/renders/README.md) Â· [Connector locator](docs/renders/README.md#connector-locations) Â· [Hardware source guide](hardware/README.md)

## Firmware

Use the **USB-to-UART** bridge for TMCL-IDE, UBLTools and Mainsail. The **USB-to-SPI** firmware is a separate bench path for the current U4 socket, with builds for RP2350-Zero and RP2040-Zero. [Firmware downloads and build instructions](firmware/README.md) Â· [SPI bring-up guide](firmware/usb-spi/README.md)

## Mainsail

The TMC9660 add-on includes Klipper tuning, encoder graphs, scope captures and a backup-first installer with an uninstall command. Use it with the UART bridge. [Install and tuning guide](firmware/mainsail/README.md) Â· [Installer ZIP](https://raw.githubusercontent.com/Fishyfabspnw/RipFin-One/main/firmware/mainsail/tmc9660-mainsail-install.zip)

## Fabrication

The current RipFin One package includes the ENIG board artwork, both drill programs, paste layers, full 91-placement BOM and CPL, and the fabrication drawing. It uses standard tented 0.30 mm vias. [RipFin One downloads and assembly notes](manufacturing/driver/README.md) Â· [HT-06A manufacturing files](manufacturing/README.md#ht-06a-encoder)

## Verification

| Check | Current result |
| --- | --- |
| [RipFin One KiCad DRC and schematic parity](docs/checks/driver-drc.json) | 0 violations, 0 unconnected items, 0 parity issues |
| [RipFin One JLC PCB and full SMT DFM](docs/checks/driver-dfm.json) | 0 red findings in both checks. The 14 PCB and 19 SMT yellow findings are pending process review. |
| [HT-06A DRC and schematic parity](docs/checks/encoder-drc.json) Â· [ERC](docs/checks/encoder-erc.json) | 0 reported violations |

[Run the KiCad checks locally](hardware/README.md#rerun-the-kicad-checks) Â· [Review fabrication findings](manufacturing/driver/README.md#jlcdfm-results)

## Datasheets

[Controller, regulators, interfaces, encoder, harness, and magnet references](docs/datasheets.md)

A hardware project license has yet to be selected. Vendor models retain their own terms. [Mainsail and Klipper add-on license](firmware/mainsail/LICENSE)
