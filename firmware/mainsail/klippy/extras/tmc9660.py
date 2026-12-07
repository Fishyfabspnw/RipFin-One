# TMC9660 tuning and commissioning over UART.
# SPDX-License-Identifier: GPL-3.0-only
from dataclasses import dataclass
import logging
import math
from statistics import median
from uuid import uuid4
from zlib import crc32

import serial


MOTOR_TYPE = 0
MAX_TORQUE = 6
MAX_FLUX = 7
OUTPUT_VOLTAGE_LIMIT = 5
FIELD_WEAKENING_GAIN = 308
FIELD_WEAKENING_THRESHOLD = 310
STEPPER_VOLTAGE_MAX = 16383
STEP_DIVIDER = 205
STEP_ENABLE = 206
GENERAL_STATUS = 289
STEP_DIR_AVAILABLE = 0x00800000
CURRENT_SCALE = math.sqrt(2.) * 1000.
BAUD_RATES = {str(rate): rate for rate in (19200, 38400, 57600, 115200)}

# ADI Parameter Mode Reference Manual, torque/flux, velocity and position APs.
GAINS = {
    "separate_torque_flux": (113, 0, 1),
    "torque_p": (109, 0, 32767),
    "torque_i": (110, 0, 32767),
    "flux_p": (111, 0, 32767),
    "flux_i": (112, 0, 32767),
    "velocity_p": (127, 0, 32767),
    "velocity_i": (128, 0, 32767),
    "velocity_norm_p": (129, 0, 3),
    "velocity_norm_i": (130, 0, 3),
    "position_p": (146, 0, 32767),
    "position_i": (147, 0, 32767),
    "position_norm_p": (148, 0, 3),
    "position_norm_i": (149, 0, 3),
}
FLUX_GAINS = ("flux_p", "flux_i")
STEP_RESPONSE = {
    "velocity_feedforward": (68, 0, 1),
    "step_extrapolation": (207, 0, 1),
    "step_timeout_ms": (208, 1, 2000),
    "step_extrapolation_max_erpm": (209, 0, 2147483647),
}
ENCODER = {
    "encoder_counts_per_rev": (90, 1, 16777215),
    "encoder_direction": (91, 0, 1),
    "encoder_init_method": (92, 0, 3),
    "encoder_init_delay": (94, 1000, 10000),
    "encoder_init_velocity": (95, -200000, 200000),
    "encoder_index_offset": (96, -32768, 32767),
    "encoder_index_inverted": (97, 0, 1),
    "encoder_index_filter": (98, 0, 4),
}
MOTOR_SETUP = {
    "motor_type": (0, 0, 3),
    "pole_pairs": (1, 0, 127),
    "motor_direction": (2, 0, 1),
    "pwm_frequency": (3, 10000, 100000),
    "pwm_off_when_idle": (9, 0, 1),
    "adc_shunt_type": (12, 0, 4),
    "adc_phase_gain": (17, 0, 4),
    "adc_i3_gain": (18, 0, 4),
    "current_scaling_factor": (21, 1, 65535),
    "adc_ux1_mapping": (22, 0, 3),
    "adc_vx2_mapping": (23, 0, 3),
    "adc_wy1_mapping": (24, 0, 3),
    "adc_y2_mapping": (25, 0, 3),
    **{"adc_i%d_scale" % i: (26 + i, 1, 32767) for i in range(4)},
    **{"adc_i%d_inverted" % i: (30 + i, 0, 1) for i in range(4)},
    **{"adc_i%d_offset" % i: (34 + i, -32768, 32767) for i in range(4)},
}
STATUS = {
    "commutation_mode": 4,
    "max_torque_ma": MAX_TORQUE,
    "max_flux_ma": 7,
    "encoder_init_state": 93,
    "actual_torque_ma": 105,
    "actual_flux_ma": 107,
    "actual_velocity": 125,
    "target_position": 143,
    "actual_position": 144,
    "position_pi_error": 151,
    "step_divider_shift": STEP_DIVIDER,
    "step_dir_enabled": STEP_ENABLE,
    "general_status_flags": GENERAL_STATUS,
    "supply_voltage_decivolts": 290,
}
SCOPE_CHANNELS = {
    "current": {
        "target_torque_ma": 104, "actual_torque_ma": STATUS["actual_torque_ma"],
        "target_flux_ma": 106, "actual_flux_ma": STATUS["actual_flux_ma"],
    },
    "velocity": {"target_velocity": 124, "actual_velocity": STATUS["actual_velocity"],
                 "ramp_velocity": 69},
    "position": {"target_position": STATUS["target_position"],
                 "actual_position": STATUS["actual_position"], "ramp_position": 70},
    "error": {"position_pi_error": STATUS["position_pi_error"]},
    "velocity_error": {"velocity_pi_error": 132},
    "supply": {"supply_voltage_decivolts": STATUS["supply_voltage_decivolts"]},
    "temperature": {"chip_temperature_raw": 296},
}
SCOPE_ALL = {name: parameter for channels in SCOPE_CHANNELS.values()
             for name, parameter in channels.items()}
MIN_SCOPE_INTERVAL = 0.075
RAMDEBUG_OP = 142
RAMDEBUG_SLOTS = 4096
RAMDEBUG_CHUNK = 64
RAMDEBUG_LEASE = 30.
# Parameter Mode Reference Manual, table 18.
SCRIPT_OPS = frozenset((3, 5, 6, 9, 10, 14, 15, 19, 20, 21, 22, 23,
                        24, 27, 28, 33, 34, 35, 55, 56, 57))


class DriverError(Exception):
    pass


def checked_axis_write(tmcl, parameter, value):
    tmcl.set(parameter, value)
    actual = tmcl.get(parameter)
    if actual != value:
        raise DriverError("AP%d read back %d after writing %d" % (parameter, actual, value))


def encoder_feedback(tmcl):
    flags = tmcl.get(GENERAL_STATUS)
    state = {"commutation_mode": tmcl.get(4), "available": bool(flags & 0x20000000)}
    if state["available"]:
        state.update(counts=tmcl.get(90), direction=tmcl.get(91), method=tmcl.get(92),
                     initialization=tmcl.get(93), counter=tmcl.get(100))
        state["settings"] = {name: tmcl.get(spec[0]) for name, spec in ENCODER.items() if spec[0] >= 94}
    return state


def require_system_off(tmcl):
    if tmcl.get(4) != 0:
        raise DriverError("Select SYSTEM_OFF in bench mode before configuring feedback or reading the SPI sensor")


def check_tmcl_reply(reply, address, host, operation):
    if len(reply) != 9 or (sum(reply[:8]) & 255) != reply[8]:
        raise DriverError("Incomplete TMCL reply or invalid checksum")
    if reply[0] != host or reply[1] != address or reply[3] != operation:
        raise DriverError("Unexpected TMCL reply address or operation")


def restore_settings(tmcl, original, attempted):
    failures = []
    for ap in reversed(attempted):
        try:
            if tmcl.get(ap) != original[ap]:
                checked_axis_write(tmcl, ap, original[ap])
        except DriverError:
            failures.append("AP%d" % ap)
    if failures:
        raise DriverError("Unable to restore " + ", ".join(failures))


