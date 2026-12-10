"""Command-line client for the RipFin One USB-to-SPI bridge."""

import argparse
import re
import sys
import time

import serial
from serial.tools import list_ports


CONFIG_BANK = 5
BOOT_INTERFACE = 0x00020006
BOOTSTRAP = 0x00020008
SPI0_GPIO11_MASK = 0x0406
SPI0_GPIO11 = 0x0400
BOOT_MODE_AND_START_MASK = 0x7003
START_PARAMETER_MODE = 0x1002


class SpiError(RuntimeError):
    pass


def find_bridge_port():
    ports = sorted(
        port.device for port in list_ports.comports()
        if port.vid == 0x2e8a and port.pid in (0x0009, 0x000a)
        and (port.product or "").casefold() == "ripfin one spi"
    )
    if not ports:
        raise SpiError("No RipFin One SPI USB bridge found. Connect the flashed module or use --port.")
    if len(ports) > 1:
        raise SpiError(f"Multiple RipFin One SPI bridges found. Choose one with --port ({', '.join(ports)}).")
    return ports[0]


class Bridge:
    def __init__(self, port):
        self.port = port

    def _request(self, command, timeout=None):
        request = command.encode("ascii") + b"\n"
        if self.port.write(request) != len(request):
            raise SpiError("Incomplete USB write")
        normal_timeout = self.port.timeout
        if timeout is not None:
            self.port.timeout = timeout
        try:
            reply = self.port.read_until(b"\n", 80)
        finally:
            if timeout is not None:
                self.port.timeout = normal_timeout
        if not reply.endswith(b"\n"):
            raise SpiError("Timed out waiting for a complete USB reply")
        if reply.startswith(b"ERR "):
            detail = reply[4:-1].decode("ascii", errors="replace")
            raise SpiError(f"RP bridge error ({detail})")
        if not reply.startswith(b"OK "):
            raise SpiError("Unexpected USB reply")
        return reply[3:-1]

    def info(self):
        match = re.fullmatch(rb"RIPFIN_ONE_SPI/1 (rp2350|rp2040)", self._request("INFO"))
        if match is None:
            raise SpiError("Expected RipFin One SPI bridge")
        return match[1].decode("ascii")

    def transfer(self, data):
        if not 1 <= len(data) <= 8:
            raise SpiError("An SPI transaction takes one to eight bytes")
        reply = self._request(f"XFER {data.hex()}")
        if len(reply) != 2 * len(data) or re.fullmatch(rb"[0-9a-fA-F]+", reply) is None:
            raise SpiError("Invalid SPI data in USB reply")
        return bytes.fromhex(reply.decode("ascii"))

    def load_addon(self):
        reply = self._request("LOAD-ADDON", timeout=5)
        if reply != b"ADDON 9660 1.0.0":
            raise SpiError("Unexpected addon identity in USB reply")


def boot_command(bridge, command, value):
    bridge.transfer(bytes((command,)) + value.to_bytes(4, "big"))
    # Replies are returned during the next datagram under a new CS assertion.
    time.sleep(0.0001)
    reply = bridge.transfer(bytes.fromhex("1d00000000"))
    if reply[0] != 0:
        raise SpiError(f"Bootloader command {command} returned status 0x{reply[0]:02x}")
    return int.from_bytes(reply[1:], "big")


def boot_info(bridge):
    chip = boot_command(bridge, 0, 0)
    if chip != 0x544D0001:
        raise SpiError(f"Unexpected chip ID 0x{chip:08x}. Check board power and bootloader mode.")
    return chip, boot_command(bridge, 0, 1)


