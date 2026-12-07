# Mechanical files

The HT-06A assembly fits the motor end of the Rev 1 system. Mount the sensor face toward the shaft magnet on four 4 mm spacers. The modeled magnet-to-sensor gap is about 0.9 mm. Check the gap and screw reach on your motor. [Illustrated encoder fit guide](../docs/ht-06a-n17-11-setup.pdf)

| File | Use |
| --- | --- |
| [HT-06A encoder STEP](encoder/NEMA17-HT-Encoder-HT-06A.step) | PCB and component envelope for fit checks |
| [HT-06A centering guide STL](encoder/HT-06A-Centering-Guide.stl) | Jig for seating the Ø6 × 4 mm diametric SmCo shaft magnet |

[Magnet specification](../docs/datasheets.md#encoder-and-harness)

## Cover fit reference

H5 and H6 are the two M3 cover standoff holes. These images illustrate the fit of the HT-05B reference cover and the down-facing Micro-Fit connection.

[Cover installed](../docs/renders/encoder-cover-installed.png) · [Cover lifted](../docs/renders/encoder-cover-lifted.png) · [Reference cover STL](encoder/HT-05B-Encoder-Cover.stl) · [Reference cover STEP](encoder/HT-05B-Encoder-Cover.step)

The assembled encoder targets 125 °C. Validate PCB materials, enclosure material and signal quality at the intended temperature.
