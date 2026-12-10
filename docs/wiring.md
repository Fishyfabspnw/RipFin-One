# Wiring and bring-up

## Rev 1 driver connectors

These connector markings apply to the **74.60 × 64.60 mm** fabrication board. [Current driver layout](#current-driver-layout)

| Ref | Purpose | Pins |
| --- | --- | --- |
| P10 | DC input | 1 GND · 2 +VIN |
| P3B | Motor winding A | Board marks 3 A− (VX2) and 4 A+ (UX1) |
| P3A | Motor winding B | Board marks 1 B− (Y2) and 2 B+ (WY1) |
| P19 | Host motion command | 1 STEP · 2 DIR · 3 EN (active high) · 4 GND |
| P16 | HT-06A encoder | 1 +5 V · 2 GND · 3 A · 4 B · 5 Z/index · 6–8 unused |
| U4 | USB-to-UART bridge | Socket for the Waveshare RP2350-Zero |

The underside numbers the two motor terminals together from 1 to 4. Land one complete winding pair on each terminal. Use the printed labels to orient the driver and the connector drawing to identify cavity numbers. [Rev 1 fabrication board underside](renders/rev1-fabrication-underside.png) · [Micro-Fit header drawing](https://www.molex.com/content/dam/molex/molex-dot-com/products/automated/en-us/salesdrawingpdf/430/43045/430450400_sd.pdf)

## Current driver layout

On the **106.00 × 45.75 mm** board, face the connector edge with USB-C at the left. The row runs **U4, P19, P16, P3A (winding B), P3B (winding A), P10**. Each winding terminal has its own pins 1 and 2. P3A is **1 B−, 2 B+** and P3B is **1 A−, 2 A+**. P10, P16 and P19 use the pin assignments in the table above. [Labeled component side](renders/driver-connector-locator.svg) · [Underside pin markings](renders/driver-back-pinout.webp)

## HT-06A harness

Connect the same cavity numbers on both ends. The two female plug mating-face views are on page 1 of the illustrated HT-06A guide. [Illustrated guide](ht-06a-n17-11-setup.pdf)

| Encoder J1 | Driver P16 | Signal |
| --- | --- | --- |
| 1 | 1 | +5 V |
| 2 | 2 | GND |
| 3 | 3 | A |
| 4 | 4 | B |
| 5 | 5 | Z/index |
| 6–8 | 6–8 | Leave open |

![Encoder J1 motor-face pinout with pin 1 at the lower left](renders/encoder-j1-pinout.svg)

The released harness uses two 43025-0810 housings, ten 43030-0009 gold-plated contacts and stranded 22 AWG, 200 °C PTFE wire. The crimp terminal drawing specifies 20–24 AWG for this part. [Harness map](../hardware/encoder/harness-map.csv) · [Housing specification](https://www.molex.com/en-us/products/part-detail/430250810) · [Crimp terminal drawing](https://www.molex.com/content/dam/molex/molex-dot-com/products/automated/en-us/salesdrawingpdf/430/43030/430300001_sd.pdf)

## First powered checks

1. Check pin-for-pin harness continuity, supply polarity and winding pairs with power off. Secure the unloaded motor and start with a current-limited supply and P19 EN held low.
2. Verify +5 V at P16 pin 1 relative to pin 2. Connect to the RP2350 USB-to-UART bridge and verify the TMC9660’s ABN1 input assignments. A, B and index use TMC GPIO 17, 18 and 14 in the Rev 1 configuration. [Rev 1 interface settings](../firmware/tmc9660-interface.toml)
3. Turn the shaft by hand with motion disabled. Check for 4,096 decoded counts and one index pulse per turn, then follow the encoder alignment procedure before enabling closed-loop motion. [HT-06A commissioning steps](ht-06a-n17-11-setup.pdf#page=2)

[Mechanical fit](../mechanical/README.md) · [Firmware setup](../firmware/README.md) · [Datasheets](datasheets.md)
