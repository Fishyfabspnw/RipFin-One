# Wiring and bring-up

## Rev 1 driver connectors

| Ref | Purpose | Pins |
| --- | --- | --- |
| P10 | DC input | 1 GND · 2 +VIN |
| P3B | Motor winding A | Board marks 3 A− (VX2) and 4 A+ (UX1) |
| P3A | Motor winding B | Board marks 1 B− (Y2) and 2 B+ (WY1) |
| P19 | Host motion command | 1 STEP · 2 DIR · 3 EN (active high) · 4 GND |
| P16 | HT-06A encoder | 1 +5 V · 2 GND · 3 A · 4 B · 5 Z/index · 6–8 unused |
| U4 | USB-to-UART bridge | Socket for the Waveshare RP2350-Zero |

The underside numbers the two motor terminals together from 1 to 4. Land one complete winding pair on each terminal. Use the printed labels to orient the driver and the connector drawing to identify cavity numbers. [Rev 1 underside](renders/driver-bottom.png) · [Micro-Fit header drawing](https://www.molex.com/content/dam/molex/molex-dot-com/products/automated/en-us/salesdrawingpdf/430/43045/430450400_sd.pdf)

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

The released harness uses two 43025-0810 housings, ten 43030-0009 gold-plated contacts and stranded 22 AWG, 200 °C PTFE wire. The crimp terminal drawing specifies 20–24 AWG for this part. [Harness map](../hardware/encoder/harness-map.csv) · [Housing specification](https://www.molex.com/en-us/products/part-detail/430250810) · [Crimp terminal drawing](https://www.molex.com/content/dam/molex/molex-dot-com/products/automated/en-us/salesdrawingpdf/430/43030/430300001_sd.pdf)

## First powered checks

1. Check pin-for-pin harness continuity, supply polarity and winding pairs with power off. Secure the unloaded motor and start with a current-limited supply and P19 EN held low.
2. Verify +5 V at P16 pin 1 relative to pin 2. Connect to the RP2350 USB-to-UART bridge and verify the TMC9660’s ABN1 input assignments. A, B and index use TMC GPIO 17, 18 and 14 in the Rev 1 configuration. [Rev 1 interface settings](../firmware/tmc9660-interface.toml)
3. Turn the shaft by hand with motion disabled. Check for 4,096 decoded counts and one index pulse per turn, then follow the encoder alignment procedure before enabling closed-loop motion. [HT-06A commissioning steps](ht-06a-n17-11-setup.pdf#page=2)

[Mechanical fit](../mechanical/README.md) · [Firmware setup](../firmware/README.md) · [Datasheets](datasheets.md)
