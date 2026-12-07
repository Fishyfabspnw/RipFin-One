# TMC9660 Rev 1 manufacturing instructions

## Bare PCB

- Finished outline **74.60 × 64.60 mm**. Four-layer 1.60 mm FR-4 with ENIG, 1 oz outer copper and 2 oz inner copper.
- Apply IPC-4761 Type VII epoxy fill and copper caps to the 110 marked vias. Use both complete drill files in the production ZIP. Keep the plated component holes and non-plated mechanical holes open. [Via-fill coordinates](Via-Fill-Coordinates.csv) · [Via-fill artwork](TMC9660-Selective-Via-Fill.sk)
- P19 pins 1–4 require **Ø1.02 ± 0.05 mm finished plated holes**. The Gerber coordinates are X 71.955 and 74.955 mm at Y +1.695 and +4.695 mm. Fit-check the header before hand soldering. [Molex drawing SD-43045-001](https://www.molex.com/content/dam/molex/molex-dot-com/products/automated/en-us/salesdrawingpdf/430/43045/430450400_sd.pdf)

## Stencil and assembly

- Use the supplied paste artwork for both faces. The top stencil uses **0.10 mm foil** and slotted apertures under U2 and Q1–Q8, with **77.7%** land coverage at U2 and **72.5%** at each power MOSFET.
- Use 5 mm handling rails on both 74.6 mm edges with fiducials for both reflow passes. Depanel before hand soldering the through-hole parts. Install the RP2350-Zero module in its sockets after board assembly. [Module pinout](https://www.waveshare.com/wiki/RP2350-Zero)
- D2 cathode faces the enable buffer. D4 cathode faces Q8 gate. Q14 pin 3 goes to LS_Y2 and pin 4 to ground. [Rev 1 layout](../../hardware/driver/TMC9660-Rev1.kicad_pcb)

[Production Gerbers and drills](TMC9660-Rev1-JLC-Production.zip) · [BOM](TMC9660-Rev1-BOM.csv) · [Placement](TMC9660-Rev1-CPL.csv) · [Slotted stencil artwork](TMC9660-Rev1-Slotted-Stencil-Artwork.zip)
