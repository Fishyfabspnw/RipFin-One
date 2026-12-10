# Ripfin One Rev 1 render gallery

[Wired assembly](#wired-assembly) · [Driver](#rev-1-driver) · [Connectors](#connector-locations) · [Motor and encoder](#ht-06a-encoder) · [Crimp housings](#crimp-housings) · [Magnet bonding](#magnet-bonding)

## Wired assembly

![Ripfin One driver wired to a covered NEMA 17 motor and HT-06A encoder](ripfin-one-wired-assembly.png)

The RP2350-Zero module, motor, encoder and harness are separate from the JLC driver-board assembly. Harness paths and wire colors are illustrative. [Wiring and pinouts](../wiring.md)

## Rev 1 driver

These views show the current **106.00 × 45.75 mm** layout. The **74.60 × 64.60 mm** fabrication board has its own reference image and manufacturing files. [Fabrication board underside](rev1-fabrication-underside.png) · [Fabrication package](../../manufacturing/driver/README.md)

| Angled component side | Angled underside |
| --- | --- |
| ![Ripfin One driver with the RP2350-Zero installed](driver-isometric.png) | ![Driver underside at an angle, showing the logo and pin labels](driver-back-isometric.webp) |

| Component side | Underside |
| --- | --- |
| ![Component side with USB-C at the lower left](driver-top.png) | ![Underside with the terminal markings and encoder pin labels](driver-bottom.png) |

### Connector locations

![Labeled driver connector row showing U4, P19, P16, P3A winding B, P3B winding A and P10](driver-connector-locator.svg)

| Connector row | Underside pin markings |
| --- | --- |
| ![Close-up of the driver connector row from the component side](driver-connector-detail.webp) | ![Close-up of the P10, winding, encoder and STEP/DIR pin markings](driver-back-pinout.webp) |

[Pin assignments for the pictured layout](../wiring.md#current-driver-layout)

## HT-06A encoder

| Motor face | Service face |
| --- | --- |
| ![HT-06A motor face with the magnetic sensor and J1 header](encoder-motor-side.png) | ![HT-06A service face with the SPI service pads](encoder-service-side.png) |

[J1 pinout on the encoder motor face](encoder-j1-pinout.svg)

| Cover installed | Cover lifted |
| --- | --- |
| ![Optional cover fitted to the HT-06A encoder and motor](ht06a-cover-installed.png) | ![Cover raised to show the encoder and Micro-Fit connection](ht06a-cover-lifted.png) |

## Crimp housings

Both renders show the cable plug mating face with its latch up.

| J1 and P16 encoder harness | P19 printer controller |
| --- | --- |
| ![Eight-cavity Micro-Fit housing shared by J1 and P16](p16-encoder-housing.png) | ![Four-cavity Micro-Fit housing for P19](p19-printer-housing.png) |

## Magnet bonding

The revised jig seats against the motor on a Ø8.8 mm locating ring. The Ø6.10 mm bore guides the nominal Ø6 mm magnet.

| Dry fit | Epoxy on the shaft tip | Seated cutaway |
| --- | --- | --- |
| ![Magnet above the revised guide seated on the motor](magnet-jig-dry-fit.png) | ![Thin epoxy film on the rear shaft tip](magnet-epoxy-application.png) | ![Cutaway through the magnet, guide ring and epoxy bond](magnet-jig-cutaway.png) |

[Wiring and pinouts](../wiring.md) · [Cover fit reference](../../mechanical/README.md#cover-fit-reference)
