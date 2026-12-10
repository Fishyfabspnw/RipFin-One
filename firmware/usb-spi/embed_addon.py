"""Convert Analog Devices' TMC9660 addon v1.0.0 to an embedded image."""

import hashlib
import sys
import zlib
from pathlib import Path


START = 0x2B3C0
LENGTH = 3072
IMAGE_SHA256 = "2bf6dc12aeb5f12af5e8befb28019a5e8bd41761ebd3f862b645dc4a55707beb"


def decode_hex(text):
    base = 0
    data = {}
    eof = False
    for line in text.splitlines():
        if not line.strip():
            continue
        if eof or not line.startswith(":"):
            raise ValueError("Invalid Intel HEX record")
        record = bytes.fromhex(line[1:])
        if len(record) < 5 or len(record) != record[0] + 5 or sum(record) & 255:
            raise ValueError("Invalid Intel HEX length or checksum")
        offset = int.from_bytes(record[1:3], "big")
        kind = record[3]
        payload = record[4:-1]
        if kind == 0:
            address = base + offset
            if address < START or address + len(payload) > START + LENGTH:
                raise ValueError("Unexpected addon SRAM range")
            for index, byte in enumerate(payload, address):
                if index in data:
                    raise ValueError("Overlapping Intel HEX data")
                data[index] = byte
        elif kind == 1 and offset == 0 and not payload:
            eof = True
        elif kind in (2, 4) and offset == 0 and len(payload) == 2:
            base = int.from_bytes(payload, "big") << (4 if kind == 2 else 16)
        elif kind not in (3, 5) or offset != 0 or len(payload) != 4:
            raise ValueError("Unsupported Intel HEX record")
    image = bytes(data.get(i, 0) for i in range(START, START + LENGTH))
    if not eof or hashlib.sha256(image).hexdigest() != IMAGE_SHA256:
        raise ValueError("Expected the official ADI TMC9660 addon v1.0.0")
    return image


def embed(source, output):
    image = decode_hex(source.read_text(encoding="ascii"))
    rows = ("    " + ", ".join(f"0x{b:02x}" for b in image[i:i + 16]) + ","
            for i in range(0, len(image), 16))
    declarations = [
        '#include "tmc9660_addon.h"',
        "",
        "static const uint8_t image[] = {",
        *rows,
        "};",
        "",
        "const tmc9660_addon_t ripfin_addon = {",
        "    .data = image,",
        "    .length = sizeof(image),",
        f"    .address = 0x{START:08x},",
        f"    .crc = 0x{zlib.crc32(image[8:]):08x},",
        "};",
        "",
    ]
    output.write_text("\n".join(declarations), encoding="ascii")


if __name__ == "__main__":
    try:
        embed(Path(sys.argv[1]), Path(sys.argv[2]))
    except (OSError, ValueError) as error:
        sys.exit(str(error))
