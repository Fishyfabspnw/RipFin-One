# TMC9660 add-on for Klipper and Mainsail

**Rev 1 · Beta Release v1**

The add-on adds a TMC9660 sidebar for tuning and diagnostics in Mainsail v2.19.0. A Klipper module talks to each Rev 1 driver over its RP2350 USB-to-UART bridge. Klipper sends STEP, DIR and EN to P19.

[Installer ZIP](https://raw.githubusercontent.com/Fishyfabspnw/tmc9660-nema17-servo/main/firmware/mainsail/tmc9660-mainsail-install.zip) · [Klipper module source](klippy/extras/tmc9660.py) · [Rev 1 configuration example](rev1.example.cfg)

## Before installing

- Use an idle printer with a working Klipper, Moonraker and Mainsail installation. SSH into the Linux host as the account that runs Klipper. The installer uses Python 3.8 or later. [Klipper installation guide](https://www.klipper3d.org/Installation.html)
- Commission the Rev 1 driver with its motor-specific power settings and the Rev 1 UART, ABN1 and STEP/DIR settings. Flash the RP2350 bridge, connect its USB cable and close any serial tool using the port. [Rev 1 firmware](../README.md) · [Wiring and bring-up](../../docs/wiring.md)

## Install

Run these commands on the printer host. Keep the ZIP for uninstall.

```sh
curl --fail --location \
  'https://raw.githubusercontent.com/Fishyfabspnw/tmc9660-nema17-servo/main/firmware/mainsail/tmc9660-mainsail-install.zip' \
  --output "$HOME/tmc9660-mainsail-install.zip"
python3 "$HOME/tmc9660-mainsail-install.zip"
```

1. Select the USB adapter for each commissioned X or Y drive when prompted. Press Enter to configure that axis later. Setup checks that the selected adapter responds as a commissioned two-phase stepper with STEP/DIR available.
2. Let setup request a Klipper restart through Moonraker. If setup asks you to restart manually, restart the Klipper service while the printer is idle.
3. Refresh the browser and open **TMC9660** in the Mainsail sidebar.

Use `--skip-ports` to install the files and assign USB ports later. The example shows how to set each `uart_port` to the adapter's stable `/dev/serial/by-id/` or `/dev/serial/by-path/` device. Verify 4,096 decoded counts per turn during Rev 1 HT-06A bring-up. The AS5047D SPI controls in the panel are for earlier encoder hardware. [Rev 1 example](rev1.example.cfg) · [Encoder commissioning](../../docs/wiring.md#first-powered-checks)

| Option | Purpose |
| --- | --- |
| `--klipper-dir PATH` | Override the Klipper source directory |
| `--printer-config PATH` | Override the active `printer.cfg` path |
| `--mainsail-dir PATH` | Override the Mainsail web directory, normally `$HOME/mainsail` |
| `--moonraker-port PORT` | Use a local Moonraker port other than 7125 |
| `--no-restart` | Restart Klipper manually after setup |

## Automatic backup

Before replacing any files, the installer saves `printer.cfg`, the previous Mainsail site including `config.json`, and any previous `tmc9660.py`. It prints the private `tmc9660-backup-*` folder beside the Mainsail web directory. Each reinstall makes another snapshot. The first backup remains the default restore point.

## Uninstall

With the printer idle, run the same ZIP with `--uninstall`.

```sh
python3 "$HOME/tmc9660-mainsail-install.zip" --uninstall
```

The command restores the previous Mainsail site and Klipper module state, removes the added driver settings and keeps unrelated `printer.cfg` edits. It prints a second folder, `tmc9660-uninstall-*`, with the files from immediately before uninstall. If a TMC9660 section in an included config still needs the module, the command tells you to disable that section before retrying. Refresh Mainsail after Klipper restarts.

Use the same path options if you installed to custom locations. To restore a specific saved backup, pass its full folder path.

```sh
python3 "$HOME/tmc9660-mainsail-install.zip" --uninstall --backup-dir "/path/to/tmc9660-backup-folder"
```

## Source and license

The ZIP contains the installer, the Klipper module and a prebuilt Mainsail v2.19.0 with the TMC9660 UI patch. A regular Mainsail update can replace the custom interface. [Installer source](install_pi.py) · [Upstream Mainsail v2.19.0 source](https://github.com/mainsail-crew/mainsail/tree/v2.19.0) · [TMC9660 UI patch](mainsail-v2.19.0-tmc9660.patch) · [GPL-3.0 license text](LICENSE)