def read_parameter(bridge, operation, parameter):
    # This helper sends only read operations and a zero-valued payload.
    if operation not in (6, 157) or not 0 <= parameter <= 0xfff:
        raise SpiError("Expected GAP or GET_INFO with a type from 0 to 4095")
    body = bytes((operation, parameter & 255, (parameter >> 8) << 4)) + bytes(4)
    bridge.transfer(body + bytes((sum(body) & 255,)))

    deadline = time.monotonic() + 0.15
    while time.monotonic() < deadline:
        if bridge.transfer(b"\xff") == b"\xad":
            break
    else:
        raise SpiError("Timed out waiting for Parameter mode. Check the SPI addon and bootstrap settings.")

    reply = bridge.transfer(bytes.fromhex("ff000000000000ff"))
    if reply[0] != 0xad or (sum(reply[:-1]) & 255) != reply[-1] or reply[2] != operation:
        raise SpiError("Invalid Parameter-mode reply")
    if reply[1] != 100:
        raise SpiError(f"TMCL status {reply[1]} for type {parameter}")
    return int.from_bytes(reply[3:7], "big", signed=True)


def param_info(bridge):
    addon = read_parameter(bridge, 157, 204)
    if addon != 0x39363630:
        raise SpiError(f"Unexpected Parameter-mode addon ID 0x{addon:08x}")
    version = read_parameter(bridge, 157, 205)
    return f"Addon 9660 v{version >> 16}.{(version >> 8) & 255}.{version & 255}"


def start_parameter_mode(bridge):
    bridge.load_addon()
    boot_command(bridge, 9, CONFIG_BANK)
    boot_command(bridge, 11, BOOT_INTERFACE)
    interface = boot_command(bridge, 14, 0)
    if (interface & SPI0_GPIO11_MASK) != SPI0_GPIO11:
        raise SpiError("The TMC9660 bootstrap must enable SPI0 on GPIO11")

    boot_command(bridge, 11, BOOTSTRAP)
    bootstrap = boot_command(bridge, 14, 0)
    bootstrap = (bootstrap & ~BOOT_MODE_AND_START_MASK) | START_PARAMETER_MODE
    # WRITE_16 changes the protocol on success, so verify using a Parameter-mode read.
    bridge.transfer(bytes((20,)) + bootstrap.to_bytes(4, "big"))
    time.sleep(0.025)
    return param_info(bridge)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", help="USB serial port. With a single Ripfin SPI bridge it is auto-detected.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("info", help="identify the RP bridge over USB")
    commands.add_parser("boot-info", help="read the TMC9660 chip ID and bootloader version")
    commands.add_parser("load-addon", help="install and verify the bundled ADI addon in TMC9660 RAM")
    commands.add_parser("start-params", help="load the addon and start the TMC9660 Parameter-mode application")
    commands.add_parser("param-info", help="read the live SPI addon ID and version in Parameter mode")
    commands.add_parser("get", help="read a signed TMCL axis parameter").add_argument("parameter", type=int)
    commands.add_parser("xfer", help="perform one raw SPI transaction").add_argument("hex_bytes")
    args = parser.parse_args()

    try:
        device = args.port or find_bridge_port()
        with serial.Serial(device, 115200, timeout=0.25, write_timeout=0.25, exclusive=True) as port:
            port.reset_input_buffer()
            bridge = Bridge(port)
            chip = bridge.info()
            if args.command == "info":
                print(f"RipFin One SPI bridge, {chip.upper()} on {device}")
            elif args.command == "boot-info":
                chip_id, version = boot_info(bridge)
                print(f"TMC9660 0x{chip_id:08X}, bootloader {version >> 16}.{version & 65535}")
            elif args.command == "load-addon":
                bridge.load_addon()
                print("ADI addon 9660 v1.0.0 verified in TMC9660 RAM")
            elif args.command == "start-params":
                print(start_parameter_mode(bridge))
            elif args.command == "param-info":
                print(param_info(bridge))
            elif args.command == "get":
                print(read_parameter(bridge, 6, args.parameter))
            else:
                print(bridge.transfer(bytes.fromhex(args.hex_bytes)).hex(" "))
    except (OSError, SpiError, ValueError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
