import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ripfin_spi


class RipfinSpiTest(unittest.TestCase):
    def test_auto_port_selects_only_the_ripfin_spi_bridge(self):
        ports = [
            SimpleNamespace(device="/dev/ttyACM0", vid=0x2e8a, pid=0x000a, product="Klipper"),
            SimpleNamespace(device="/dev/ttyACM1", vid=0x2e8a, pid=0x0009, product="Ripfin One SPI"),
            SimpleNamespace(device="/dev/ttyUSB0", vid=0x1a86, pid=0x7523, product="Ripfin One SPI"),
        ]
        with patch("serial.tools.list_ports.comports", return_value=ports):
            self.assertEqual(ripfin_spi.find_bridge_port(), "/dev/ttyACM1")

    def test_auto_port_requires_a_choice_if_two_bridges_are_attached(self):
        ports = [
            SimpleNamespace(device=device, vid=0x2e8a, pid=pid, product="Ripfin One SPI")
            for device, pid in [("/dev/ttyACM1", 0x0009), ("/dev/ttyACM2", 0x000a)]
        ]
        with patch("serial.tools.list_ports.comports", return_value=ports):
            with self.assertRaisesRegex(ripfin_spi.SpiError, "--port"):
                ripfin_spi.find_bridge_port()

    def test_auto_port_reports_missing_bridge(self):
        with patch("serial.tools.list_ports.comports", return_value=[]):
            with self.assertRaisesRegex(ripfin_spi.SpiError, "No RipFin One SPI USB bridge"):
                ripfin_spi.find_bridge_port()

    def test_bridge_identity_and_binary_transfer(self):
        with patch("serial.Serial") as serial:
            port = serial.return_value
            port.write.side_effect = len
            port.read_until.side_effect = [b"OK RIPFIN_ONE_SPI/1 rp2350\n", b"OK ad0000ffff\n"]
            bridge = ripfin_spi.Bridge(port)
            self.assertEqual(bridge.info(), "rp2350")
            self.assertEqual(bridge.transfer(bytes.fromhex("1d00000000")), bytes.fromhex("ad0000ffff"))
            self.assertEqual([args[0] for args, _ in port.write.call_args_list],
                             [b"INFO\n", b"XFER 1d00000000\n"])

    def test_bridge_rejects_truncated_or_invalid_response(self):
        with patch("serial.Serial") as serial:
            port = serial.return_value
            port.write.side_effect = len
            port.read_until.side_effect = [b"OK 0000", b"OK 00\n", b"OK 00 00\n"]
            bridge = ripfin_spi.Bridge(port)
            for _ in range(3):
                with self.assertRaises(ripfin_spi.SpiError):
                    bridge.transfer(bytes(2))

    def test_bootloader_chip_and_version_use_separate_cs_frames(self):
        with patch.object(ripfin_spi.Bridge, "transfer", autospec=True) as transfer:
            bridge = ripfin_spi.Bridge(None)
            transfer.side_effect = [
                bytes.fromhex("1300010000"), bytes.fromhex("00544d0001"),
                bytes(5), bytes.fromhex("0000010002"),
            ]
            self.assertEqual(ripfin_spi.boot_info(bridge), (0x544D0001, 0x00010002))
            self.assertEqual([args[1].hex() for args, _ in transfer.call_args_list],
                             ["0000000000", "1d00000000", "0000000001", "1d00000000"])

    def test_bootloader_without_target_fails_identity(self):
        with patch.object(ripfin_spi.Bridge, "transfer", return_value=bytes(5)):
            with self.assertRaisesRegex(ripfin_spi.SpiError, "chip ID"):
                ripfin_spi.boot_info(ripfin_spi.Bridge(None))

    def test_axis_read_polls_and_consumes_reply_with_nop(self):
        with patch.object(ripfin_spi.Bridge, "transfer", autospec=True) as transfer:
            bridge = ripfin_spi.Bridge(None)
            transfer.side_effect = [
                bytes(8), b"\x00", b"\xad", bytes.fromhex("ad6406fffffffb0f"),
            ]
            self.assertEqual(ripfin_spi.read_parameter(bridge, 6, 0xABC), -5)
            self.assertEqual([args[1].hex() for args, _ in transfer.call_args_list],
                             ["06bca00000000062", "ff", "ff", "ff000000000000ff"])

    def test_parameter_bad_checksum_or_wrong_command_is_rejected(self):
        for reply in ("ad6406fffffffb0e", "ad6405fffffffb0e", "ad010600000000b4"):
            with self.subTest(reply=reply):
                with patch.object(ripfin_spi.Bridge, "transfer",
                                  side_effect=[bytes(8), b"\xad", bytes.fromhex(reply)]):
                    with self.assertRaises(ripfin_spi.SpiError):
                        ripfin_spi.read_parameter(ripfin_spi.Bridge(None), 6, 0)

    def test_parameter_timeout_sends_no_second_full_command(self):
        with patch.object(ripfin_spi.Bridge, "transfer",
                          side_effect=[bytes(8), b"\x00"]) as transfer:
            with patch.object(ripfin_spi.time, "monotonic", side_effect=[0, 0.01, 0.2]):
                with self.assertRaisesRegex(ripfin_spi.SpiError, "Timed out"):
                    ripfin_spi.read_parameter(ripfin_spi.Bridge(None), 6, 0)
        self.assertEqual(transfer.call_count, 2)

    def test_start_parameter_mode_uses_volatile_boot_configuration(self):
        with patch.object(ripfin_spi.Bridge, "transfer", autospec=True) as transfer, \
                patch.object(ripfin_spi.Bridge, "load_addon", autospec=True) as load, \
                patch.object(ripfin_spi, "param_info", return_value="Addon 9660 v1.0.0"):
            bridge = ripfin_spi.Bridge(None)
            transfer.side_effect = [
                bytes(5), bytes(5),
                bytes(5), bytes(5),
                bytes(5), bytes.fromhex("0000000780"),
                bytes(5), bytes(5),
                bytes(5), bytes.fromhex("0000006208"),
                bytes(5),
            ]
            self.assertEqual(ripfin_spi.start_parameter_mode(bridge), "Addon 9660 v1.0.0")
            load.assert_called_once_with(bridge)
            self.assertEqual([args[1].hex() for args, _ in transfer.call_args_list], [
                "0900000005", "1d00000000",
                "0b00020006", "1d00000000",
                "0e00000000", "1d00000000",
                "0b00020008", "1d00000000",
                "0e00000000", "1d00000000",
                "140000120a",
            ])

    def test_start_parameter_mode_rejects_wrong_bootstrap_spi_pins(self):
        with patch.object(ripfin_spi.Bridge, "transfer",
                          side_effect=[bytes(5)] * 6) as transfer, \
                patch.object(ripfin_spi.Bridge, "load_addon"):
            with self.assertRaisesRegex(ripfin_spi.SpiError, "GPIO11"):
                ripfin_spi.start_parameter_mode(ripfin_spi.Bridge(None))
        self.assertEqual(transfer.call_count, 6)
