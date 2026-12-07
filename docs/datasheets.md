# Datasheets and drawings

## Rev 1 driver and USB bridge

| Part | Information used | Source |
| --- | --- | --- |
| Analog Devices TMC9660 | Two-phase stepper control, A/B/N feedback, UART and device configuration | [TMC9660 datasheet](https://www.analog.com/media/en/technical-documentation/data-sheets/tmc9660.pdf) · [Configuration and bootstrapping](https://www.analog.com/en/resources/app-notes/an-2601.html) |
| Texas Instruments TPS7A2433DBVR | 3.3 V fixed-output regulator for the VCCIO rail | [TPS7A24 datasheet](https://www.ti.com/lit/ds/symlink/tps7a24.pdf) |
| Molex 43045-0400 and 43045-0800 | P19 and P16 header dimensions, cavity numbering and PCB hole pattern | [Molex drawing SD-43045-001](https://www.molex.com/content/dam/molex/molex-dot-com/products/automated/en-us/salesdrawingpdf/430/43045/430450400_sd.pdf) |
| Phoenix Contact 1777545 | Two-position terminals used for P10 and both motor windings | [Terminal block product data](https://www.phoenixcontact.com/en-us/products/printed-circuit-board-terminal-mkds-5n-hv-2-zb-635-1777545) |
| Waveshare RP2350-Zero | Module layout, USB-C, pinout and BOOT/RESET controls | [Waveshare board documentation](https://www.waveshare.com/wiki/RP2350-Zero) · [Board schematic](https://files.waveshare.com/wiki/RP2350-Zero/RP2350_Zero.pdf) |
| Raspberry Pi RP2350 | USB and UART peripherals used by the bridge firmware | [RP2350 datasheet](https://pip.raspberrypi.com/documents/RP-008373-DS-rp2350-datasheet.pdf) · [Raspberry Pi documentation](https://www.raspberrypi.com/products/rp2350/) |

The driver layout derives from the Analog Devices ADRD3161 design. Rev 1 connector assignments and fabrication dimensions are documented in the project files. [ADI reference design](https://developer.analog.com/docs/system-level/solutions/reference-designs/adrd3161-01z/index.html) · [Rev 1 KiCad project](../hardware/driver/TMC9660-Rev1.kicad_pro)

## Encoder and harness

| Part | Information used | Source |
| --- | --- | --- |
| ams OSRAM AS5047U-HTSM | 5 V supply configuration, magnetic angle sensing and incremental A/B/index outputs | [Manufacturer datasheet, hosted by Mouser](https://www.mouser.com/datasheet/3/5912/1/AS5047U_DS000637_1_01.pdf) |
| Texas Instruments SN74AHCT125QPWRQ1 | 5 V buffer for the A/B/Z cable outputs | [SN74AHCT125-Q1 datasheet](https://www.ti.com/lit/ds/symlink/sn74ahct125-q1.pdf) |
| Molex 43045-0814 | J1 vertical eight-position header with gold mating contacts | [Molex header datasheet](https://www.molex.com/en-us/products/part-detail/430450814?display=pdf&download=true) |
| Molex 43025-0810 | Eight-position receptacle housing at each harness end | [Receptacle specification](https://www.molex.com/en-us/products/part-detail/430250810) · [Housing drawing](https://www.molex.com/content/dam/molex/molex-dot-com/products/automated/en-us/salesdrawingpdf/430/43025/430251010_sd.pdf) |
| Molex 43030-0009 | Select-gold female crimp terminal for 20–24 AWG wire | [Terminal drawing](https://www.molex.com/content/dam/molex/molex-dot-com/products/automated/en-us/salesdrawingpdf/430/43030/430300001_sd.pdf) |
| SP64SCDM | Ø6 × 4 mm diametrically magnetized samarium cobalt magnet | [Supplier specification](https://www.first4magnets.com/product/6mm-dia-x-4mm-thick-diametrically-magnetised-samarium-cobalt-magnet-03kg-pull-19432) |

[Wiring](wiring.md) · [Mechanical fit](../mechanical/README.md) · [Fabrication](../manufacturing/README.md)
