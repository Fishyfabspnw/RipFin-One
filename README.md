# TMC9660 NEMA 17 Servo

**Official Rev 1 hardware · Beta Release v1**

A compact TMC9660 drive for a two-phase NEMA 17 stepper and a motor-mounted HT-06A magnetic encoder. The drive takes STEP, DIR and EN from the host, reads A/B/Z feedback from the encoder, and uses a plug-in RP2350-Zero for USB-to-UART setup. [TMC9660 datasheet](https://www.analog.com/media/en/technical-documentation/data-sheets/tmc9660.pdf)

[Hardware](#hardware) · [Wiring](#wiring) · [Mechanical](#mechanical) · [Firmware](#firmware) · [Mainsail](#mainsail) · [Fabrication](#fabrication) · [Verification](#verification) · [Datasheets](#datasheets)

![Ripfin One driver wired to a NEMA 17 motor with its HT-06A encoder and cover installed](docs/renders/ripfin-one-wired-assembly.png)

The render shows the **106.00 × 45.75 mm** driver layout. The published Rev 1 KiCad and fabrication files cover the **74.60 × 64.60 mm** board. [Driver fabrication package](manufacturing/driver/README.md)

[Wired assembly](docs/renders/README.md#wired-assembly) · [Board views](docs/renders/README.md#rev-1-driver) · [Connector locator](docs/renders/README.md#connector-locations) · [Motor and encoder](docs/renders/README.md#ht-06a-encoder) · [Crimp housings](docs/renders/README.md#crimp-housings) · [Magnet bonding](docs/renders/README.md#magnet-bonding)

## Hardware

| Board | Description | Files |
| --- | --- | --- |
| **Rev 1 driver fabrication board** | 74.60 × 64.60 mm, four layers on 1.60 mm FR-4. Four MOSFET half-bridges drive two windings. A TPS7A2433 supplies 3.3 V VCCIO. | [KiCad project](hardware/driver/TMC9660-Rev1.kicad_pro) · [PCB](hardware/driver/TMC9660-Rev1.kicad_pcb) · [Regulator datasheet](https://www.ti.com/lit/ds/symlink/tps7a24.pdf) |
| **HT-06A encoder** | Rear-mount encoder with a 5 V AS5047U-HTSM sensor circuit, buffered A/B/Z outputs and a Micro-Fit J1 harness connection. | [KiCad project](hardware/encoder/NEMA17-HT-Encoder-HT-06A.kicad_pro) · [Schematic PDF](docs/encoder-schematic.pdf) · [Sensor and buffer datasheets](docs/datasheets.md#encoder-and-harness) |

Open either project in KiCad 10 with standard libraries installed. The Rev 1 driver is a PCB-only project based on the ADRD3161 layout. [Hardware source guide](hardware/README.md) · [ADI reference design](https://developer.analog.com/docs/system-level/solutions/reference-designs/adrd3161-01z/index.html)

## Wiring

| Connection | Rev 1 reference |
| --- | --- |
| DC supply | P10, pin 1 GND and pin 2 +VIN |
| Motor | P3B winding A and P3A winding B |
| Host motion control | P19, STEP / DIR / EN / GND |
| Encoder | Straight-through cable from HT-06A J1 to Rev 1 P16 |

Use the wiring guide for individual pin assignments, harness materials and the first powered checks. [Wiring and bring-up](docs/wiring.md)

## Mechanical

The encoder sits on four motor spacers with the sensor facing a shaft-mounted Ø6 × 4 mm diametric SmCo magnet. The modeled magnet-to-sensor gap is about 0.9 mm. [Encoder STEP, centering guide and cover files](mechanical/README.md) · [Magnet specification](https://www.first4magnets.com/product/6mm-dia-x-4mm-thick-diametrically-magnetised-samarium-cobalt-magnet-03kg-pull-19432)

## Firmware

The RP2350 bridge defaults to 115,200 baud, 8 data bits, no parity and 1 stop bit. The firmware folder includes its source, the existing UF2 and the TMC9660 UART, ABN1 and STEP/DIR configuration fragment. [Bridge firmware and build instructions](firmware/README.md) · [ADI bootstrap application note](https://www.analog.com/en/resources/app-notes/an-2601.html)

## Mainsail

The TMC9660 add-on brings two-phase stepper autotune, field-weakening tests, and live encoder and drive graphs to Mainsail v2.19.0. The guide covers installation, the first tune, how to read the test results, and how to restore the previous installation. [Mainsail tuning guide](firmware/mainsail/README.md) · [Download the installer ZIP](https://raw.githubusercontent.com/Fishyfabspnw/tmc9660-nema17-servo/main/firmware/mainsail/tmc9660-mainsail-install.zip)

## Fabrication

The Rev 1 driver package includes ENIG PCB artwork, separate plated and non-plated drill files, the slotted stencil, a selective via-fill map, the BOM and placement. The HT-06A package has its own Gerbers, BOM and placement. [Manufacturing downloads and notes](manufacturing/README.md)

## Verification

| Check | Result |
| --- | --- |
| [Rev 1 fabrication board DRC](docs/checks/driver-drc.json) | 0 violations, 0 unconnected items |
| [HT-06A DRC and schematic parity](docs/checks/encoder-drc.json) | 0 violations, 0 unconnected items, 0 schematic-to-PCB mismatches |
| [HT-06A ERC](docs/checks/encoder-erc.json) | 0 violations |

The reports use KiCad 10.0.3 and the projects’ configured rules. Assembled-board bring-up, loaded motion and encoder temperature validation are pending. [Run the checks locally](hardware/README.md#rerun-the-kicad-checks)

## Datasheets

The source index links the controller, regulator, USB bridge, encoder, connector and magnet references. It identifies the information used from each one. [Datasheets and drawings](docs/datasheets.md)

A hardware project license has yet to be selected. Vendor component models retain their own terms. [Mainsail and Klipper add-on license](firmware/mainsail/LICENSE)
