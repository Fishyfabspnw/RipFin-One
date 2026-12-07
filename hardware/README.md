# KiCad hardware source

| Board | Project | Editable files |
| --- | --- | --- |
| TMC9660 Rev 1 driver | [Rev 1 project](driver/TMC9660-Rev1.kicad_pro) | [PCB](driver/TMC9660-Rev1.kicad_pcb) · [Custom rules](driver/TMC9660-Rev1.kicad_dru) |
| HT-06A encoder | [HT-06A project](encoder/NEMA17-HT-Encoder-HT-06A.kicad_pro) | [PCB](encoder/NEMA17-HT-Encoder-HT-06A.kicad_pcb) · [Schematic](encoder/NEMA17-HT-Encoder-HT-06A.kicad_sch) · [Engineering BOM](encoder/BOM.csv) |

Open the `.kicad_pro` file in KiCad 10 with the standard symbol, footprint and 3D model libraries installed. Project libraries and STEP models are beside the design files. The Rev 1 driver is an editable PCB project derived from the Analog Devices ADRD3161 layout. [ADI reference design](https://developer.analog.com/docs/system-level/solutions/reference-designs/adrd3161-01z/index.html)

## Rerun the KiCad checks

From the repository root, run the checks with each project’s configured rules.

```sh
kicad-cli pcb drc --exit-code-violations hardware/driver/TMC9660-Rev1.kicad_pcb
kicad-cli pcb drc --schematic-parity --exit-code-violations hardware/encoder/NEMA17-HT-Encoder-HT-06A.kicad_pcb
kicad-cli sch erc --exit-code-violations hardware/encoder/NEMA17-HT-Encoder-HT-06A.kicad_sch
```

[Saved reports](../README.md#verification) · [Board renders](../docs/renders/README.md) · [Datasheets](../docs/datasheets.md)
