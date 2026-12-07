"""Install or uninstall the TMC9660 add-on for Klipper and Mainsail."""
import argparse
import glob
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from urllib.error import URLError
from urllib.request import ProxyHandler, Request, build_opener
from zipfile import BadZipFile, ZipFile


SAVE_HEADER = b'#*# <---------------------- SAVE_CONFIG ---------------------->'
STEPPERS = ('stepper_x', 'stepper_y')
SECTION_HEADER = re.compile(r'(?m)^\s*\[([^\r\n]+?)\][ \t]*(?:[;#][^\r\n]*)?$')
SECTION_LINE = re.compile(rb'^[ \t]*(?:#\*#[ \t]*)?\[([^\]\r\n]+)\][ \t]*(?:[;#].*)?$')
SERIAL_SETTING = re.compile(r'(?mi)^\s*(?:serial|uart_port)\s*:\s*([^#;\r\n]+)')
UPLOAD_NAME = re.compile(r'\.tmc9660-upload-[a-f0-9]{32}\.zip')
PROBE = """
import sys
import serial
import tmc9660

try:
    with serial.Serial(sys.argv[1], 115200, timeout=.25, write_timeout=.25,
                       exclusive=True) as port:
        def exchange(request):
            port.reset_input_buffer()
            if port.write(request) != len(request):
                raise tmc9660.DriverError("Incomplete UART write")
            return port.read(9)

        drive = tmc9660.TMCL(exchange, 1, 255)
        if drive.get(tmc9660.MOTOR_TYPE) != 2:
            raise tmc9660.DriverError("Expected a commissioned two-phase stepper")
        if not drive.get(tmc9660.GENERAL_STATUS) & tmc9660.STEP_DIR_AVAILABLE:
            raise tmc9660.DriverError("STEP/DIR pins are not configured in the drive")
except (OSError, tmc9660.DriverError) as error:
    sys.exit(str(error))
"""


class InstallError(Exception):
    pass


def klipper_sections(config, visited=None, data=None):
    if visited is None:
        visited = set()
    config = config.resolve()
    if config in visited:
        return {}
    visited.add(config)
    data = config.read_bytes() if data is None else data
    text = data.split(SAVE_HEADER, 1)[0].decode('utf-8-sig').replace('\r\n', '\n')
    headers = list(SECTION_HEADER.finditer(text))
    sections = {}
    for index, header in enumerate(headers):
        name = header.group(1).strip()
        if name.lower().startswith('include '):
            pattern = config.parent / name[len('include '):].strip()
            for included in sorted(glob.glob(str(pattern))):
                sections.update(klipper_sections(Path(included), visited))
        else:
            end = headers[index + 1].start() if index + 1 < len(headers) else len(text)
            sections[name.lower()] = text[header.end():end]
    return sections


def add_driver_sections(original, ports):
    if not ports:
        return original
    newline = '\r\n' if b'\r\n' in original else '\n'
    additions = []
    for stepper, port in ports.items():
        if (stepper not in STEPPERS or not port.startswith('/dev/')
                or any(char.isspace() or char in '#;' for char in port)):
            raise InstallError('Invalid motor name or USB adapter path')
        additions.extend(('', '[tmc9660 %s]' % stepper, 'uart_port: ' + port,
                          'uart_baud: 115200', 'uart_address: 1', ''))
    before, marker, after = original.partition(SAVE_HEADER)
    if before and not before.endswith(b'\n'):
        before += newline.encode()
    return before + newline.join(additions).encode() + newline.encode() + marker + after


def write_atomic(path, data):
    permissions = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
    stream = tempfile.NamedTemporaryFile(dir=path.parent, prefix='.tmc9660-', delete=False)
    temp = Path(stream.name)
    try:
        with stream:
            stream.write(data)
        temp.chmod(permissions)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def state_path(site):
    return site.with_name('.%s-tmc9660-install.json' % site.name)


