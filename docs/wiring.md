# RipFin One wiring and bring-up

## Driver connectors

Orient the **106.00 × 45.75 mm** board with the connector edge facing you and USB-C on the left. The row runs **U4, P19, P16, P3A (winding B), P3B (winding A), P10**. [Labeled component side](renders/driver-connector-locator.svg) · [Underside pin markings](renders/driver-back-pinout.webp) · [Manual p. 3](manual/page-03-driver-pinouts.pdf)

| Ref | Purpose | Pins |
| --- | --- | --- |
| P10 | Fused DC input | 1 GND · 2 VIN+ |
| P3A | Motor winding B | 1 B− (Y2) · 2 B+ (WY1) |
| P3B | Motor winding A | 1 A− (VX2) · 2 A+ (UX1) |
| P19 | 3.3 V motion input | 1 STEP · 2 DIR · 3 EN (active high) · 4 GND |
| P16 | HT-06A encoder | 1 +5 V · 2 GND · 3 A · 4 B · 5 Z/index · 6–8 open |
| U4 | Removable USB bridge | Waveshare module socket for UART or SPI firmware |

Use a meter to identify the two isolated winding pairs before landing one pair on each motor terminal. Verify supply polarity with power disconnected. [Manual p. 8 · DC and windings](manual/page-08-dc-and-windings.pdf) · [Manual p. 10 · STEP, DIR and EN](manual/page-10-step-dir-enable.pdf)

## HT-06A harness

Match the same cavity numbers at both ends. Check the mating-face orientation and latch before crimping. [Manual p. 4 · J1 pinout](manual/page-04-encoder-pinout.pdf) · [Manual p. 9 · Cable build](manual/page-09-encoder-cable.pdf)

| Encoder J1 | Driver P16 | Signal |
| --- | --- | --- |
| 1 | 1 | +5 V |
| 2 | 2 | GND |
| 3 | 3 | A |
| 4 | 4 | B |
| 5 | 5 | Z/index |
| 6–8 | 6–8 | Leave open |

![HT-06A J1 motor-face pinout with pin 1 at the lower left](renders/encoder-j1-pinout.svg)

The harness uses two 43025-0810 housings, ten 43030-0009 contacts and stranded 22 AWG, 200 °C PTFE wire. The contact drawing specifies 20–24 AWG. Keep the encoder bundle separate from the motor winding leads. [Harness map](../hardware/encoder/harness-map.csv) · [Housing and terminal references](datasheets.md#encoder-and-harness)

## First powered checks

1. With DC and USB disconnected, check P10 polarity, winding isolation and pin-for-pin harness continuity. Secure the motor and keep P19 EN low. [Manual p. 12 · First power](manual/page-12-first-power.pdf)
2. Apply current-limited DC set for your board and motor. Verify about +5 V across P16 pins 1 and 2 with a breakout. The UART bridge uses 115,200 baud, device 1 and host address 255. In the driver, ABN1 uses GPIO 17 for A, GPIO 18 for B and GPIO 14 for index. [Interface settings](../firmware/tmc9660-interface.toml) · [Manual p. 13 · Bootstrap](manual/page-13-bootstrap.pdf)
3. With motion disabled, turn the shaft by hand and check for 4,096 decoded counts and one index pulse per turn. Check phase-current sensing before a short low-current jog, then match encoder direction and complete ABN alignment. [Manual p. 14 · Encoder checks](manual/page-14-encoder-check.pdf) · [Manual p. 15 · Motor tuning](manual/page-15-motor-tuning.pdf)

[First setup checklist](../README.md#first-setup) · [Manual p. 27 · Socket and probe pinouts](manual/page-27-service-pins.pdf)
