from io import BytesIO
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

import install_pi as installer


class InstallerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.site = self.root / 'mainsail'
        self.site.mkdir()
        (self.site / 'index.html').write_text('stock', encoding='utf-8')
        (self.site / 'config.json').write_text('{"hostname":"printer"}', encoding='utf-8')
        self.module = self.root / 'tmc9660.py'
        self.module.write_text('previous module', encoding='utf-8')
        self.config = self.root / 'printer.cfg'
        self.original = b'[stepper_x]\nstep_pin: PA1\n\n[include motors.cfg]\n'
        self.config.write_bytes(self.original)
        (self.root / 'motors.cfg').write_text(
            '[stepper_y]\nstep_pin: PA2\n[tmc9660 stepper_y]\nuart_port: /dev/ttyUSB2\n',
            encoding='utf-8',
        )
        self.changed = self.original + b'\n[tmc9660 stepper_x]\nuart_port: /dev/ttyUSB1\n'

    def archive(self, member=None):
        data = BytesIO()
        with ZipFile(data, 'w') as archive:
            archive.writestr('mainsail/index.html', 'TMC9660 sidebar page')
            archive.writestr('mainsail/config.json', '{}')
            archive.writestr('tmc9660.py', 'new module')
            if member:
                archive.writestr(member, 'outside the web staging directory')
        return ZipFile(data)

    def test_discovers_existing_driver_inside_an_include(self):
        sections = installer.klipper_sections(self.config)
        self.assertIn('stepper_x', sections)
        self.assertIn('stepper_y', sections)
        self.assertIn('tmc9660 stepper_y', sections)
        self.assertNotIn('tmc9660 stepper_x', sections)

    def test_inserts_new_section_before_autosave_and_preserves_its_bytes(self):
        suffix = b'#*# <---------------------- SAVE_CONFIG ---------------------->\r\n#*# [probe]\r\n'
        original = b'[stepper_x]\r\nstep_pin: PA1\r\n\r\n' + suffix
        result = installer.add_driver_sections(original, {'stepper_x': '/dev/serial/by-id/axis-a'})
        self.assertTrue(result.endswith(suffix))
        self.assertIn(b'[tmc9660 stepper_x]\r\nuart_port: /dev/serial/by-id/axis-a\r\n', result)
        self.assertLess(result.index(b'[tmc9660'), result.index(b'SAVE_CONFIG'))

    def test_blocks_config_line_breaks_in_adapter_path(self):
        with self.assertRaises(installer.InstallError):
            installer.add_driver_sections(self.original, {'stepper_x': '/dev/ttyUSB1\n[include other.cfg]'})

    def test_installs_site_module_and_config_with_a_backup(self):
        with self.archive() as archive:
            backup = installer.install(archive, self.site, self.module, self.config, self.original, self.changed)
        self.assertEqual((self.site / 'index.html').read_text(), 'TMC9660 sidebar page')
        self.assertEqual((self.site / 'config.json').read_text(), '{"hostname":"printer"}')
        self.assertEqual(self.module.read_text(), 'new module')
        self.assertEqual(self.config.read_bytes(), self.changed)
        self.assertEqual((backup / 'mainsail/index.html').read_text(), 'stock')
        self.assertEqual((backup / 'printer.cfg').read_bytes(), self.original)

        installer.restore(backup, self.site, self.module, self.config)
        self.assertEqual((self.site / 'index.html').read_text(), 'stock')
        self.assertEqual(self.module.read_text(), 'previous module')
        self.assertEqual(self.config.read_bytes(), self.original)

    def test_keeps_assets_needed_by_an_open_previous_mainsail_tab(self):
        assets = self.site / 'assets'
        assets.mkdir()
        old_heightmap = assets / 'Heightmap-previous.js'
        old_heightmap.write_text('previous Heightmap chunk', encoding='utf-8')
        with self.archive() as archive:
            installer.install(archive, self.site, self.module, self.config, self.original, self.original)
        self.assertEqual(old_heightmap.read_text(), 'previous Heightmap chunk')
        self.assertEqual((self.site / 'index.html').read_text(), 'TMC9660 sidebar page')

    def test_files_only_install_still_backs_up_printer_config(self):
        with self.archive() as archive:
            backup = installer.install(archive, self.site, self.module, self.config, self.original, self.original)
        self.assertTrue((backup / 'printer.cfg').is_file(), 'Expected a backup with --skip-ports')
        self.assertEqual((backup / 'printer.cfg').read_bytes(), self.original)

    def test_uninstall_restores_the_first_installation_and_keeps_backups(self):
        uninstall = getattr(installer, 'uninstall', None)
        self.assertTrue(callable(uninstall), 'Expected an uninstaller')
        with self.archive() as archive:
            first = installer.install(archive, self.site, self.module, self.config, self.original, self.changed)
            installer.install(archive, self.site, self.module, self.config, self.changed, self.changed)
        recovery = uninstall(self.site, self.module, self.config)
        self.assertEqual((self.site / 'index.html').read_text(), 'stock')
        self.assertEqual(self.module.read_text(), 'previous module')
        self.assertEqual(self.config.read_bytes(), self.original)
        self.assertTrue((first / 'mainsail/index.html').is_file())
        self.assertEqual((recovery / 'printer.cfg').read_bytes(), self.changed)
        self.assertIsNone(uninstall(self.site, self.module, self.config))

    def test_uninstall_preserves_later_klipper_edits_and_removes_owned_tuning(self):
        uninstall = getattr(installer, 'uninstall', None)
        self.assertTrue(callable(uninstall), 'Expected an uninstaller')
        with self.archive() as archive:
            installer.install(archive, self.site, self.module, self.config, self.original, self.changed)
        edited = self.changed.replace(b'step_pin: PA1', b'step_pin: PA3') + (
            b'\n[probe]\npin: PB1\n\n' + installer.SAVE_HEADER +
            b'\n#*# [probe]\n#*# z_offset = 2.2\n#*# [tmc9660 stepper_x]\n#*# torque_p = 100\n'
        )
        self.config.write_bytes(edited)
        recovery = uninstall(self.site, self.module, self.config)
        result = self.config.read_bytes()
        self.assertIn(b'step_pin: PA3', result)
        self.assertIn(b'#*# z_offset = 2.2', result)
        self.assertNotIn(b'[tmc9660 stepper_x]', result)
        self.assertEqual((recovery / 'printer.cfg').read_bytes(), edited)
        self.assertIn('tmc9660 stepper_y', installer.klipper_sections(self.config))

    def test_uninstall_removes_module_and_later_driver_section_on_a_fresh_install(self):
        self.module.unlink()
        original = b'[stepper_x]\nstep_pin: PA1\n'
        self.config.write_bytes(original)
        with self.archive() as archive:
            installer.install(archive, self.site, self.module, self.config, original, original)
        edited = original + b'[tmc9660 stepper_x]\nuart_port: /dev/ttyUSB1\n'
        self.config.write_bytes(edited)

        recovery = installer.uninstall(self.site, self.module, self.config)

        self.assertFalse(self.module.exists())
        self.assertEqual(self.config.read_bytes(), original)
        self.assertEqual((recovery / 'printer.cfg').read_bytes(), edited)

    def test_uninstall_can_restore_an_explicit_legacy_backup(self):
        legacy = self.root / 'tmc9660-backup-legacy'
        (legacy / 'mainsail').mkdir(parents=True)
        (legacy / 'mainsail/index.html').write_text('original web', encoding='utf-8')
        (legacy / 'tmc9660.py').write_text('original module', encoding='utf-8')
        (legacy / 'printer.cfg').write_bytes(self.original)
        self.config.write_bytes(self.changed)

        recovery = installer.uninstall(self.site, self.module, self.config, legacy)

        self.assertEqual((self.site / 'index.html').read_text(), 'original web')
        self.assertEqual(self.module.read_text(), 'original module')
        self.assertEqual(self.config.read_bytes().split(), self.original.split())
        self.assertTrue((legacy / 'mainsail/index.html').is_file())
        self.assertEqual((recovery / 'printer.cfg').read_bytes(), self.changed)

    def test_failed_uninstall_leaves_the_installed_files_available(self):
        uninstall = getattr(installer, 'uninstall', None)
        self.assertTrue(callable(uninstall), 'Expected an uninstaller')
        with self.archive() as archive:
            installer.install(archive, self.site, self.module, self.config, self.original, self.changed)
        write_atomic = installer.write_atomic

        def fail_config(path, data):
            if path == self.config and data == self.original:
                raise OSError('simulated disk error')
            write_atomic(path, data)

        with patch.object(installer, 'write_atomic', fail_config), self.assertRaisesRegex(OSError, 'disk error'):
            uninstall(self.site, self.module, self.config)
        self.assertEqual((self.site / 'index.html').read_text(), 'TMC9660 sidebar page')
        self.assertEqual(self.module.read_text(), 'new module')
        self.assertEqual(self.config.read_bytes(), self.changed)
        self.assertIsNotNone(uninstall(self.site, self.module, self.config))

    def test_rejects_out_of_tree_bundle_member_before_moving_site(self):
        with self.archive('mainsail/../escape.txt') as archive:
            with self.assertRaises(installer.InstallError):
                installer.install(archive, self.site, self.module, self.config, self.original, self.changed)
        self.assertEqual((self.site / 'index.html').read_text(), 'stock')
        self.assertFalse((self.root / 'escape.txt').exists())

    def test_rolls_back_if_config_write_fails_after_module_install(self):
        original_write = installer.write_atomic

        def fail_config(path, data):
            if path == self.config and data == self.changed:
                raise OSError('simulated disk error')
            original_write(path, data)

        with self.archive() as archive, patch.object(installer, 'write_atomic', fail_config):
            with self.assertRaisesRegex(OSError, 'simulated disk error'):
                installer.install(archive, self.site, self.module, self.config, self.original, self.changed)
        self.assertEqual((self.site / 'index.html').read_text(), 'stock')
        self.assertEqual(self.module.read_text(), 'previous module')
        self.assertEqual(self.config.read_bytes(), self.original)

    def test_does_not_overwrite_config_changed_during_setup(self):
        updated = self.original + b'\n# edited while installing\n'
        self.config.write_bytes(updated)
        with self.archive() as archive, self.assertRaises(installer.InstallError):
            installer.install(archive, self.site, self.module, self.config, self.original, self.changed)
        self.assertEqual(self.config.read_bytes(), updated)
        self.assertEqual((self.site / 'index.html').read_text(), 'stock')

    def test_restart_preflight_blocks_an_active_or_paused_print(self):
        self.assertIs(installer.idle_status({'print_stats': {'state': 'paused'}}), False)
        self.assertIs(installer.idle_status({'virtual_sdcard': {'is_active': True}}), False)
        self.assertIs(installer.idle_status({'print_stats': {'state': 'standby'}}), True)
        self.assertIsNone(installer.idle_status({}))

    def test_zipapp_flow_installs_and_restarts_an_idle_printer(self):
        extra = self.root / 'klippy/extras'
        extra.mkdir(parents=True)
        (extra / '__init__.py').touch()
        payload = self.root / 'tmc9660-mainsail-install.zip'
        with self.archive() as archive, ZipFile(payload, 'w') as bundle:
            for member in archive.infolist():
                bundle.writestr(member, archive.read(member))
        moonraker = Mock()
        moonraker.is_idle.return_value = True
        moonraker.request.side_effect = [
            {'state': 'ready', 'process_id': 100, 'klipper_path': str(self.root),
             'config_file': str(self.config)},
            {'state': 'ready', 'process_id': 101},
        ]
        moonraker.restart_klipper.return_value = True
        args = SimpleNamespace(klipper_dir=None, printer_config=None, mainsail_dir=None,
                               moonraker_port=7125, skip_ports=False, no_restart=False,
                               uninstall=False, backup_dir=None)
        fcntl = SimpleNamespace(flock=lambda *_: None, LOCK_EX=1, LOCK_NB=2)
        with patch.dict(sys.modules, {'fcntl': fcntl}), \
                patch.object(Path, 'home', return_value=self.root), \
                patch.object(installer, 'Moonraker', return_value=moonraker), \
                patch.object(installer, 'choose_ports', return_value={'stepper_x': '/dev/ttyUSB1'}), \
                patch.object(installer.time, 'sleep'):
            installer.main(payload, args)
        self.assertEqual((extra / 'tmc9660.py').read_text(), 'new module')
        self.assertIn(b'[tmc9660 stepper_x]\nuart_port: /dev/ttyUSB1', self.config.read_bytes())
        self.assertEqual((self.site / 'index.html').read_text(), 'TMC9660 sidebar page')
        moonraker.restart_klipper.assert_called_once()

    def test_restart_that_exits_with_config_error_restores_backup(self):
        with self.archive() as archive:
            backup = installer.install(archive, self.site, self.module, self.config, self.original, self.changed)
        moonraker = Mock()
        moonraker.is_idle.return_value = True
        moonraker.restart_klipper.return_value = True
        moonraker.request.return_value = {
            'state': 'error', 'process_id': 101, 'state_message': 'driver did not initialize',
        }
        with patch.object(installer.time, 'sleep'), self.assertRaisesRegex(installer.InstallError, 'backup was restored'):
            installer.check_restart(moonraker, {'state': 'ready', 'process_id': 100},
                                    backup, self.site, self.module, self.config)
        self.assertEqual((self.site / 'index.html').read_text(), 'stock')
        self.assertEqual(self.module.read_text(), 'previous module')
        self.assertEqual(self.config.read_bytes(), self.original)
        self.assertEqual(moonraker.restart_klipper.call_count, 2)


if __name__ == '__main__':
    unittest.main()
