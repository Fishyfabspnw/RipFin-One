# RipFin One datasheets and drawings

## Driver and bridge

| Part | Information used | Source |
| --- | --- | --- |
| Analog Devices **TMC9660ATB+T**, U2 | Two-phase control, current sensing, ABN1 feedback, STEP/DIR and host UART/SPI | [Datasheet](https://www.analog.com/media/en/technical-documentation/data-sheets/tmc9660.pdf) Â· [Parameter Mode reference](https://www.analog.com/media/en/technical-documentation/data-sheets/tmc9660-parameter-mode-reference-manual.pdf) |
| Texas Instruments **TPS7A2433DBVR**, U5 | 3.3 V fixed regulator for VCCIO | [TPS7A24 datasheet](https://www.ti.com/lit/ds/symlink/tps7a24.pdf) |
| Analog Devices **MAX25210ATAB9/V+**, U6 | Low-voltage supply, RESET and TIMEOUT behavior | [MAX25210 datasheet](https://www.analog.com/media/en/technical-documentation/data-sheets/MAX25210.pdf#page=8) |
| Texas Instruments **TXU0204PWR** and **TXU0304PWR**, U12 and U14 | UART and SPI voltage translation and output enable | [TXU0204 datasheet](https://www.ti.com/lit/ds/symlink/txu0204.pdf) Â· [TXU0304 datasheet](https://www.ti.com/lit/ds/symlink/txu0304.pdf) |
| JieJie Microelectronics **JMSL1006AG-13**, Q1â€“Q8 | Power MOSFET package and ratings for the motor bridges | [Part and manufacturer datasheet at LCSC](https://www.lcsc.com/product-detail/C2890417.html) |
| **Waveshare RP2350-Zero** and **RP2040-Zero** | U4 module pinouts, USB-C, BOOT and RESET | [RP2350-Zero](https://www.waveshare.com/wiki/RP2350-Zero) Â· [RP2040-Zero](https://www.waveshare.com/wiki/RP2040-Zero) Â· [RP2350 module schematic](https://files.waveshare.com/wiki/RP2350-Zero/RP2350_Zero.pdf) |
| **Raspberry Pi RP2350** | USB and UART/SPI peripherals used by the bridge | [RP2350 datasheet](https://pip.raspberrypi.com/documents/RP-008373-DS-rp2350-datasheet.pdf) |
| Molex **43045-0800**, P16 | Right-angle eight-position encoder header | [P16 product data and drawing](https://www.molex.com/en-us/products/part-detail/430450800) |
| Molex **43045-0400**, P19 | Right-angle four-position host header and finished PCB hole fit | [P19 drawing](https://www.molex.com/content/dam/molex/molex-dot-com/products/automated/en-us/salesdrawingpdf/430/43045/430450400_sd.pdf) |
| Phoenix Contact **1777545**, P10/P3A/P3B | Two-position DC and winding terminals | [Terminal block drawing and product data](https://www.phoenixcontact.com/en-us/products/printed-circuit-board-terminal-mkds-5n-hv-2-zb-635-1777545) |

The RipFin One circuit derives from the Analog Devices ADRD3161 reference. Use the current board files for its footprint, dimensions and pin assignments. [ADI reference design](https://developer.analog.com/docs/system-level/solutions/reference-designs/adrd3161-01z/index.html) Â· [RipFin One project](../hardware/driver/RipFin-One.kicad_pro)

## Bootstrapping and host communication

- Board startup, boot profiles and UBLTools. [ADI AN-2601](https://www.analog.com/en/resources/app-notes/an-2601.html)
- SPI framing, loading the addon to RAM and entering Parameter Mode. [ADI AN-2629](https://www.analog.com/en/resources/app-notes/an-2629.html) Â· [ADI AN-2630](https://www.analog.com/en/resources/app-notes/an-2630.html)
- Current pin assignments and first-power procedure. [RipFin One wiring](wiring.md) Â· [Setup manual](manual/README.md)

## Encoder and harness

| Part | Information used | Source |
| --- | --- | --- |
| ams OSRAM **AS5047U-HTSM**, U1 | 5 V supply configuration, shaft-angle sensing and incremental A/B/index outputs | [Manufacturer datasheet hosted by Mouser](https://www.mouser.com/datasheet/3/5912/1/AS5047U_DS000637_1_01.pdf) |
| Texas Instruments **SN74AHCT125QPWRQ1**, U2 | 5 V output buffer for encoder A/B/Z | [SN74AHCT125-Q1 datasheet](https://www.ti.com/lit/ds/symlink/sn74ahct125-q1.pdf) |
| Molex **43045-0814**, J1 | Vertical eight-position header with gold mating contacts | [J1 product data](https://www.molex.com/en-us/products/part-detail/430450814) |
| Molex **43025-0810** | Eight-position receptacle at each encoder cable end | [Housing specification](https://www.molex.com/en-us/products/part-detail/430250810) Â· [Housing drawing](https://www.molex.com/content/dam/molex/molex-dot-com/products/automated/en-us/salesdrawingpdf/430/43025/430251010_sd.pdf) |
| Molex **43030-0009** | Select-gold female terminal for 20â€“24 AWG wire | [Terminal drawing](https://www.molex.com/content/dam/molex/molex-dot-com/products/automated/en-us/salesdrawingpdf/430/43030/430300001_sd.pdf) |
| **SP64SCDM** | Nominal Ã˜6 Ã— 4 mm diametrically magnetized SmCo shaft magnet | [Supplier specification](https://www.first4magnets.com/us/product/diametrically-magnetised-samarium-cobalt-disc-magnet-1-4-in-dia-x-5-32-in-thick-066lbs-pull-19432) |

[Mechanical fit](../mechanical/README.md) Â· [Fabrication](../manufacturing/README.md)
