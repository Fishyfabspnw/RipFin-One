# RipFin One Rev 1 fabrication and assembly

| File | Use |
| --- | --- |
| [PCB upload ZIP](RipFin-One-PCB.zip) | Current copper, mask, silkscreen, paste, outline and separate drill files |
| [Complete manufacturing ZIP](RipFin-One-Manufacturing.zip) | Same board outputs with the matching BOM and CPL |
| [BOM](RipFin-One-BOM.csv) Â· [CPL](RipFin-One-CPL.csv) | Full assembly data for 91 placements |
| [Fabrication drawing](RipFin-One-Fabrication-Drawing.pdf) | Outline, mounting coordinates, drill table and production notes |

## Bare PCB

- **106.00 Ã— 45.75 mm**, four-layer **1.60 mm FR-4 TG155**, ENIG, green solder mask and white silkscreen. Copper is 1 oz outer and 2 oz inner. Confirm the stackup with the fabricator.
- **439 standard tented vias**, **0.30 mm drill** and **0.504 mm copper diameter**. Use standard fabrication without epoxy fill or copper capping.
- Retain **484 plated holes** and **7 separate non-plated holes**. The mounting hole centers are X **2.40 / 102.75 mm** and Y **4.00 / 42.50 mm** from the upper-left, per the drawing.

## Assembly

Use the full BOM and CPL, including the five edge connectors, driver IC and the U4A/U4B module sockets. Keep the supplied vented paste apertures and confirm the stencil and reflow process with the assembler. The plug-in Waveshare module, motor, encoder and harness are sourced separately. [A/B/Z and host wiring](../../docs/wiring.md)

## JLCDFM results

The matching PCB and full SMT checks both returned **0 red findings**. JLCPCB process review is pending for these yellow findings.

| Review item | Findings | What to review |
| --- | --- | --- |
| PCB drill classification | 14 | The checker flags the seven NPTH holes on both faces. Keep the separate NPTH program and confirm the layer classification. |
| SMT P19 hole fit | 4 | Confirm assembly fit for the drawingâ€™s finished Ã˜1.02 Â± 0.05 mm holes. |
| SMT edge connector overhang | 5 | Confirm the carrier and assembly sequence clears P10, P3A, P3B, P16 and P19. |
| SMT thermal paste | 10 | Confirm solder coverage for the supplied vented apertures at U2, U6 and Q1â€“Q8. |

[Matching DFM data](../../docs/checks/driver-dfm.json) Â· [JLCDFM viewer](https://jlcdfm.com/viewer?pcbUploadFileId=653753793690734593) Â· [Molex P19 drawing](https://www.molex.com/content/dam/molex/molex-dot-com/products/automated/en-us/salesdrawingpdf/430/43045/430450400_sd.pdf) Â· [ADI thermal-pad assembly guidance](https://www.analog.com/en/resources/app-notes/smt-assembly-and-pcb-design-guidelines-for-maxims-standard-wirebonded-quad-flatpack.html)