def install_state(site, module, config):
    path = state_path(site)
    if not path.is_file():
        return None
    state = json.loads(path.read_text(encoding='utf-8'))
    if Path(state['module']) != module or Path(state['config']) != config:
        raise InstallError('Use the same Klipper and printer.cfg paths as the tracked installation.')
    baseline = Path(state['baseline'])
    if baseline.parent != site.parent or not baseline.name.startswith('tmc9660-backup-'):
        raise InstallError('Invalid baseline path in %s.' % path)
    return state


def section_name(line):
    if line.startswith(b'\xef\xbb\xbf'):
        line = line[3:]
    match = SECTION_LINE.fullmatch(line.rstrip(b'\r\n'))
    return match.group(1).strip().decode('utf-8').lower() if match else None


def is_driver_section(name):
    return name == 'tmc9660' or name.startswith('tmc9660 ')


def driver_sections(data):
    return {name for line in data.split(SAVE_HEADER, 1)[0].splitlines()
            if (name := section_name(line)) and is_driver_section(name)}


def remove_driver_sections(data, names):
    result = []
    discard = False
    for line in data.splitlines(keepends=True):
        name = section_name(line)
        if name is not None:
            discard = name in names
        elif line.rstrip(b'\r\n') == SAVE_HEADER:
            discard = False
        if not discard:
            result.append(line)
    return b''.join(result)


def snapshot_files(backup, site, module, config_data):
    (backup / 'printer.cfg').write_bytes(config_data)
    if module.exists() or module.is_symlink():
        shutil.copy2(module, backup / 'tmc9660.py', follow_symlinks=False)
    state = state_path(site)
    if state.is_file():
        shutil.copy2(state, backup / 'previous-install.json')


def restore_module(saved, module):
    if saved.is_symlink():
        with tempfile.TemporaryDirectory(prefix='.tmc9660-link-', dir=module.parent) as stage:
            link = Path(stage) / module.name
            link.symlink_to(os.readlink(saved))
            link.replace(module)
    elif saved.is_file():
        write_atomic(module, saved.read_bytes())
        module.chmod(stat.S_IMODE(saved.stat().st_mode))
    else:
        module.unlink(missing_ok=True)


def restore(backup, site, module, config):
    if site.exists():
        site.rename(backup / 'mainsail.replaced')
    (backup / 'mainsail').rename(site)
    restore_module(backup / 'tmc9660.py', module)
    old_config = backup / 'printer.cfg'
    if old_config.is_file():
        original = old_config.read_bytes()
        if not config.is_file() or config.read_bytes() != original:
            write_atomic(config, original)
    previous_state = backup / 'previous-install.json'
    if previous_state.is_file():
        write_atomic(state_path(site), previous_state.read_bytes())
    else:
        state_path(site).unlink(missing_ok=True)


