# RipFin One and HT-06A mechanical files

The driver outline is **106.00 × 45.75 mm**. The current fabrication drawing gives the mounting hole centers from the upper-left corner of the outline. [RipFin One fabrication drawing](../manufacturing/driver/RipFin-One-Fabrication-Drawing.pdf)

The HT-06A mounts to a compatible rear-shaft NEMA 17 motor on four 4 mm spacers. Face the sensor toward the magnet. Dry-fit the Ø6 × 4 mm diametric SmCo magnet in the jig, verify the shaft clearance and let the adhesive cure before mounting the PCB. The reference magnet-to-sensor gap is about 0.9 mm. Check that the assembled shaft turns freely. [Manual p. 5 · Magnet](../docs/manual/page-05-shaft-magnet.pdf) · [Manual p. 6 · Encoder and cover](../docs/manual/page-06-encoder-mounting.pdf)

| File | Use |
| --- | --- |
| [HT-06A encoder STEP](encoder/NEMA17-HT-Encoder-HT-06A.step) | Board and component envelope for fit checks |
| [HT-06A centering guide STL](encoder/HT-06A-Centering-Guide.stl) | Aligns the Ø6 × 4 mm shaft magnet |

[Magnet specification](../docs/datasheets.md#encoder-and-harness) · [Motor views](../docs/renders/README.md#ht-06a-encoder)

## Cover fit reference

H5 and H6 are the M3 cover standoff holes. Fit the cover after the motor, magnet and connector clearances are checked. [Cover installed](../docs/renders/ht06a-cover-installed.png) · [Cover lifted](../docs/renders/ht06a-cover-lifted.png) · [Reference STL](encoder/HT-05B-Encoder-Cover.stl) · [Reference STEP](encoder/HT-05B-Encoder-Cover.step)

The encoder PCB targets 125 °C. Validate the assembled PCB, cable, cover and adhesive for your operating temperature.