class AS5047D:
    # Tower Servo single-transfer settings, also used in read_as5047d.py.
    transfer_settings = {181: 500, 182: 2, 183: 2, 184: 0}
    decimal_counts = (2000, 1600, 1200, 800, 400, 200, 100, 32)
    binary_counts = (2048, 1024)

    def __init__(self, tmcl):
        self.tmcl = tmcl

    @staticmethod
    def _swap_word(value):
        return (value & 255) << 8 | ((value >> 8) & 255)

    def read(self, address):
        frame = 0x4000 | address
        frame |= (bin(frame).count("1") & 1) << 15
        packed = self._swap_word(frame)
        # The sensor replies to the preceding command.
        for _ in range(2):
            self.tmcl.set(185, packed)
            self.tmcl.set(189, 1)
        reply = self._swap_word(self.tmcl.get(185))
        if bin(reply).count("1") & 1:
            raise DriverError("AS5047D register 0x%04x returned invalid parity" % address)
        if reply & 0x4000:
            raise DriverError("AS5047D register 0x%04x returned its error flag" % address)
        return reply & 0x3fff

    def snapshot(self):
        tmcl = self.tmcl
        require_system_off(tmcl)
        if tmcl.get(189) not in (0, 1):
            raise DriverError("Stop continuous SPI encoder transfers before reading diagnostics")
        original = {ap: tmcl.get(ap) for ap in (*self.transfer_settings, 185)}
        try:
            for ap, value in self.transfer_settings.items():
                checked_axis_write(tmcl, ap, value)
            settings1, settings2 = self.read(0x18), self.read(0x19)
            zero = ((self.read(0x16) & 255) << 6) | (self.read(0x17) & 63)
            diagnostic, magnitude, angle = self.read(0x3ffc), self.read(0x3ffd), self.read(0x3ffe)
        finally:
            tmcl.set(189, 0)
            for ap, value in reversed(tuple(original.items())):
                checked_axis_write(tmcl, ap, value)
        choices = self.binary_counts if settings1 & 32 else self.decimal_counts
        index = (settings2 >> 5) & 7
        counts = choices[index] if not settings1 & 8 and index < len(choices) else None
        return {"angle": angle * 360. / 16384, "zero": zero, "magnitude": magnitude,
                "agc": diagnostic & 255, "locked": bool(diagnostic & 0x100),
                "overflow": bool(diagnostic & 0x200), "mag_high": bool(diagnostic & 0x400),
                "mag_low": bool(diagnostic & 0x800), "healthy": diagnostic & 0xf00 == 0x100,
                "abi_counts": counts, "sensor_direction": (settings1 >> 2) & 1}


def read_as5047d(tmcl):
    return AS5047D(tmcl).snapshot()


def xy_test_pattern(center, size, minimum, maximum):
    half = size * .5
    x, y = center[:2]
    left, right = x - half, x + half
    bottom, top = y - half, y + half
    if (not math.isfinite(size) or size <= 0
            or not minimum[0] <= left < right <= maximum[0]
            or not minimum[1] <= bottom < top <= maximum[1]):
        raise DriverError("XY test pattern is outside the printer travel limits")
    return [
        (left, bottom), (right, top), (left, top), (right, bottom),
        (left, bottom), (right, bottom), (right, top), (left, top),
        (left, bottom), (x, y),
    ]


def gain_candidates(p, i):
    if not 1 <= p <= 32767 or not 0 <= i <= 32767:
        raise DriverError("Establish working baseline PI gains before autotuning")
    results = [(p, i)]
    for scale in (.9, 1.1):
        candidate = (round(p * scale), round(i * scale))
        if 1 <= candidate[0] <= 32767 and 0 <= candidate[1] <= 32767 and candidate not in results:
            results.append(candidate)
    if len(results) == 1:
        raise DriverError("The baseline gains leave no distinct nearby gain trial")
    return results


def score_gain_trial(rows, start, end):
    measured = rows[start:end]
    if not 0 <= start < end <= len(rows) or len(measured) < 3:
        raise DriverError("RamDebug did not capture the complete XY motion")
    positions = [row[1] for row in measured]
    if max(positions) - min(positions) < 8:
        raise DriverError("Encoder did not report motion during the XY pattern")
    return math.sqrt(math.fsum(row[0] ** 2 for row in measured) / len(measured))


def field_weakening_profiles(original, gain, threshold, flux, current_limit):
    voltage_limit = min(original[OUTPUT_VOLTAGE_LIMIT], STEPPER_VOLTAGE_MAX)
    if not 1 <= gain <= 32767 or not 0 < threshold < voltage_limit:
        raise DriverError("Use a positive gain and a threshold below the stepper voltage limit")
    if not 0 < flux < current_limit:
        raise DriverError("Use a flux cap below the commissioned peak current limit")
    torque = math.isqrt(current_limit ** 2 - flux ** 2)
    baseline = {FIELD_WEAKENING_GAIN: 0, MAX_TORQUE: torque, MAX_FLUX: flux,
                FIELD_WEAKENING_THRESHOLD: threshold}
    return baseline, {**baseline, FIELD_WEAKENING_GAIN: gain}


def position_delta(before, after):
    return ((after - before + (1 << 31)) % (1 << 32)) - (1 << 31)


def corexy_trace(a, b, references, scales, origin, start, end):
    def motor_position(row, ref, scale):
        target = position_delta(ref, row[0]) * scale
        actual = target + position_delta(row[0], row[1]) * scale
        return target, actual, row[2]

    trace = []
    last_b = len(b["rows"]) - 1
    for index, row in enumerate(a["rows"]):
        timestamp = a["started_at"] + index / a["rate"]
        offset = (timestamp - b["started_at"]) * b["rate"]
        if not start <= timestamp <= end or not 0 <= offset <= last_b:
            continue
        at, aa, aq = motor_position(row, references[0], scales[0])
        first = int(offset)
        fraction = offset - first
        left = motor_position(b["rows"][first], references[1], scales[1])
        right = motor_position(b["rows"][min(first + 1, last_b)], references[1], scales[1])
        bt, ba, bq = (lo + fraction * (hi - lo) for lo, hi in zip(left, right))
        x, y = origin
        trace.append((timestamp - start, x + .5 * (at + bt), y + .5 * (at - bt),
                      x + .5 * (aa + ba), y + .5 * (aa - ba), aq, bq))
    return trace


def drag_cells(forward, reverse, left, right, y, speed, columns):
    width = (right - left) / columns

    def bins(trace, direction):
        groups = {}
        for first, second in zip(trace, trace[1:]):
            elapsed = second[0] - first[0]
            if elapsed <= 0:
                continue
            velocity = direction * (second[3] - first[3]) / elapsed
            if not .85 * speed <= velocity <= 1.15 * speed:
                continue
            x = (first[3] + second[3]) * .5
            if left <= x < right:
                column = int((x - left) / width)
                groups.setdefault(column, []).append(tuple(
                    (abs(first[i]) + abs(second[i])) * .5 for i in (5, 6)))
        return groups

    fwd, rev = bins(forward, 1), bins(reverse, -1)
    return [dict(column=col, x=left + (col + .5) * width, y=y,
                 a_ma=.5 * (median(row[0] for row in fwd[col]) + median(row[0] for row in rev[col])),
                 b_ma=.5 * (median(row[1] for row in fwd[col]) + median(row[1] for row in rev[col])))
            for col in sorted(fwd.keys() & rev.keys())]


