# TMC9660 NEMA 17 Servo

A compact two-phase stepper drive and a rear-mount magnetic encoder for NEMA 17 motors. The TMC9660 driver takes STEP/DIR/EN from the host and accepts A/B/Z feedback from the HT-06A encoder. A socketed Waveshare RP2350-Zero provides USB-to-UART access for configuration and diagnostics.

**Prototype baseline** · TMC9660 Compact Rev21 Slotted driver and NEMA17 HT-06A encoder. The design files passed the KiCad checks listed below. Assembled-board bring-up and temperature validation are pending.

![TMC9660 Rev21 Slotted driver, isometric view with the RP2350-Zero bridge installed](docs/renders/driver-isometric.png)

[Driver top view](docs/renders/driver-top.png) · [Driver bottom view](docs/renders/driver-bottom.png)

## Start here

| If you want to | Open |
| --- | --- |
| Review or edit the driver layout | [Rev21 Slotted KiCad project](hardware/driver/ADRD3161%20NEMA17.kicad_pro) |
| Review or edit the encoder | [HT-06A KiCad project](hardware/encoder/NEMA17-HT-Encoder-HT-06A.kicad_pro) · [Schematic PDF](docs/encoder-schematic.pdf) |
| Build the encoder harness and fit the magnet | [Harness map](hardware/encoder/harness-map.csv) · [HT-06A assembly and setup guide](docs/ht-06a-n17-11-setup.pdf) |
| Review fabrication and assembly files | [Driver files](manufacturing/driver/) · [Encoder files](manufacturing/encoder/) |
| Set up the USB-to-UART bridge | [Bridge source and UF2](firmware/usb-uart/) · [TMC9660 interface settings](firmware/tmc9660-interface.toml) |

## Driver board

The Rev21 Slotted driver is a PCB-only derivative of the Analog Devices ADRD3161 design. Its bottom silkscreen reads **N17-12**. It uses four half-bridges for two stepper windings and provides a 3.3 V VCCIO regulator for the TMC9660. The finished board is **74.60 × 64.60 mm**, with four copper layers on 1.60 mm FR-4, ENIG, 1 oz outer copper and 2 oz inner copper. Assembly fits the board sockets for the RP2350-Zero plug-in module.

| Reference | Function | Pins in order |
| --- | --- | --- |
| P10 | DC supply | 1 GND · 2 +VIN |
| P3A | Motor winding B | 1 B− (Y2) · 2 B+ (WY1) |
| P3B | Motor winding A | 3 A− (VX2) · 4 A+ (UX1) |
| P19 | Host motion command | 1 STEP · 2 DIR · 3 EN (active high) · 4 GND |
| P16 | Encoder feedback | 1 +5 V · 2 GND · 3 A · 4 B · 5 Z/index · 6–8 unused |
| U4 | Plug-in USB-to-UART bridge | Waveshare RP2350-Zero |

The motor terminals use the shared pin numbering printed on the underside. Check the mating-face diagram when orienting the encoder harness. [Driver underside](docs/renders/driver-bottom.png) · [Encoder guide](docs/ht-06a-n17-11-setup.pdf)

## HT-06A encoder

The encoder uses an AS5047U-HTSM magnetic sensor and a 5 V output buffer. Four motor spacers hold the sensor face toward the shaft magnet. The Molex Micro-Fit 3.0 J1 header is on the motor face and the SPI service pads are on the outward-facing side.

![HT-06A encoder with the magnetic sensor and Micro-Fit header on the motor face](docs/renders/encoder-motor-side.png)

[Encoder service side](docs/renders/encoder-service-side.png) · [Mounted cover](docs/renders/encoder-cover-installed.png) · [Cover lifted](docs/renders/encoder-cover-lifted.png)

### Harness and fit

- Wire encoder J1 directly to driver P16 by cavity number. Connect cavities 1–5 and leave 6–8 empty. The released harness uses two 43025-0810 housings, ten 43030-0009 gold crimps and stranded 22 AWG, 200 °C PTFE wire. [Harness map](hardware/encoder/harness-map.csv)
- Use a Ø6 × 4 mm diametrically magnetized SmCo magnet and four 4 mm motor spacers. Check magnet centering, fastener reach and installed clearance on your motor. The modeled magnet-to-sensor gap is about 0.9 mm. [Centering guide STL](mechanical/encoder/HT-06A-Centering-Guide.stl) · [Encoder board STEP](mechanical/encoder/NEMA17-HT-Encoder-HT-06A.step)
- Use H5 and H6 for the two 9 mm M3 cover standoffs. The cover carried forward from HT-05B is included in print and installed orientations. [Cover STL](mechanical/encoder/HT-05B-Encoder-Cover.stl) · [Cover STEP](mechanical/encoder/HT-05B-Encoder-Cover.step)
- The assembled encoder targets 125 °C. Confirm the PCB materials, cover material and signal quality at the intended operating temperature before relying on that figure.

