# RipFin One hardware sources

| Assembly | KiCad 10 project | Design files |
| --- | --- | --- |
| **RipFin One Rev 1** | [Project](driver/RipFin-One.kicad_pro) | [PCB](driver/RipFin-One.kicad_pcb) Â· [Root schematic](driver/RipFin-One.kicad_sch) Â· [Custom rules](driver/RipFin-One.kicad_dru) |
| **HT-06A encoder** | [Project](encoder/NEMA17-HT-Encoder-HT-06A.kicad_pro) | [PCB](encoder/NEMA17-HT-Encoder-HT-06A.kicad_pcb) Â· [Schematic](encoder/NEMA17-HT-Encoder-HT-06A.kicad_sch) |

Open the KiCad projects with standard KiCad 10 libraries installed. Keep each project folder together so its local library tables, footprints, models, symbols and child sheets resolve.

## RipFin One driver

The 106.00 Ã— 45.75 mm board is the current Rev 1 release layout. Its six-sheet schematic was reconstructed from the PCB and checked for PCB connectivity parity. P3A and P3B are preserved as printed on the board. Use the matching assembly BOM and CPL for orders. U4 appears as a carrier in KiCad and as sockets U4A and U4B in the assembly files. [Fabrication files](../manufacturing/driver/README.md) Â· [Wiring](../docs/wiring.md) Â· [ADI reference design](https://developer.analog.com/docs/system-level/solutions/reference-designs/adrd3161-01z/index.html)

## Rerun the KiCad checks

Run these commands from the repository root with KiCad 10 installed.

~~~sh
kicad-cli pcb drc --schematic-parity --exit-code-violations hardware/driver/RipFin-One.kicad_pcb
kicad-cli pcb drc --schematic-parity --exit-code-violations hardware/encoder/NEMA17-HT-Encoder-HT-06A.kicad_pcb
kicad-cli sch erc --exit-code-violations hardware/encoder/NEMA17-HT-Encoder-HT-06A.kicad_sch
~~~

The driver parity report has zero violations, unconnected items and schematic mismatches. The driver ERC report records the documented U6 RESET-to-GND case. ADI specifies grounding RESET when it is unused. [Driver DRC](../docs/checks/driver-drc.json) Â· [Driver ERC](../docs/checks/driver-erc.json) Â· [MAX25210 datasheet, p. 8](https://www.analog.com/media/en/technical-documentation/data-sheets/MAX25210.pdf#page=8)