def axis_motion_score(capture, scale, start, end, speed, tolerance):
    rows = [row for index, row in enumerate(capture["rows"])
            if start <= capture["started_at"] + index / capture["rate"] <= end]
    if len(rows) < 3:
        raise DriverError("The encoder capture did not cover the motion test")
    # Use a short velocity window to reduce count quantization on the plateau.
    window = min(max(1, round(capture["rate"] * .06)), max(1, (len(rows) - 1) // 2))
    factor = abs(scale) * capture["rate"] / window
    plateau = []
    for before, after in zip(rows, rows[window:]):
        ramp = abs(position_delta(before[0], after[0])) * factor
        if .95 * speed <= ramp <= 1.05 * speed:
            plateau.append((abs(position_delta(before[1], after[1])) * factor, after[2]))
    measured = median(pair[0] for pair in plateau) if len(plateau) >= 3 else None
    peak_error = max(abs(position_delta(row[0], row[1]) * scale) for row in rows)
    return dict(measured_speed=measured, peak_error=peak_error,
                tracked=measured is not None and .98 * speed <= measured <= 1.02 * speed
                and peak_error <= tolerance,
                flux_ma=median(pair[1] for pair in plateau) if plateau else None,
                peak_current_ma=max(row[3] for row in rows))


class GainTrials:
    def __init__(self, loop):
        self.id = uuid4().hex
        self.loop = loop
        self.state = "running"
        self.results = []
        self.recommended = None
        self.total = 0
        self.cancel = False
        self.error = ""

    def status(self):
        return {"id": self.id, "loop": self.loop, "state": self.state,
                "results": list(self.results), "recommended": self.recommended,
                "total": self.total, "error": self.error}

    def names(self):
        return (self.loop + "_p", self.loop + "_i")


class TMCL:
    def __init__(self, exchange, address, host_address):
        self.exchange = exchange
        self.address = address | 1   # Bit 0 is the UART autobaud sync bit.
        self.host_address = host_address

    def _request(self, operation, parameter, value=0, bank=0, status=100):
        # The parameter type is 12 bits, followed by a 4-bit motor/bank.
        body = (bytes((self.address, operation, parameter & 255,
                      ((parameter >> 8) << 4) | bank))
                + value.to_bytes(4, "big", signed=True))
        response = self.exchange(body + bytes((sum(body) & 255,)))
        check_tmcl_reply(response, self.address, self.host_address, operation)
        if response[2] != status:
            raise DriverError("TMCL status %d for AP%d" % (response[2], parameter))
        return int.from_bytes(response[4:8], "big", signed=True)

    def get(self, parameter):
        return self._request(6, parameter)

    def set(self, parameter, value):
        self._request(5, parameter, value)

    def inspect(self, operation, parameter=0, bank=0):
        if type(parameter) is not int or not 0 <= parameter <= 4095:
            raise DriverError("Parameter or type must be an integer from 0 to 4095")
        if operation == "axis" and bank == 0:
            return self.get(parameter)
        if operation == "global" and type(bank) is int and bank in (0, 2, 3):
            return self._request(10, parameter, bank=bank)
        if operation == "input" and type(bank) is int and bank in (0, 1) and parameter <= 18:
            return self._request(15, parameter, bank=bank)
        if operation == "info" and bank == 0:
            return self._request(157, parameter) & 0xffffffff
        raise DriverError("Select a supported TMCL read command and bank")


    def ramdebug(self, command, value=0, bank=0):
        return self._request(RAMDEBUG_OP, command, value, bank)

    def store(self):
        require_system_off(self)
        flags = self.get(GENERAL_STATUS)
        if not flags & 0xc0000000 or flags & 0x40:
            raise DriverError("Drive needs writable external memory configured for motor settings")
        self._request(7, 4095, -1, bank=15)
        if not self.get(GENERAL_STATUS) & 0x10:
            raise DriverError("Drive did not report that it stored the configuration")

    def script_status(self):
        state = self._request(135, 1)
        return {"state": (state >> 24) & 255, "pc": state & 65535,
                "accumulator": self._request(135, 2), "x_register": self._request(135, 3)}

    def download_script(self, instructions, reconnect):
        if not isinstance(instructions, list) or not 1 <= len(instructions) <= 65535:
            raise DriverError("Select a nonempty assembled TMCL script")
        for frame in instructions:
            if not isinstance(frame, list) or len(frame) != 4 or any(type(v) is not int for v in frame):
                raise DriverError("Invalid TMCL instruction")
            opcode, parameter, bank, value = frame
            if (opcode not in SCRIPT_OPS or not 0 <= parameter <= 4095 or not 0 <= bank <= 15
                    or not -(1 << 31) <= value < 1 << 31):
                raise DriverError("Unsupported TMCL instruction or operand")
            if opcode in (21, 22, 23) and not 0 <= value < len(instructions):
                raise DriverError("TMCL branch target is outside the script")
        require_system_off(self)
        flags = self.get(GENERAL_STATUS)
        if not flags & 0xc0000000 or flags & 0x80:
            raise DriverError("Script download requires a writable TMCL script partition")
        if (self._request(135, 1) >> 24) & 255:
            raise DriverError("Stop the running script before replacing it")
        try:
            self._request(132, 0)
            for opcode, parameter, bank, value in instructions:
                self._request(opcode, parameter, value, bank, status=101)
        except DriverError as error:
            try:
                reconnect()
                self._request(133, 0)
            except DriverError:
                raise DriverError("Script download was interrupted. Reset the drive to exit download mode.") from error
            raise DriverError("Drive rejected a program download and the script may be incomplete: %s" % error) from error
        try:
            self._request(133, 0)
        except DriverError as error:
            raise DriverError("Cannot verify that script download mode ended. Reset the drive before using it.") from error
        return {"instructions": len(instructions)}


class RegisterMode:
    def __init__(self, exchange, address, host):
        self.exchange = exchange
        self.address = address | 1
        self.host = host

    def read(self, block, offset):
        if (type(block) is not int or block not in (0, 1, 2)
                or type(offset) is not int or not 0 <= offset <= 2047):
            raise DriverError("Select an MCC, ADC, or system register with an offset from 0 to 2047")
        body = bytes((self.address, 148, offset & 255, ((offset >> 8) << 5) | block)) + bytes(4)
        reply = self.exchange(body + bytes((sum(body) & 255,)))
        check_tmcl_reply(reply, self.address, self.host, 148)
        if reply[2] != 100:
            raise DriverError("Register Mode status %d for block %d, offset %d" % (reply[2], block, offset))
        return int.from_bytes(reply[4:8], "big")


MAX_ADDON_BYTES = 65536


def parse_addon_hex(source):
    if not isinstance(source, str) or len(source) > 8 * MAX_ADDON_BYTES:
        raise DriverError("Choose a TMC9660 Intel HEX addon file")
    contents = {}
    base = 0
    eof = False
    for line in source.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            if eof or not line.startswith(":"):
                raise ValueError
            record = bytes.fromhex(line[1:])
            if len(record) < 5 or len(record) != record[0] + 5 or sum(record) & 255:
                raise ValueError
        except ValueError:
            raise DriverError("Intel HEX record has an invalid length or checksum") from None
        offset = int.from_bytes(record[1:3], "big")
        kind, data = record[3], record[4:-1]
        if kind == 0:
            for i, value in enumerate(data, base + offset):
                if i in contents or len(contents) >= MAX_ADDON_BYTES:
                    raise DriverError("Addon image has overlapping records or is too large")
                contents[i] = value
        elif kind == 1 and not offset and not data:
            eof = True
        elif kind in (2, 4) and not offset and len(data) == 2:
            base = int.from_bytes(data, "big") << (4 if kind == 2 else 16)
        elif kind not in (3, 5) or offset or len(data) != 4:
            raise DriverError("Unsupported Intel HEX record")
    if not eof or not contents:
        raise DriverError("Addon file must contain data and an end record")
    start, end = min(contents), max(contents) + 1
    length = end - start
    if not 48 <= length <= MAX_ADDON_BYTES or start % 8 or length % 8:
        raise DriverError("Addon SRAM image must be aligned to eight bytes and fit in the supported image size")
    # ADI Intel HEX files can omit alignment bytes within the SRAM image.
    return start, bytes(contents.get(i, 0) for i in range(start, end))


def boot_crc(data):
    # TMC9660 bootloader UART CRC-8, input lsb-first, polynomial 0x07.
    checksum = 0
    for byte in data:
        for _ in range(8):
            feedback = ((checksum >> 7) ^ byte) & 1
            checksum = ((checksum << 1) & 255) ^ (7 if feedback else 0)
            byte >>= 1
    return checksum


class Bootloader:
    def __init__(self, exchange, address, host):
        self.exchange = exchange
        self.address = address | 1
        self.host = host

    def request(self, opcode, value, allow_start=False):
        body = bytes((0x55, self.address, opcode)) + value.to_bytes(4, "big")
        reply = self.exchange(body + bytes((boot_crc(body),)), 8)
        if len(reply) != 8 or boot_crc(reply[:7]) != reply[7]:
            raise DriverError("Incomplete bootloader reply or invalid CRC")
        if reply[0] != self.host or reply[1] != self.address:
            raise DriverError("Unexpected TMC9660 bootloader reply address")
        status = reply[2]
        if status and not (allow_start and status in (19, 21)):
            raise DriverError("TMC9660 bootloader status %d for command %d" % (status, opcode))
        return int.from_bytes(reply[3:7], "big")

    def chip_id(self):
        chip = self.request(0, 0, allow_start=True)
        if chip != 0x544d0001:
            raise DriverError("Expected a TMC9660 bootloader")
        return chip

    def inspect(self):
        return {"chip": self.chip_id(), "version": self.request(0, 1),
                "features": self.request(0, 2), "revision": self.request(0, 13),
                "clock_mhz": self.request(0, 14), "variant": self.request(0, 28)}

    def load_addon(self, source):
        address, image = parse_addon_hex(source)
        self.chip_id()
        start, capacity = self.request(0, 5), self.request(0, 6)
        if address != start or len(image) > capacity:
            raise DriverError("Addon SRAM address or size does not match this TMC9660")
        self.request(9, 0)
        self.request(11, start + 8)
        for offset in range(8, len(image), 4):
            self.request(19, int.from_bytes(image[offset:offset + 4], "little"))
        self.request(11, start)
        self.request(18, len(image))
        self.request(26, crc32(image[8:]))
        self.request(27, 0)
        return {"address": start, "bytes": len(image)}


@dataclass
class Capture:
    id: str
    channels: tuple
    frames: int
    rate: float
    pretrigger: int
    expires: float
    captured: int = 0
    downloaded: bool = False

    def metadata(self):
        return {"id": self.id, "frames": self.captured or self.frames,
                "rate": self.rate, "pretrigger": self.pretrigger}


class RamDebug:
    # Parameter Mode reference manual, Tables 16 and 17.
    states = {1: "armed", 2: "capturing", 4: "pretrigger"}

    def __init__(self, tmcl, reactor):
        self.command = tmcl.ramdebug
        self.reactor = reactor
        self.mutex = reactor.mutex()
        self.active = None

    @staticmethod
    def _integer(value, minimum, maximum, label):
        if type(value) is not int or not minimum <= value <= maximum:
            raise DriverError("%s must be an integer from %d to %d"
                              % (label, minimum, maximum))
        return value

    def start(self, settings):
        if not isinstance(settings, dict):
            raise DriverError("Expected RamDebug settings")
        channels = settings.get("channels")
        if (not isinstance(channels, list) or not 1 <= len(channels) <= 4
                or any(type(p) is not int or not 0 <= p <= 4095 for p in channels)
                or len(set(channels)) != len(channels)):
            raise DriverError("Select one to four distinct RamDebug axis parameters")
        width = len(channels)
        rate = self._integer(settings.get("rate"), 1, 25000, "Sample rate")
        frames = self._integer(settings.get("frames"), 1, RAMDEBUG_SLOTS // width,
                               "Samples per channel")
        edge = self._integer(settings.get("trigger", 0), 0, 3, "Trigger")
        pretrigger = self._integer(settings.get("pretrigger", 0), 0,
                                   frames - 1 if edge else 0, "Pretrigger samples")
        source = settings.get("source", channels[0])
        if edge and (type(source) is not int or source not in channels):
            raise DriverError("Trigger source must be a capture channel")
        threshold = self._integer(settings.get("threshold", 0), -(1 << 31),
                                  (1 << 31) - 1, "Trigger threshold")

        with self.mutex:
            now = self.reactor.monotonic()
            active = self.active
            if active and not active.downloaded and now < active.expires:
                raise DriverError("A RamDebug capture is already active on this drive")
            maximum_channels = self.command(10, 0)
            capacity = self.command(10, 1)
            clock = self.command(10, 2)
            if maximum_channels < width or capacity < frames * width or not 0 < clock <= 25000:
                raise DriverError("The drive cannot capture the requested RamDebug channels or rate")
            prescaler = math.ceil(clock / rate) - 1
            self.active = None
            self.command(0)
            try:
                for parameter in channels:
                    self.command(4, parameter, bank=1)
                self.command(1, frames * width)
                self.command(3, prescaler)
                self.command(13, pretrigger * width)
                if edge:
                    self.command(5, source, bank=1)
                    self.command(6, -1)  # Preserve the complete signed trigger value.
                self.command(7, threshold if edge else 0, bank=edge)
            except DriverError:
                try:
                    self.command(0)
                except DriverError:
                    pass
                raise
            self.active = Capture(uuid4().hex, tuple(channels), frames, clock / (prescaler + 1),
                                  pretrigger, self.reactor.monotonic() + RAMDEBUG_LEASE)
            return self.active.metadata()

    def fetch(self, capture_id, offset):
        with self.mutex:
            active = self.active
            now = self.reactor.monotonic()
            if active is None or active.id != capture_id or now >= active.expires:
                raise DriverError("RamDebug capture expired or was replaced")
            self._integer(offset, 0, active.captured or active.frames, "Sample offset")
            active.expires = now + RAMDEBUG_LEASE
            if not active.captured:
                state = self.command(8)
                if state in self.states:
                    return {**active.metadata(), "state": self.states[state], "rows": []}
                if state != 3:
                    raise DriverError("RamDebug stopped before the capture completed")
                width = len(active.channels)
                slots = self.command(10, 3)
                prescaler = self.command(10, 4)
                clock = self.command(10, 2)
                if (not 0 < slots <= active.frames * width or slots % width
                        or not 0 <= prescaler or not 0 < clock <= 25000):
                    raise DriverError("Invalid RamDebug capture metadata")
                active.captured = slots // width
                active.rate = clock / (prescaler + 1)
                active.pretrigger = min(active.pretrigger, active.captured)
            self._integer(offset, 0, active.captured, "Sample offset")
            width = len(active.channels)
            end = min(active.captured, offset + RAMDEBUG_CHUNK // width)
            # IDE serial fallback sends the full index as the value in subcommand 9.
            rows = [
                [self.command(9, index * width + channel) for channel in range(width)]
                for index in range(offset, end)
            ]
            active.downloaded = active.downloaded or end == active.captured
            active.expires = self.reactor.monotonic() + RAMDEBUG_LEASE
            return {**active.metadata(), "state": "complete" if end == active.captured else "downloading",
                    "rows": rows}

    def cancel(self, capture_id):
        with self.mutex:
            if self.active is not None and self.active.id == capture_id:
                self.active = None
                self.command(0)


class Tuning:
    def __init__(self, tmcl, microsteps, settings, max_run_current):
        if microsteps < 1 or microsteps > 1024 or microsteps & (microsteps - 1):
            raise DriverError("microsteps must be a power of two from 1 to 1024")
        self.tmcl = tmcl
        self.divider = microsteps.bit_length() - 1
        self.settings = dict(settings)
        self.max_run_current = max_run_current
        if max_run_current is not None and not math.isfinite(max_run_current):
            raise DriverError("max_run_current must be finite")
        self.pending = {}
        self.initialized = False

    def _encode_setting(self, name, value, bench=False):
        if name == "run_current":
            limit = self.max_run_current
            if (limit is None or not math.isfinite(value)
                    or value <= 0 or value > limit):
                raise DriverError("run_current must be positive and within "
                                  "the configured max_run_current")
            current_ma = round(value * CURRENT_SCALE)
            if not 1 <= current_ma <= 65535:
                raise DriverError("run_current is outside the TMC9660 AP6 range")
            return MAX_TORQUE, current_ma
        spec = GAINS.get(name) or ENCODER.get(name)
        if bench:
            spec = spec or MOTOR_SETUP.get(name)
        if spec is None:
            raise DriverError("Unknown TMC9660 setting '%s'" % (name,))
        parameter, minimum, maximum = spec
        if not isinstance(value, int) or not minimum <= value <= maximum:
            raise DriverError("%s must be an integer from %d to %d"
                              % (name, minimum, maximum))
        return parameter, value

    def _write_and_check(self, parameter, value):
        checked_axis_write(self.tmcl, parameter, value)

    def _require_flux_loop(self, name):
        if name in FLUX_GAINS and self.tmcl.get(113) != 1:
            raise DriverError("Set separate_torque_flux=1 to tune flux gains")

    def initialize(self):
        self.initialized = False
        if self.tmcl.get(MOTOR_TYPE) != 2:
            raise DriverError("Expected a commissioned two-phase stepper "
                              "in TMC9660 Parameter Mode (AP0=2)")
        if not self.tmcl.get(GENERAL_STATUS) & STEP_DIR_AVAILABLE:
            raise DriverError("Enable STEP/DIR pins in the TMC9660 boot configuration")
        self._write_and_check(STEP_ENABLE, 0)
        self._write_and_check(STEP_DIVIDER, self.divider)
        for name in (*ENCODER, "run_current", *GAINS):
            if name in self.settings:
                if name in FLUX_GAINS and self.tmcl.get(113) != 1:
                    continue
                parameter, encoded = self._encode_setting(name, self.settings[name])
                if name in ENCODER:
                    if self.tmcl.get(parameter) == encoded:
                        continue
                    require_system_off(self.tmcl)
                self._write_and_check(parameter, encoded)
        self._write_and_check(STEP_ENABLE, 1)
        self.pending.clear()
        self.initialized = True

    def require_ready(self):
        if not self.initialized:
            raise DriverError("TMC9660 needs INIT_TMC")
        if self.tmcl.get(STEP_ENABLE) != 1:
            self.initialized = False
            raise DriverError("TMC9660 lost STEP/DIR initialization")

    def read_setting(self, name):
        if name == "run_current":
            return self.tmcl.get(MAX_TORQUE) / CURRENT_SCALE
        spec = GAINS.get(name)
        if spec is None:
            raise DriverError("Unknown tuning parameter '%s'" % (name,))
        self._require_flux_loop(name)
        return self.tmcl.get(spec[0])

    def adjust(self, name, value):
        if name != "run_current" and name not in GAINS:
            raise DriverError("Unknown tuning parameter '%s'" % (name,))
        parameter, encoded = self._encode_setting(name, value)
        self.require_ready()
        self._require_flux_loop(name)
        previous = self.tmcl.get(parameter)
        try:
            self._write_and_check(parameter, encoded)
        except DriverError as error:
            try:
                if self.tmcl.get(parameter) != previous:
                    self._write_and_check(parameter, previous)
            except DriverError as rollback_error:
                self.initialized = False
                raise DriverError("AP%d could not be restored: %s"
                                  % (parameter, rollback_error)) from error
            raise
        if name not in self.settings:
            self.settings[name] = (previous / CURRENT_SCALE
                                   if name == "run_current" else previous)
        self.pending[name] = value
        return encoded / CURRENT_SCALE if name == "run_current" else encoded

    def profile(self, bench=False):
        separate = self.tmcl.get(113)
        fields = dict(GAINS)
        if self.tmcl.get(GENERAL_STATUS) & 0x20000000:
            fields.update(ENCODER)
        if bench:
            fields.update(MOTOR_SETUP)
        values = {name: self.tmcl.get(spec[0]) for name, spec in fields.items()
                  if name not in FLUX_GAINS and name != "separate_torque_flux"}
        values["separate_torque_flux"] = separate
        if separate == 1:
            values.update({name: self.tmcl.get(GAINS[name][0]) for name in FLUX_GAINS})
        if self.max_run_current is not None:
            values["run_current"] = self.tmcl.get(MAX_TORQUE) / CURRENT_SCALE
        return values

    def apply_profile(self, values, bench=False):
        setup = MOTOR_SETUP if bench else {}
        allowed = (*setup, *ENCODER, *GAINS, "run_current")
        if (not isinstance(values, dict) or not values
                or any(name not in allowed or type(value) not in (int, float)
                       or (name != "run_current" and type(value) is not int)
                       for name, value in values.items())):
            raise DriverError("Select supported numeric TMC9660 profile settings")
        ordered = (name for name in (*setup, "separate_torque_flux", *ENCODER,
                                     *(name for name in GAINS if name != "separate_torque_flux"),
                                     "run_current") if name in values)
        commands = [(name, *self._encode_setting(name, values[name], bench)) for name in ordered]
        if not bench:
            self.require_ready()
        if bench or any(name in ENCODER for name in values):
            require_system_off(self.tmcl)
        if any(name in ENCODER for name in values) and not self.tmcl.get(GENERAL_STATUS) & 0x20000000:
            raise DriverError("Enable ABN1 in the TMC9660 boot configuration first")
        if any(name in FLUX_GAINS for name in values):
            separate = values.get("separate_torque_flux")
            if separate is None:
                separate = self.tmcl.get(113)
            if separate != 1:
                raise DriverError("Enable separate torque and flux loops to apply flux gains")
        original = {ap: self.tmcl.get(ap) for _, ap, _ in commands}
        attempted = []
        try:
            for name, parameter, encoded in commands:
                attempted.append(parameter)
                self._write_and_check(parameter, encoded)
        except DriverError as error:
            try:
                restore_settings(self.tmcl, original, attempted)
            except DriverError as rollback_error:
                self.initialized = False
                raise DriverError("Profile rollback failed: %s" % rollback_error) from error
            raise
        applied = {}
        for name, parameter, encoded in commands:
            applied[name] = encoded / CURRENT_SCALE if name == "run_current" else encoded
            if not bench:
                baseline = original[parameter] / CURRENT_SCALE if name == "run_current" else original[parameter]
                self.settings.setdefault(name, baseline)
        if not bench:
            self.pending.update(applied)
        return applied

    def snapshot(self):
        status = {name: self.tmcl.get(parameter)
                  for name, parameter in STATUS.items()}
        status["general_status_flags"] &= 0xffffffff
        status.update({name: self.tmcl.get(spec[0]) for name, spec in ENCODER.items()})
        for name, spec in GAINS.items():
            if name in FLUX_GAINS and not status["separate_torque_flux"]:
                continue
            status[name] = self.tmcl.get(spec[0])
        return status

    def sample(self, group, parameters=()):
        if not self.initialized:
            raise DriverError("TMC9660 needs INIT_TMC")
        channels = SCOPE_ALL if group == "all" else SCOPE_CHANNELS.get(group)
        if channels is None:
            raise DriverError("Unknown scope group")
        if (not isinstance(parameters, (tuple, list)) or len(parameters) > 4
                or any(type(p) is not int or p < 0 or p > 4095 for p in parameters)):
            raise DriverError("Select up to four axis parameters from 0 to 4095")
        if parameters:
            channels = {**channels, **{"ap_%d" % p: p for p in parameters}}
        return {name: self.tmcl.get(parameter) for name, parameter in channels.items()}


class UsbUart:
    def __init__(self, config, port):
        printer = config.get_printer()
        self.path = port
        self.baud = config.getchoice("uart_baud", BAUD_RATES, "115200")
        self.reactor = printer.get_reactor()
        self.mutex = self.reactor.mutex()
        self.port = None
        printer.register_event_handler("klippy:disconnect", self._disconnect)

    def connect(self):
        with self.mutex:
            if self.port is not None:
                return
            try:
                self.port = serial.Serial(self.path, self.baud, timeout=0,
                                          write_timeout=0, exclusive=True)
            except (OSError, ValueError) as exc:
                raise DriverError("Cannot open %s: %s" % (self.path, exc)) from exc

    def _close(self):
        port, self.port = self.port, None
        if port is not None:
            try:
                port.close()
            except OSError:
                pass

    def _disconnect(self):
        self._close()

    def _wait(self, deadline):
        now = self.reactor.monotonic()
        if now >= deadline:
            raise DriverError("UART transaction timed out")
        self.reactor.pause(min(deadline, now + .001))

    def exchange(self, request, reply_length=9):
        with self.mutex:
            port = self.port
            if port is None:
                raise DriverError("USB UART is closed. Run INIT_TMC to reconnect.")
            deadline = self.reactor.monotonic() + .15
            try:
                port.reset_input_buffer()
                while request:
                    request = request[port.write(request):]
                    if request:
                        self._wait(deadline)
                reply = bytearray()
                while len(reply) < reply_length:
                    reply.extend(port.read(reply_length - len(reply)))
                    if len(reply) < reply_length:
                        self._wait(deadline)
            except (OSError, DriverError) as exc:
                # A late reply has no parameter ID. Reopen explicitly after
                # a timeout so a reply cannot be applied to a later request.
                self._close()
                raise DriverError("%s: %s" % (self.path, exc)) from exc
            return bytes(reply)


class McuUART:
    def __init__(self, config):
        printer = config.get_printer()
        pins = printer.lookup_object("pins")
        rx = pins.lookup_pin(config.get("uart_pin"), can_pullup=True)
        tx = pins.lookup_pin(config.get("tx_pin"))
        self.mcu = rx["chip"]
        if tx["chip"] != self.mcu or rx["pin"] == tx["pin"]:
            raise config.error("TMC9660 requires separate RX and TX pins on one MCU")
        self.rx_pin = rx
        self.tx_pin = tx
        self.baud = config.getchoice("uart_baud", BAUD_RATES, "115200")
        self.oid = self.mcu.create_oid()
        self.queue = self.mcu.alloc_command_queue()
        # Idle polling during a reply occupies MCU timers. Use one exchange
        # at a time per MCU, including across the two CoreXY drives.
        mutex_name = "tmc9660_mutex " + self.mcu.get_name()
        self.mutex = printer.lookup_object(mutex_name, None)
        if self.mutex is None:
            self.mutex = printer.get_reactor().mutex()
            printer.add_object(mutex_name, self.mutex)
        self.query = None
        self.error = printer.command_error
        self.mcu.register_config_callback(self._build_config)

    def _build_config(self):
        if self.mcu.try_lookup_command(
                "tmc9660_uart_send oid=%c write=%*s read=%c") is None:
            raise self.error("The MCU firmware needs the TMC9660 UART transport")
        ticks = self.mcu.seconds_to_clock(1. / self.baud)
        self.mcu.add_config_cmd(
            "config_tmc9660_uart oid=%d rx_pin=%s tx_pin=%s pull_up=%d"
            " bit_ticks=%d"
            % (self.oid, self.rx_pin["pin"], self.tx_pin["pin"],
               self.rx_pin["pullup"], ticks))
        self.query = self.mcu.lookup_query_command(
            "tmc9660_uart_send oid=%c write=%*s read=%c",
            "tmc9660_uart_response oid=%c status=%c data=%*s",
            oid=self.oid, cq=self.queue, is_async=True)

    def connect(self):
        if self.query is None:
            raise DriverError("MCU UART transport is unavailable")

    def exchange(self, request):
        with self.mutex:
            try:
                result = self.query.send([self.oid, request, 9], retry=False)
            except self.error as exc:
                raise DriverError(str(exc)) from exc
        if result["status"] == 1:
            raise DriverError("UART response timed out")
        if result["status"]:
            raise DriverError("UART stop-bit framing error")
        return bytes(result["data"])


class Bench9660:
    def __init__(self, config):
        printer = config.get_printer()
        modes = {mode: mode for mode in ("parameter", "register", "bootloader")}
        self.mode = config.getchoice("mode", modes, "parameter")
        port = config.get("uart_port")
        address = config.getint("uart_address", 1, minval=0, maxval=255)
        host = config.getint("host_address", 255, minval=0, maxval=255)
        current = config.getfloat("max_run_current", None, above=0., maxval=65535. / CURRENT_SCALE)
        self.serial = UsbUart(config, port)
        self.mutex = printer.get_reactor().mutex()
        if self.mode == "register":
            self.registers = RegisterMode(self.serial.exchange, address, host)
        elif self.mode == "bootloader":
            self.boot = Bootloader(self.serial.exchange, address, host)
        else:
            self.tmcl = TMCL(self.serial.exchange, address, host)
            try:
                self.tuning = Tuning(self.tmcl, 16, {}, current)
            except DriverError as exc:
                raise config.error(str(exc)) from exc
        printer.lookup_object("webhooks").register_mux_endpoint(
            "tmc9660/tools", "stepper", "bench", self.handle_tools)

    def get_status(self, eventtime):
        return {"mode": self.mode}

    def handle_tools(self, request):
        action = request.get_str("action")
        try:
            with self.mutex:
                self.serial.connect()
                result = self.handle_action(action, request)
        except DriverError as exc:
            raise request.error(str(exc)) from exc
        request.send(result)

    def handle_action(self, action, request):
        if self.mode == "bootloader":
            if action == "boot_info":
                return self.boot.inspect()
            if action == "load_addon":
                return self.boot.load_addon(request.get_str("hex"))
        elif self.mode == "register":
            if action == "read" and request.get_str("kind") == "register":
                return {"value": self.registers.read(request.get("bank", 0), request.get("number", 0))}
        else:
            if action == "read":
                return inspect_parameter(self.tmcl, request)
            if action == "encoder":
                return encoder_feedback(self.tmcl)
            if action == "sensor":
                return read_as5047d(self.tmcl)
            if action == "system_off":
                # Some idle PWM configurations keep the motor phases driven.
                checked_axis_write(self.tmcl, 4, 0)
                checked_axis_write(self.tmcl, 9, 1)
                return {"commutation_mode": 0}
            if action == "profile":
                return {"settings": self.tuning.profile(bench=True)}
            if action == "adc":
                return {"values": [self.tmcl.get(ap) for ap in range(13, 17)]}
            if action == "apply":
                return {"settings": self.tuning.apply_profile(request.get("settings", {}), bench=True)}
            if action == "store":
                self.tmcl.store()
                return {}
            if action == "script_status":
                return self.tmcl.script_status()
            if action == "script_download":
                return self.tmcl.download_script(request.get("instructions"), self.serial.connect)
            if action == "script_stop":
                self.tmcl._request(128, 0)
                checked_axis_write(self.tmcl, 4, 0)
                checked_axis_write(self.tmcl, 9, 1)
                return self.tmcl.script_status()
            if action == "script_run":
                require_system_off(self.tmcl)
                self.tmcl._request(129, 1, 0)
                return self.tmcl.script_status()
        raise DriverError("Tool is unavailable in %s mode" % self.mode)


def inspect_parameter(tmcl, request):
    return {"value": tmcl.inspect(request.get_str("kind"), request.get("number", 0), request.get("bank", 0))}


class TMC9660:
    def __init__(self, config):
        self.printer = printer = config.get_printer()
        self.section = config.get_name()
        self.stepper_name = self.section.split()[-1]
        if not config.has_section(self.stepper_name):
            raise config.error("A [%s] section is required" % (self.stepper_name,))
        stepper_config = config.getsection(self.stepper_name)
        microsteps = stepper_config.getint("microsteps", minval=1)
        max_current = config.getfloat("max_run_current", None, above=0.,
                                      maxval=65535. / CURRENT_SCALE)
        current = config.getfloat("run_current", None, above=0.,
                                  maxval=max_current)
        if current is not None and max_current is None:
            raise config.error("run_current requires max_run_current")
        settings = {}
        for name, (_, minimum, maximum) in {**ENCODER, **GAINS}.items():
            value = config.getint(name, None, minval=minimum, maxval=maximum)
            if value is not None:
                settings[name] = value
        if current is not None:
            settings["run_current"] = current
        address = config.getint("uart_address", 1, minval=0, maxval=255)
        host_address = config.getint("host_address", 255, minval=0, maxval=255)
        port = config.get("uart_port", None)
        if port is None:
            self.transport = McuUART(config)
        else:
            if config.get("uart_pin", None) is not None or config.get("tx_pin", None) is not None:
                raise config.error("Choose uart_port or the MCU UART pin pair")
            self.transport = UsbUart(config, port)
        try:
            tmcl = TMCL(self.transport.exchange, address, host_address)
            self.tuning = Tuning(tmcl, microsteps, settings, max_current)
        except DriverError as exc:
            raise config.error(str(exc)) from exc
        self.status = {}
        self.faulted = False
        self.sample_time = -math.inf
        self.sampling = False
        self.ramdebug = RamDebug(tmcl, printer.get_reactor())
        self.trials = None
        webhooks = printer.lookup_object("webhooks")
        webhooks.register_mux_endpoint("tmc9660/sample", "stepper", self.stepper_name,
                                      self._handle_scope)
        webhooks.register_mux_endpoint("tmc9660/ramdebug", "stepper", self.stepper_name,
                                      self._handle_ramdebug)
        webhooks.register_mux_endpoint("tmc9660/tools", "stepper", self.stepper_name,
                                      self._handle_tools)
        fault_pin = config.get("fault_pin", None)
        if fault_pin is not None:
            buttons = printer.load_object(config, "buttons")
            buttons.register_buttons([fault_pin], self._handle_fault)
        printer.register_event_handler("klippy:connect", self._connect)

        gcode = printer.lookup_object("gcode")
        for name, callback, desc in (
                ("DUMP_TMC", self.cmd_DUMP_TMC, "Read TMC stepper driver status"),
                ("INIT_TMC", self.cmd_INIT_TMC, "Initialize TMC stepper driver"),
                ("SET_TMC_CURRENT", self.cmd_SET_TMC_CURRENT,
                 "Set TMC stepper driver current"),
                ("TUNE_TMC9660", self.cmd_TUNE_TMC9660,
                 "Read or adjust TMC9660 servo tuning"),
                ("SAVE_TMC9660", self.cmd_SAVE_TMC9660,
                 "Stage verified TMC9660 tuning for SAVE_CONFIG"),
                ("TEST_TMC9660_PATTERN", self.cmd_TEST_TMC9660_PATTERN,
                 "Run a bounded XY motion test for TMC9660 capture")):
            gcode.register_mux_command(name, "STEPPER", self.stepper_name, callback,
                                       desc=desc)

    def _initialize(self):
        self.tuning.initialized = False
        self.transport.connect()
        self.tuning.initialize()

    def _connect(self):
        try:
            self._initialize()
        except DriverError as exc:
            raise self.printer.config_error(
                "%s: %s. Check J3 wiring, baud and commissioning."
                % (self.section, exc)) from exc
        enable = self.printer.lookup_object("stepper_enable")
        enable.lookup_enable(self.stepper_name).register_state_callback(
            self._handle_enable)

    def _handle_enable(self, print_time, is_enable):
        if is_enable and (self.faulted or not self.tuning.initialized):
            self.printer.invoke_shutdown("%s is not ready" % (self.section,))

    def _handle_fault(self, eventtime, state):
        self.faulted = bool(state)
        if self.faulted and self.tuning.initialized:
            self.printer.invoke_async_shutdown("%s asserted FAULTN" % (self.section,))

    def _wait_idle(self, gcmd, require_disabled=False):
        sdcard = self.printer.lookup_object("virtual_sdcard", None)
        stats = self.printer.lookup_object("print_stats", None)
        eventtime = self.printer.get_reactor().monotonic()
        if ((sdcard is not None and sdcard.is_active())
                or (stats is not None
                    and stats.get_status(eventtime)["state"] in ("printing", "paused"))):
            raise gcmd.error("Finish the print before changing TMC9660 tuning")
        self.printer.lookup_object("toolhead").wait_moves()
        if require_disabled:
            enable = self.printer.lookup_object("stepper_enable")
            if enable.lookup_enable(self.stepper_name).is_motor_enabled():
                raise gcmd.error("Disable the motors (M84) before TMC9660 setup")

    def _fail(self, gcmd, error):
        if not self.tuning.initialized:
            self.printer.invoke_shutdown("%s: %s" % (self.section, error))
        raise gcmd.error("%s: %s" % (self.section, error))

    def cmd_INIT_TMC(self, gcmd):
        self._wait_idle(gcmd, require_disabled=True)
        try:
            self._initialize()
        except DriverError as exc:
            self._fail(gcmd, exc)
        self.status = {}
        gcmd.respond_info("%s initialized" % (self.section,))

    def cmd_TEST_TMC9660_PATTERN(self, gcmd):
        size = gcmd.get_float("SIZE", 40., above=0.)
        speed = gcmd.get_float("SPEED", None, above=0.)
        try:
            toolhead, points, speed, _ = self._pattern(gcmd, size, speed)
        except DriverError as exc:
            raise gcmd.error(str(exc)) from exc
        self._move_pattern(toolhead, points, speed)
        gcmd.respond_info("TMC9660 XY pattern complete")

    def _pattern(self, gcmd, size, speed):
        if self.stepper_name not in ("stepper_x", "stepper_y"):
            raise DriverError("Select an X or Y motor for the XY test pattern")
        self._wait_idle(gcmd)
        toolhead = self.printer.lookup_object("toolhead")
        status = toolhead.get_status(self.printer.get_reactor().monotonic())
        if not {"x", "y"}.issubset(status["homed_axes"]):
            raise DriverError("Home X and Y before running the test pattern")
        if self.faulted:
            raise DriverError("Clear the TMC9660 fault before running the test pattern")
        max_speed = status["max_velocity"]
        speed = min(75., max_speed) if speed is None else speed
        if not math.isfinite(speed) or not 0 < speed <= max_speed:
            raise DriverError("Test speed must be within the printer's velocity limit")
        self.tuning.require_ready()
        points = xy_test_pattern(toolhead.get_position(), size,
                                 status["axis_minimum"], status["axis_maximum"])
        return toolhead, points, speed, status["max_accel"]

    @staticmethod
    def _move_pattern(toolhead, points, speed):
        for point in points:
            toolhead.manual_move(point, speed)
        toolhead.wait_moves()

    def _gain_trial_motion(self, trial, toolhead, points, speed, frames):
        reactor = self.printer.get_reactor()
        error_ap = 132 if trial.loop == "velocity" else 151
        capture = self.ramdebug.start({"channels": [error_ap, 144], "rate": 100, "frames": frames})
        capture_id, rate = capture["id"], capture["rate"]
        started = reactor.monotonic()
        try:
            self._move_pattern(toolhead, points, speed)
            completed = reactor.monotonic()
            end = math.ceil((completed - started) * rate)
            if end >= frames:
                raise DriverError("XY motion exceeded the RamDebug recording. Reduce the box size or increase speed.")
            rows = []
            deadline = started + frames / rate + 2.
            while True:
                if trial.cancel:
                    return None
                if self.faulted or self.printer.is_shutdown():
                    raise DriverError("Drive fault or Klipper shutdown during the motion trial")
                if reactor.monotonic() > deadline and not rows:
                    raise DriverError("RamDebug did not finish the motion recording")
                part = self.ramdebug.fetch(capture_id, len(rows))
                rows.extend(part["rows"])
                if part["state"] == "complete":
                    return score_gain_trial(rows, 0, end)
                if not rows:
                    reactor.pause(reactor.monotonic() + .1)
        finally:
            self.ramdebug.cancel(capture_id)

    def _run_gain_trials(self, trial, request, size, speed):
        try:
            gcode = self.printer.lookup_object("gcode")
            with gcode.get_mutex():
                self._test_gain_candidates(trial, request, size, speed)
            trial.state = "cancelled" if trial.cancel else "complete"
        except (DriverError, request.error, self.printer.command_error) as exc:
            trial.error = str(exc)
            trial.state = "failed"
        except Exception:
            logging.exception("TMC9660 gain trials failed")
            trial.error = "Unexpected tuning error. Check klippy.log."
            trial.state = "failed"

    def _test_gain_candidates(self, trial, request, size, speed):
        if trial.cancel:
            return
        toolhead, points, speed, accel = self._pattern(request, size, speed)
        tmcl = self.tuning.tmcl
        if tmcl.get(4) != 5 or tmcl.get(93) != 3:
            raise DriverError("Complete ABN encoder alignment and select ABN commutation before autotuning")
        locations = [toolhead.get_position()[:2], *points]
        estimate = sum(math.hypot(b[0] - a[0], b[1] - a[1]) / speed + 2 * speed / accel
                       for a, b in zip(locations, locations[1:]))
        frames = math.ceil(100 * (estimate + 2.))
        if frames > RAMDEBUG_SLOTS // 2:
            raise DriverError("XY pattern is too long for RamDebug. Reduce the box size or increase speed.")
        gain_aps = tuple(GAINS[name][0] for name in trial.names())
        original = {ap: tmcl.get(ap) for ap in gain_aps}
        candidates = gain_candidates(*original.values())
        trial.total = len(candidates)
        try:
            for index, (p, i) in enumerate(candidates):
                if trial.cancel:
                    break
                if index:
                    for ap, value in zip(gain_aps, (p, i)):
                        checked_axis_write(tmcl, ap, value)
                score = self._gain_trial_motion(trial, toolhead, points, speed, frames)
                if score is None:
                    break
                trial.results.append({"p": p, "i": i, "rms": score})
        finally:
            try:
                restore_settings(tmcl, original, gain_aps)
            except DriverError as exc:
                self.tuning.initialized = False
                self.printer.invoke_shutdown("%s failed to restore the baseline PI gains" % self.section)
                raise DriverError("Could not restore the baseline gains: %s" % exc) from exc
        if not trial.cancel and len(trial.results) == trial.total:
            best = min(trial.results, key=lambda result: result["rms"])
            if best["rms"] < trial.results[0]["rms"] * .95:
                trial.recommended = best

    def _autotune(self, action, request):
        if action == "trial_status":
            return self.trials.status() if self.trials else {"state": "idle"}
        if action == "trial_cancel":
            if self.trials and self.trials.id == request.get_str("id"):
                self.trials.cancel = True
            return {}
        if self.trials and self.trials.state == "running":
            raise DriverError("Gain trials are already running for this drive")
        loop = request.get_str("loop")
        size, speed = request.get_float("size"), request.get_float("speed")
        if loop not in ("velocity", "position") or not (math.isfinite(size) and math.isfinite(speed) and size > 0 and speed > 0):
            raise DriverError("Select a loop, positive box size and speed")
        trial = self.trials = GainTrials(loop)
        self.printer.get_reactor().register_callback(
            lambda eventtime: self._run_gain_trials(trial, request, size, speed))
        return trial.status()

    def cmd_DUMP_TMC(self, gcmd):
        try:
            self.status = self.tuning.snapshot()
        except DriverError as exc:
            raise gcmd.error("%s: %s" % (self.section, exc)) from exc
        lines = ["%s parameters (position and velocity in drive units)" % self.section]
        lines.extend("%s: %s" % item for item in self.status.items())
        lines.append("fault_pin_asserted: %d" % self.faulted)
        gcmd.respond_info("\n".join(lines))

    def _handle_scope(self, web_request):
        group = web_request.get_str("group")
        parameters = web_request.get("parameters", [])
        now = self.printer.get_reactor().monotonic()
        if self.sampling or now - self.sample_time < MIN_SCOPE_INTERVAL:
            raise web_request.error("Scope sample requested too quickly")
        self.sample_time = now
        self.sampling = True
        try:
            values = self.tuning.sample(group, parameters)
        except DriverError as exc:
            raise web_request.error(str(exc)) from exc
        finally:
            self.sampling = False
        web_request.send({"time": now, "values": values})

    def _handle_ramdebug(self, web_request):
        action = web_request.get_str("action")
        try:
            if action == "cancel":
                self.ramdebug.cancel(web_request.get_str("id"))
                result = {}
            else:
                if not self.tuning.initialized:
                    raise DriverError("TMC9660 needs INIT_TMC")
                if action == "start":
                    result = self.ramdebug.start(web_request.get("settings"))
                elif action == "fetch":
                    result = self.ramdebug.fetch(web_request.get_str("id"),
                                                web_request.get("offset", 0))
                else:
                    raise DriverError("Unknown RamDebug action")
        except DriverError as exc:
            raise web_request.error(str(exc)) from exc
        web_request.send(result)

    def _handle_tools(self, request):
        action = request.get_str("action")
        tmcl = self.tuning.tmcl
        try:
            if action in ("trial_start", "trial_status", "trial_cancel"):
                result = self._autotune(action, request)
            elif action == "read":
                result = inspect_parameter(tmcl, request)
            elif action == "encoder":
                result = encoder_feedback(tmcl)
            elif action == "profile":
                result = {"settings": self.tuning.profile()}
            elif action in ("sensor", "apply", "trial_apply"):
                with self.printer.lookup_object("gcode").get_mutex():
                    values = request.get("settings", {})
                    if action == "trial_apply":
                        trial = self.trials
                        if not trial or trial.id != request.get_str("id") or not trial.recommended:
                            raise DriverError("No completed trial recommendation is available")
                        names = trial.names()
                        applied = (trial.recommended["p"], trial.recommended["i"])
                        original = trial.results[0]
                        if tuple(self.tuning.read_setting(name) for name in names) != (original["p"], original["i"]):
                            raise DriverError("The gains changed since the trial. Run autotune again.")
                        values = dict(zip(names, applied))
                    encoder_change = isinstance(values, dict) and any(name in ENCODER for name in values)
                    self._wait_idle(request, require_disabled=action == "sensor" or encoder_change)
                    if action == "sensor":
                        result = read_as5047d(tmcl)
                    else:
                        if self.faulted:
                            raise DriverError("Clear the drive fault before applying a profile")
                        applied = self.tuning.apply_profile(values)
                        result = {"settings": applied}
                        for name, value in applied.items():
                            if name == "run_current":
                                self.status["max_torque_ma"] = round(value * CURRENT_SCALE)
                            else:
                                self.status[name] = value
            else:
                raise DriverError("Unknown TMC9660 tool")
        except DriverError as exc:
            raise request.error(str(exc)) from exc
        request.send(result)

    def cmd_SET_TMC_CURRENT(self, gcmd):
        if gcmd.get("HOLDCURRENT", None) is not None:
            raise gcmd.error("The TMC9660 uses a single commanded torque limit")
        value = gcmd.get_float("CURRENT", None, above=0.)
        self._tune(gcmd, "run_current", value)

    def cmd_TUNE_TMC9660(self, gcmd):
        name = gcmd.get("PARAMETER", "").lower()
        if not name:
            gcmd.respond_info("Tunable parameters: " + ", ".join(("run_current", *GAINS)))
            return
        if name == "run_current":
            value = gcmd.get_float("VALUE", None, above=0.)
        else:
            value = gcmd.get_int("VALUE", None)
        self._tune(gcmd, name, value)

    def _tune(self, gcmd, name, value):
        if value is not None:
            self._wait_idle(gcmd)
        try:
            if value is not None:
                applied = self.tuning.adjust(name, value)
                self.status.pop(name, None)
                if name == "run_current":
                    self.status.pop("max_torque_ma", None)
            else:
                applied = self.tuning.read_setting(name)
        except DriverError as exc:
            self._fail(gcmd, exc)
        gcmd.respond_info("%s %s = %.8g%s"
                          % (self.section, name, applied,
                             " A RMS equivalent" if name == "run_current" else ""))

    def cmd_SAVE_TMC9660(self, gcmd):
        self._wait_idle(gcmd)
        changes = dict(self.tuning.pending)
        if not changes:
            gcmd.respond_info("%s has no pending tuning changes" % (self.section,))
            return
        try:
            self.tuning.require_ready()
            for name, value in changes.items():
                parameter, encoded = self.tuning._encode_setting(name, value)
                if self.tuning.tmcl.get(parameter) != encoded:
                    raise DriverError("AP%d changed before save" % (parameter,))
        except DriverError as exc:
            self._fail(gcmd, exc)
        configfile = self.printer.lookup_object("configfile")
        for name, value in changes.items():
            configfile.set(self.section, name, str(value))
        self.tuning.settings.update(changes)
        self.tuning.pending.clear()
        gcmd.respond_info("%s staged. Run SAVE_CONFIG to write printer.cfg."
                          % (self.section,))

    def get_status(self, eventtime):
        return {
            "initialized": self.tuning.initialized,
            "fault_pin_asserted": self.faulted,
            "driver_status": dict(self.status),
            "pending_tuning": dict(self.tuning.pending),
        }


def load_config_prefix(config):
    return TMC9660(config)


def load_config(config):
    return Bench9660(config)