def stage_web(archive, destination):
    for member in archive.infolist():
        if not member.filename.startswith('mainsail/') or member.is_dir():
            continue
        relative = PurePosixPath(member.filename[len('mainsail/'):])
        if relative.is_absolute() or '..' in relative.parts or '\\' in member.filename:
            raise InstallError('Invalid path in the Mainsail bundle')
        target = destination.joinpath(*relative.parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        with archive.open(member) as source, target.open('wb') as output:
            shutil.copyfileobj(source, output)
    if not (destination / 'index.html').is_file():
        raise InstallError('The ZIP does not contain a built Mainsail site')


def retain_web_assets(previous, new):
    source_dir = previous / 'assets'
    if not source_dir.is_dir():
        return
    target_dir = new / 'assets'
    target_dir.mkdir(exist_ok=True)
    for source in source_dir.iterdir():
        target = target_dir / source.name
        if source.is_file() and not source.is_symlink() and not target.exists():
            shutil.copy2(source, target)


def install(archive, site, module, config, original, changed):
    previous = install_state(site, module, config)
    module_data = archive.read('tmc9660.py')
    with tempfile.TemporaryDirectory(prefix='.tmc9660-stage-', dir=site.parent) as stage:
        web = Path(stage) / 'mainsail'
        stage_web(archive, web)
        retain_web_assets(site, web)
        if (site / 'config.json').is_file():
            shutil.copy2(site / 'config.json', web / 'config.json')
        if config.read_bytes() != original:
            raise InstallError('printer.cfg changed during setup. Run the installer again.')

        backup = Path(tempfile.mkdtemp(prefix='tmc9660-backup-', dir=site.parent))
        snapshot_files(backup, site, module, original)
        (backup / 'printer.cfg.installed').write_bytes(changed)
        sections = driver_sections(changed) - driver_sections(original)
        if previous:
            sections.update(previous['sections'])
        state = {
            'baseline': previous['baseline'] if previous else str(backup),
            'module': str(module),
            'config': str(config),
            'sections': sorted(sections),
        }
        print('Backup folder: %s' % backup, flush=True)
        site.rename(backup / 'mainsail')
        try:
            web.rename(site)
            write_atomic(module, module_data)
            if changed != original:
                write_atomic(config, changed)
            write_atomic(state_path(site), json.dumps(state, indent=2).encode())
        except BaseException:
            restore(backup, site, module, config)
            raise
    return backup


def uninstall(site, module, config, backup_dir=None):
    state = install_state(site, module, config)
    if not state and backup_dir is None:
        return None
    backup = backup_dir.expanduser().resolve() if backup_dir is not None else Path(state['baseline'])
    if not (backup / 'mainsail/index.html').is_file():
        raise InstallError('Mainsail backup is missing from %s.' % backup)
    current = config.read_bytes()
    saved_config = backup / 'printer.cfg'
    original = saved_config.read_bytes() if saved_config.is_file() else current
    saved_module = backup / 'tmc9660.py'
    had_module = saved_module.is_file() or saved_module.is_symlink()
    sections = set(state['sections']) if state else set()
    if not had_module or not state:
        sections.update(driver_sections(current) - driver_sections(original))
    sections.difference_update(driver_sections(original))
    installed = backup / 'printer.cfg.installed'
    if installed.is_file() and current == installed.read_bytes():
        changed = original
    else:
        changed = remove_driver_sections(current, sections)
    if not had_module and any(is_driver_section(name) for name in klipper_sections(config, data=changed)):
        raise InstallError('A TMC9660 section remains in the Klipper configuration. '
                           'Disable that section in its config file, then rerun uninstall.')

    with tempfile.TemporaryDirectory(prefix='.tmc9660-restore-', dir=site.parent) as stage:
        web = Path(stage) / 'mainsail'
        shutil.copytree(backup / 'mainsail', web, symlinks=True)
        if config.read_bytes() != current:
            raise InstallError('printer.cfg changed during uninstall. Run the command again.')
        recovery = Path(tempfile.mkdtemp(prefix='tmc9660-uninstall-', dir=site.parent))
        snapshot_files(recovery, site, module, current)
        site.rename(recovery / 'mainsail')
        try:
            web.rename(site)
            restore_module(saved_module, module)
            if changed != current:
                write_atomic(config, changed)
            state_path(site).unlink(missing_ok=True)
        except BaseException:
            restore(recovery, site, module, config)
            raise
    return recovery


def idle_status(status):
    state = status.get('print_stats', {}).get('state', '').lower()
    motion = status.get('idle_timeout', {}).get('state', '').lower()
    virtual_sd = status.get('virtual_sdcard', {}).get('is_active', False)
    if state in ('printing', 'paused') or motion == 'printing' or virtual_sd:
        return False
    if state in ('standby', 'complete', 'cancelled', 'error') or motion in ('ready', 'idle'):
        return True
    return None


class Moonraker:
    def __init__(self, port):
        self.url = 'http://127.0.0.1:%d' % port
        self.opener = build_opener(ProxyHandler({}))

    def request(self, path, payload=None):
        data = json.dumps(payload).encode() if payload is not None else None
        request = Request(self.url + path, data=data, headers={'Content-Type': 'application/json'})
        try:
            with self.opener.open(request, timeout=2) as response:
                return json.load(response).get('result')
        except (URLError, OSError, ValueError):
            return None

    def is_idle(self):
        response = self.request(
            '/printer/objects/query?print_stats=state&virtual_sdcard=is_active&idle_timeout=state'
        ) or {}
        return idle_status(response.get('status', {}))

    def restart_klipper(self):
        system = self.request('/machine/system_info') or {}
        instance_ids = system.get('system_info', {}).get('instance_ids', {})
        service = instance_ids.get('klipper') or 'klipper'
        if service.endswith('.service'):
            service = service[:-len('.service')]
        return self.request('/machine/services/restart', {'service': service}) == 'ok'


def adapter_paths(sections):
    reserved = set()
    for body in sections.values():
        for match in SERIAL_SETTING.finditer(body):
            value = match.group(1).strip()
            if value.startswith('/dev/'):
                reserved.add(Path(value).resolve())
    ports = []
    for folder in (Path('/dev/serial/by-id'), Path('/dev/serial/by-path')):
        for port in sorted(folder.glob('*')):
            if port.exists() and port.resolve() not in reserved:
                reserved.add(port.resolve())
                ports.append(port)
    return ports


def choose_ports(sections, klipper_python, archive):
    axes = [axis for axis in STEPPERS if axis in sections and 'tmc9660 ' + axis not in sections]
    if not axes:
        return {}
    ports = adapter_paths(sections)
    if not ports:
        print('Connect your USB-to-UART adapters and rerun setup to configure the drive sections.')
        return {}
    if not klipper_python.is_file():
        print('Set up the drive sections after identifying the Klipper Python environment.')
        return {}
    print('Select the adapter wired to each commissioned drive. Press Enter to configure a drive later.')
    selected = {}
    with tempfile.TemporaryDirectory(prefix='tmc9660-probe-') as stage:
        (Path(stage) / 'tmc9660.py').write_bytes(archive.read('tmc9660.py'))
        for axis in axes:
            while ports:
                for index, port in enumerate(ports, start=1):
                    print('%d. %s' % (index, port))
                choice = input('Adapter for %s: ' % axis).strip()
                if not choice:
                    break
                if not choice.isascii() or not choice.isdigit() or not 1 <= int(choice) <= len(ports):
                    print('Enter a number from the adapter list or press Enter.')
                    continue
                index = int(choice) - 1
                try:
                    result = subprocess.run(
                        [str(klipper_python), '-B', '-c', PROBE, str(ports[index])],
                        cwd=stage, timeout=6, capture_output=True, text=True,
                    )
                except (OSError, subprocess.TimeoutExpired) as exc:
                    print('Adapter check failed: %s' % exc)
                    continue
                if result.returncode:
                    print('Adapter check failed: %s' % result.stderr.strip().split('\n')[-1])
                    continue
                selected[axis] = str(ports.pop(index))
                break
    return selected


def choose_path(label, default, marker=None):
    path = Path(default).expanduser().resolve()
    while not ((path / marker) if marker else path).is_file():
        value = input('%s path [%s]: ' % (label, path)).strip()
        if not value:
            raise InstallError('Set the correct %s path and rerun setup.' % label)
        path = Path(value).expanduser().resolve()
    return path


def check_restart(moonraker, info, backup, site, module, config):
    if info.get('state') != 'ready' or moonraker.is_idle() is not True:
        print('Restart Klipper in Mainsail when the printer is idle.')
        return
    if not moonraker.restart_klipper():
        print('Restart the Klipper service when the printer is idle.')
        return
    old_pid = info.get('process_id')
    deadline = time.monotonic() + 18
    while time.monotonic() < deadline:
        time.sleep(.5)
        current = moonraker.request('/printer/info') or {}
        if not current or (old_pid is not None and current.get('process_id') == old_pid):
            continue
        state = current.get('state')
        if state == 'ready':
            print('Klipper restarted and is ready.')
            return
        if state in ('error', 'shutdown'):
            restore(backup, site, module, config)
            moonraker.restart_klipper()
            raise InstallError('Klipper startup failed. The backup was restored. %s'
                               % current.get('state_message', ''))
    print('Klipper is still starting. Check its status in Mainsail.')


def main(archive_path, args):
    import fcntl

    home = Path.home()
    moonraker = Moonraker(args.moonraker_port)
    with (home / '.tmc9660-install.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise InstallError('A TMC9660 install or uninstall is already running.') from exc
        if moonraker.is_idle() is False:
            raise InstallError('Finish the active print, then run the installer again.')
        info = moonraker.request('/printer/info') or {}
        klipper = choose_path('Klipper directory', args.klipper_dir or info.get('klipper_path')
                              or home / 'klipper', 'klippy/extras/__init__.py')
        module = klipper / 'klippy/extras/tmc9660.py'
        config = choose_path('printer.cfg', args.printer_config or info.get('config_file')
                             or home / 'printer_data/config/printer.cfg')
        site = choose_path('Mainsail web directory', args.mainsail_dir or home / 'mainsail', 'index.html')
        if args.uninstall:
            if moonraker.is_idle() is False:
                raise InstallError('Finish the active print, then run uninstall again.')
            recovery = uninstall(site, module, config, args.backup_dir)
            if recovery is None:
                print('No tracked TMC9660 installation at %s.' % site)
                return
            print('Restored the previous Mainsail and Klipper files.')
            print('Files from before uninstall: %s' % recovery)
            if not args.no_restart:
                check_restart(moonraker, info, recovery, site, module, config)
            print('Refresh Mainsail to load the restored web interface.')
            return
        version = site / '.version'
        if version.is_file():
            installed_version = version.read_text().strip()
            if installed_version != 'v2.19.0':
                reply = input('Mainsail is %s. Install the custom v2.19.0 build with a backup? [y/N] '
                              % installed_version)
                if reply.strip().lower() not in ('y', 'yes'):
                    print('Kept the current Mainsail installation.')
                    return
        original = config.read_bytes()
        with ZipFile(archive_path) as archive:
            ports = {}
            if not args.skip_ports:
                python = Path(info.get('python_path') or home / 'klippy-env/bin/python')
                ports = choose_ports(klipper_sections(config), python, archive)
            changed = add_driver_sections(original, ports)
            if moonraker.is_idle() is False:
                raise InstallError('A print started during setup. Finish it and run the installer again.')
            backup = install(archive, site, module, config, original, changed)
            if ports:
                print('Configured motors: ' + ', '.join(ports))
            print('Installed the TMC9660 module and Mainsail tab.')
            if not args.no_restart:
                check_restart(moonraker, info, backup, site, module, config)
            print('Refresh Mainsail and open TMC9660 in the sidebar.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--klipper-dir', type=Path)
    parser.add_argument('--printer-config', type=Path)
    parser.add_argument('--mainsail-dir', type=Path)
    parser.add_argument('--moonraker-port', type=int, default=7125)
    parser.add_argument('--skip-ports', action='store_true', help='Install the files and configure the motors later')
    parser.add_argument('--no-restart', action='store_true', help='Restart Klipper later')
    parser.add_argument('--uninstall', action='store_true', help='Restore the files from before installation')
    parser.add_argument('--backup-dir', type=Path, help='Use a specific backup folder during uninstall')
    parser.add_argument('--cleanup-upload', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.backup_dir is not None and not args.uninstall:
        parser.error('--backup-dir requires --uninstall')
    payload = Path(sys.argv[0]).resolve()
    try:
        main(payload, args)
    except (InstallError, OSError, BadZipFile, KeyError, ValueError, EOFError) as exc:
        print('TMC9660 setup stopped: %s' % exc, file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print('TMC9660 setup interrupted.', file=sys.stderr)
        sys.exit(130)
    finally:
        if args.cleanup_upload and payload.parent == Path.home().resolve() and UPLOAD_NAME.fullmatch(payload.name):
            payload.unlink(missing_ok=True)