The illustrated guide was written for HT-06A and driver N17-11. Its encoder assembly and J1-to-P16 harness apply here. Use the Rev21 connector table above for the driver. [Illustrated encoder guide](docs/ht-06a-n17-11-setup.pdf)

### Initial bring-up

1. Check pin-for-pin harness continuity, supply polarity and winding pairs with power off. Start with the motor secured and unloaded, a current-limited supply, and P19 EN held low.
2. Verify +5 V at P16 pin 1 relative to pin 2. Connect through the RP2350 USB-to-UART bridge and check the TMC9660 ABN1 configuration. A, B and index use TMC GPIO 17, 18 and 14 respectively.
3. Turn the shaft by hand with motion disabled. Confirm 4,096 decoded counts per revolution and one index pulse. Check the direction and follow the guide’s alignment procedure before enabling closed-loop motion. [HT-06A commissioning steps](docs/ht-06a-n17-11-setup.pdf#page=2)

## Firmware and configuration

The [RP2350 bridge](firmware/usb-uart/) defaults to 115,200 baud, 8 data bits, no parity and 1 stop bit. The folder includes the existing `adrd3161_usb_uart.uf2` image and its source. To build the bridge, set `PICO_SDK_PATH` to an initialized Pico SDK checkout and use CMake 3.24 or later with the Pico toolchain.

```sh
cmake -S firmware/usb-uart -B firmware/usb-uart/build
cmake --build firmware/usb-uart/build
```

The [interface TOML](firmware/tmc9660-interface.toml) provides the UART, ABN1 and STEP/DIR settings to merge with the driver’s bootstrap profile. Keep the supply and power-stage values from that profile.

## Fabrication and assembly

| Revision | Gerbers and assembly | Supporting files |
| --- | --- | --- |
| Rev21 Slotted driver | [Production Gerbers and drills](manufacturing/driver/TMC9660-Rev21-Slotted-JLC-Production.zip) · [BOM](manufacturing/driver/TMC9660-Rev21-BOM.csv) · [Placement](manufacturing/driver/TMC9660-Rev21-CPL.csv) | [Manufacturing notes](manufacturing/driver/Manufacturing-Instructions.txt) · [Slotted stencil](manufacturing/driver/TMC9660-Rev21-Slotted-Stencil-Artwork.zip) · [Via-fill coordinates](manufacturing/driver/Via-Fill-Coordinates.csv) · [Via-fill artwork](manufacturing/driver/TMC9660-Selective-Via-Fill.sk) |
| HT-06A encoder | [Gerbers and drills](manufacturing/encoder/NEMA17-HT-Encoder-HT-06A-Gerbers.zip) · [Assembly BOM](manufacturing/encoder/NEMA17-HT-Encoder-HT-06A-BOM.csv) · [Top placement](manufacturing/encoder/NEMA17-HT-Encoder-HT-06A-Top-CPL.csv) | [Engineering BOM](hardware/encoder/BOM.csv) · [Harness map](hardware/encoder/harness-map.csv) |

Use the Rev21 Slotted production ZIP and stencil together. Its assembly notes call out 110 IPC-4761 Type VII filled and capped via sites, finished P19 bores of 1.02 ± 0.05 mm, and the 0.10 mm top foil.

## Open and check in KiCad

Use KiCad 10 with the standard symbol, footprint and 3D model libraries installed. Open the `.kicad_pro` for the board you want to work on. Project-specific libraries and STEP models are beside the design files.

| Check | Result in KiCad 10.0.3 |
| --- | --- |
| [Driver DRC](docs/checks/driver-drc.json) | 0 violations, 0 unconnected items |
| [Encoder DRC and schematic parity](docs/checks/encoder-drc.json) | 0 violations, 0 unconnected items, 0 schematic-to-PCB mismatches |
| [Encoder ERC](docs/checks/encoder-erc.json) | 0 violations |

From the repository root, rerun the same checks with the projects’ configured rules.

```sh
kicad-cli pcb drc --exit-code-violations "hardware/driver/ADRD3161 NEMA17.kicad_pcb"
kicad-cli pcb drc --schematic-parity --exit-code-violations hardware/encoder/NEMA17-HT-Encoder-HT-06A.kicad_pcb
kicad-cli sch erc --exit-code-violations hardware/encoder/NEMA17-HT-Encoder-HT-06A.kicad_sch
```

The board images are KiCad 3D renders of these two layouts. The cover images show the encoder CAD fit on the motor.

## Project status and license

Prototype testing still covers blank-chip start-up, unloaded alignment, motion under load, and encoder operation across the intended temperature range. In test reports, record the board revisions, motor, supply, current limit, cable length and measured temperature so results can be compared.

A project license has yet to be selected. Vendor component models retain their own terms.
