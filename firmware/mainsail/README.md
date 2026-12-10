# RipFin One tuning guide for Klipper and Mainsail

**Rev 1 · Beta Release v1**

Use the **TMC9660** sidebar in Mainsail to tune a commissioned two-phase stepper, compare field-weakening speed, and watch encoder and drive feedback while printing. The installer pairs a custom Mainsail v2.19.0 build with the Klipper module that runs the tests. Use the USB-to-UART firmware for this add-on.

[Installer ZIP](https://raw.githubusercontent.com/Fishyfabspnw/RipFin-One/main/firmware/mainsail/tmc9660-mainsail-install.zip) · [Klipper module source](klippy/extras/tmc9660.py) · [Rev 1 configuration example](rev1.example.cfg)

[Install](#install) · [Run autotune](#two-phase-stepper-autotune) · [Compare field weakening](#compare-field-weakening) · [Read the live graphs](#live-view-and-encoder) · [Troubleshoot](#troubleshooting) · [Uninstall](#uninstall)

## How the add-on works

| Connection | What it carries |
| --- | --- |
| Klipper motion MCU → P19 | STEP, DIR and EN. Klipper plans the moves and sends the step pulses on its usual schedule. |
| HT-06A encoder → P16 | Incremental A, B and index signals. The TMC9660 uses them to close the motor position and velocity loops and commutate the two windings in FOC2. |
| Mainsail → Moonraker → Klipper → RP2350 USB-to-UART bridge | Starts tests, reads parameters and captures, and applies tuning settings. The RP2350 forwards these requests to the drive. |

The drive corrects motor tracking locally. Klipper keeps its planned coordinates. With both CoreXY motors connected, the add-on can estimate XY path error from their shaft encoders. The estimate covers shaft tracking. Use an independent measurement to quantify toolhead error from belt stretch, pulley slip or frame movement. [RipFin One wiring](../../docs/wiring.md) · [Klipper kinematics](https://www.klipper3d.org/Kinematics.html)

## Before installing

- Use an idle printer with working Klipper, Moonraker and Mainsail. SSH into the Linux host as the account that runs Klipper. The installer uses Python 3.8 or later. [Klipper installation guide](https://www.klipper3d.org/Installation.html)
- Commission the driver with the motor's current limit and stable starting gains, aligned ABN1 feedback, and the Rev 1 UART and STEP/DIR settings. Flash the RP2350 bridge, connect its USB cable, and close any serial tool using the port. [RipFin One firmware](../README.md) · [Wiring and bring-up](../../docs/wiring.md#first-powered-checks)
- Verify the encoder count and direction with motion disabled. The Rev 1 HT-06A setup uses 4,096 decoded counts per motor turn and one index pulse per turn. [Encoder commissioning](../../docs/wiring.md#first-powered-checks)

## Install

Run these commands on the printer host. Keep the ZIP for uninstall.

```sh
curl --fail --location \
  'https://raw.githubusercontent.com/Fishyfabspnw/RipFin-One/main/firmware/mainsail/tmc9660-mainsail-install.zip' \
  --output "$HOME/tmc9660-mainsail-install.zip"
python3 "$HOME/tmc9660-mainsail-install.zip"
```

1. Select the USB adapter for each commissioned X or Y drive when prompted. Connect the USB adapters one at a time if you need to identify them. Press Enter to configure that motor later. Setup checks for a two-phase stepper with STEP/DIR available at the Rev 1 UART settings.
2. Let setup request a Klipper restart through Moonraker. If setup asks you to restart manually, restart Klipper while the printer is idle.
3. Refresh your browser, open **TMC9660** in the sidebar, and select the drive in **Motor**. Open **Diagnostics → Drive status** to verify that it is initialized and has live readings. **Try demo** lets you explore simulated controls when the printer is unavailable.

### Configure the motor ports

Use `--skip-ports` to install the files and assign USB ports later. Each drive needs a `[tmc9660 stepper_x]` or `[tmc9660 stepper_y]` section alongside its existing Klipper stepper section. Set `uart_port` to that drive's stable `/dev/serial/by-id/` or `/dev/serial/by-path/` entry. The default Rev 1 baud rate is 115,200, the drive address is 1, and the host address is 255. On CoreXY, the motor selector names the two drive channels. A Cartesian X or Y jog can turn both motors. [Rev 1 configuration example](rev1.example.cfg) · [Klipper CoreXY kinematics](https://www.klipper3d.org/Kinematics.html#corexy-robots)

Use the existing stepper section for STEP, DIR, EN, microsteps, and distance per revolution. A manual **Run current** override requires `max_run_current` in the TMC9660 section. Set that limit from the commissioned motor and drive ratings. Klipper config current uses amperes RMS equivalent, while the drive's torque and flux limits use peak milliamps. The automatic field-weakening stage also needs `max_run_current` and a commissioned flux allowance. [Klipper module configuration](klippy/extras/tmc9660.py#L2296)

### Installer options

| Option | Purpose |
| --- | --- |
| `--skip-ports` | Install the add-on and assign motor ports later |
| `--klipper-dir PATH` | Override the Klipper source directory |
| `--printer-config PATH` | Override the active `printer.cfg` path |
| `--mainsail-dir PATH` | Override the Mainsail web directory, normally `$HOME/mainsail` |
| `--moonraker-port PORT` | Use a local Moonraker port other than 7125 |
| `--no-restart` | Restart Klipper manually after setup |

## Two-phase stepper autotune

1. Finish the print and clear the bed. Home X and Y, raise the nozzle clear of the bed and clips, and jog to the center of the test area. Verify a slow move in each direction. A 40 mm test box extends 20 mm from the current position on each side in X and Y.
2. Select one motor in **TMC9660 → Tuning**. Expand **Test settings** to choose **Full autotune**, **PI gains only**, or one loop. Set a box size and **Maximum test speed** that you've already run successfully. The default is a 40 mm box and up to 75 mm/s. The tests use the printer's active acceleration and stay within its travel and velocity limits.
3. Press **Start autotune** and watch the stage status and graphs. Motion-based stages use diagonals and straight moves. Allow several minutes for repeated motion and capture downloads. **Stop after current pattern** requests a stop between tests. Use the printer's emergency stop if motion needs to stop immediately.
4. Review the **Stage result** table and **Show trial details**. **Kept the baseline** means the tested gains failed to establish a repeatable improvement. A skipped loop can mean the move provided too little usable motion or current to measure it.
5. Click **Apply verified tune** for a full run or **Apply recommended gains** for a PI run when offered. The test has already restored the original settings. Apply loads the tested settings into the drive's RAM and queues them for saving. Repeat the same slow move and a representative corner or reversal before saving.
6. Click **Save all and restart Klipper** once you're satisfied. This writes pending settings for all drives to `printer.cfg` and restarts Klipper. Rehome before moving again. Then repeat the tuning procedure for the other drive and check the pair together. [Klipper SAVE_CONFIG](https://www.klipper3d.org/G-Codes.html#save_config)

### What each stage tunes

The preflight requires TMC9660 Parameter Mode with motor type `AP0=2`, commissioned ABN commutation and alignment, and a valid current limit. For a two-phase stepper, set `AP1` to the motor's full steps per revolution divided by four. A 200-full-step motor uses 50 pole pairs. The tuner reads the PWM clock and the velocity and position loop divisors (`AP3`, `AP135`, `AP153`) and tests gains at the commissioned scaling. [Parameter Mode Reference Manual](https://www.analog.com/media/en/technical-documentation/data-sheets/tmc9660-parameter-mode-reference-manual.pdf)

In a PI loop, the proportional gain (P) responds to the current error and the integral gain (I) responds to accumulated error. Current is the inner loop, followed by velocity and position. The tuner works outward so each loop is evaluated with the inner loops already tested.

| Stage | How it tests |
| --- | --- |
| Slow encoder check | Compares measured shaft travel with the commanded travel before running faster patterns. Helps catch feedback direction, scale, or alignment problems. |
| Torque current PI | Uses RamDebug to compare torque demand generated by STEP/DIR motion with measured torque current. With shared gains, the torque gains also tune the flux loop. |
| Flux current PI | With separate gains enabled, records short positive and negative flux offsets at standstill. It measures tracking, overshoot and settling in both directions and restores the offset after each pulse. |
| Velocity and position PI | Searches bounded P and I changes around the active gains. It scores tracking error, rejects excess peaks or current, and repeats the best candidate and baseline before offering a recommendation. **PI gains only** runs the current, velocity and position loops and checks the combined gains at two speeds. |
| STEP/DIR response and crawl tracking | Full autotune compares the drive's velocity feedforward and STEP response around the starting profile and checks low-speed following error. |
| Resonance filters | Full autotune looks for repeatable settling oscillations and trials a drive-side notch on velocity feedback or the torque target. A filter must reduce ringing on repeats and pass the final tracking checks. |
| Field weakening | Full autotune can test a bounded speed sweep on CoreXY. It looks for a repeatable improvement while tracking and staying inside the winding-current budget. The speed you enter is a cap. |
| Combined verification | Full autotune retests the proposed profile at normal, reduced and crawl speeds. It uses the commissioned current and I²t limits and restores the starting settings when the tests finish. |

### Read the autotune graphs

- **Latest capture** shows target and measured current on current-loop stages, or tracking error on velocity and position stages. The current trace shows how much of the winding-current budget the move used. Use it to check for overshoot and ringing after reversals.
- **Tracking by trial** compares RMS error and 95th-percentile error across gain candidates. Lower is better within the same loop and motion. The 95th percentile shows the level below which most samples fell. Check peak error as well, especially around corners. Current traces are plotted in amperes, current error figures use milliamps, and motion-loop errors use the drive's native units.
- **Stage result** and **Show trial details** identify the accepted gains and let you inspect the baseline and rechecks. A trial can have a low error score and still be rejected for current, travel, or repeatability.

## Compare field weakening

At higher speed, motor back EMF can use up the drive's available output voltage. Field weakening uses negative flux current to reduce effective motor flux and can extend the speed range. It consumes some of the same winding-current allowance as torque current. Judge it by measured speed and tracking on your printer, including acceleration out of corners. [TMC9660 datasheet and reference manuals](https://www.analog.com/en/products/tmc9660.html)

1. On a commissioned **CoreXY** printer, home X and Y and center the toolhead in a clear area. Select the motor to test and open **Tuning → Field Weakening**.
2. Enter **Starting speed** and **Highest test speed** in mm/s. Start with a speed that already tracks and use a conservative upper limit. Under **Test settings**, choose the **XY test box**, **Speed steps**, and **Tracking error limit**. Leave **Find field-weakening settings automatically** on unless you have a specific gain and voltage threshold to compare.
3. Click **Compare speeds**. The sweep runs a field-off baseline, tries each candidate within the current budget, and rechecks the baseline and fastest candidate. It measures steady encoder speed, following error, flux current and peak winding current. It restores the original settings after the comparison.
4. Review the speed graph and **Run details**. A **Confirmed** gain requires a tracked cruise at a higher measured speed and a successful recheck. If both profiles track the top setting, the sweep established that both can reach that speed. A pass with no measured cruise needs more clear travel or a lower test speed.
5. To save a field-weakening recommendation through the panel, run **Full autotune** at a suitable box size and speed cap. It runs its own sweep. If it includes a verified field-weakening result, apply the combined tune, repeat a representative move, and check tracking, current, and temperature before saving.

## Live View and Encoder

Open **Live View** during a print to see all five graphs for the configured motors together. It requests readings about twice per second and shows up to the latest 90 seconds while the view is open and visible. Use **Pause** and **Resume** to stop and resume sampling. Use **Fast capture** for events shorter than the live polling interval.

| Graph | How to read it |
| --- | --- |
| Velocity | Compare the measured velocity with the drive's target and ramp traces. A lag on acceleration can leave a following-error peak. |
| Torque and flux current | Compare requested and measured current in amperes. Look for separation during acceleration and negative flux during field weakening. |
| Following error | The drive's position PI error in native units. Look for repeatable spikes on reversals or steady error at crawl speed. |
| Input voltage | Watch for sag on acceleration or a rise during braking. |
| Chip temperature | Follow drive temperature over a longer test. This is chip telemetry. Winding load has its own I²t readout in **FOC settings**. |

The **Encoder** tab plots raw counts and shaft angle within one turn for the selected motor. A wrap at 360° is normal. With the motor unpowered and safe to turn, use **Read feedback**, **Mark count**, and **Check direction** to compare the signed count change after turning the shaft by hand. Verify the expected counts per turn before applying encoder settings. The **AS5047D SPI diagnostics** apply to earlier encoder hardware. Use **ABN1 feedback** for the Rev 1 HT-06A harness. [Encoder harness and bring-up](../../docs/wiring.md#first-powered-checks)

## Advanced tuning and diagnostics

| Where | How to use it |
| --- | --- |
| **Tuning → FOC settings** | Read PWM rate, voltage and current limits, and I²t winding load. For a measured resonance, choose the torque or velocity filter, enter the frequency and Q, then preview. Disable the motors before applying a manual filter or changing I²t. Repeat a slow move to validate the change. Klipper input shaping acts on commanded motion. The notch acts inside the drive. Test them together to verify the response. |
| **Tuning → Manual gains and current** | Select one value and click **Apply** to try it in RAM. Compare the same motion before and after. The PI numbers depend on the drive's commissioned scaling. Start with the baseline from the selected motor. |
| **Tuning → STEP/DIR response** | On CoreXY, compare the baseline with candidate feedforward, step extrapolation, timeout and speed-limit settings. Use **Apply tested STEP/DIR settings** if the comparison offers them, then repeat a move before saving. |
| **Diagnostics → Drive status** | Inspect initialization, current, voltage and drive status. Use **Initialize** with the printer idle and motors disabled, after resolving the underlying fault. |
| **Diagnostics → Scope** | Click **Start capture**, reproduce a move, then stop and **Export CSV**. Add up to four AP numbers for a slow capture that includes extra parameters. |
| **Diagnostics → Fast capture** | Select a signal group, sample rate and frame count. Start a capture, or arm a trigger and run the move. RamDebug records in the drive and downloads the data over UART for plotting and CSV export. |
| **Diagnostics → Path and drag tests** | With both CoreXY drives connected, run **CoreXY path error** to graph estimated XY tracking through the test pattern. **Drag map** compares torque-producing current on steady passes in both directions. Use it to locate repeatable load changes across the bed. |
| **Diagnostics → Parameters** | Look up axis parameters by name or AP number and read current values for comparison. Keep a copy of your commissioned settings before applying a new profile. |

For an isolated drive, the optional `[tmc9660]` section with `uart_port` and `mode` exposes **Bench connection**. Pick the mode that matches the chip's boot configuration. Parameter mode provides setup and feedback tools. Register and bootloader modes provide chip diagnostics. Use a configured stepper in **Motor** to run printer autotune. [Klipper module source](klippy/extras/tmc9660.py) · [ADI bootstrapping guide](https://www.analog.com/en/resources/app-notes/an-2601.html)

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| TMC9660 is missing from the sidebar | Refresh Mainsail and verify the custom build is installed in the directory served by the printer. A standard Mainsail update can replace the custom interface. Rerun the ZIP while idle to reinstall it. |
| Motor is missing or setup can't open its port | Confirm the `[tmc9660 stepper_x]` or `[tmc9660 stepper_y]` section, UART path, and serial permissions of the Klipper user. Close other serial tools and verify that each selected USB adapter is connected to its own commissioned drive. |
| Startup fails or autotune stays disabled | Check the Klipper console and **Drive status**. Resolve a drive fault, finish a paused or active print, and verify a ready Klipper connection. Home X and Y before starting a motion test. |
| Autotune reports encoder alignment or travel error | Start at low speed. Verify ABN1 counts per turn and direction, magnet alignment and coupling, and that the drive completed ABN initialization. Then rehome and repeat. |
| The cap is tripped or a move rings | Stop the test, verify winding load and current limits, and check belts, pulleys, and encoder mounting. Repeat a known-good slower move before trying gains again. |
| Following error shows up even at low speed | Capture position and current together near a reversal. Check repeatable binding, belt slack, encoder scaling and commutation alignment first. Once those check out, use **Full autotune** and review its crawl check and position-loop trial details. |
| Klipper shuts down with a TMC9660 error | Read the console message and `klippy.log` before clearing it. Diagnose the reported cause, initialize as needed, and rehome. |
| Applied settings track worse than the original profile | Restore your known-good TMC9660 config values, reload the commissioned drive profile to clear volatile changes, restart Klipper, and rehome before a repeat test. |

### Drive faults and following error

Klipper monitors each enabled drive over UART even when the browser is closed. Critical drive alarms, a drive following-error stop, lost ABN alignment, or repeated failed UART reads can put Klipper into shutdown. The console identifies the affected motor. The optional `following_error_limit` and `following_error_time` fields set a separate host-side position-error check in drive units and seconds. Run `DUMP_TMC STEPPER=stepper_x` in the console for a drive snapshot and the last recorded fault. Substitute `stepper_y` for the other drive. [Fault monitoring implementation](klippy/extras/tmc9660.py#L2171)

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

The FOC2 tuner uses the AP mappings and limits in the Parameter Mode Reference Manual, Rev 1, pp. 18–20, 41–42, 57–62, 67, 76 and 124. The Register Mode Reference Manual, Rev 0, pp. 25–32, covers FOC2 modulation and the current loops. The TMC9660 Datasheet, Rev 4, pp. 30–34 and 102, covers the two-winding servo configuration. [Analog Devices technical documentation](https://www.analog.com/en/products/tmc9660.html)
