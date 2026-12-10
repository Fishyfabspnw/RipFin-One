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
TWO_PHASE_STEPPER = 2
POLE_PAIRS = 1
PWM_FREQUENCY = 3
CURRENT_NORM_P = 114
CURRENT_NORM_I = 115
FLUX_OFFSET = 120
VELOCITY_DOWNSAMPLING = 135
POSITION_DOWNSAMPLING = 153
Y2_BRAKING = 0x00200000
MAX_TORQUE = 6
MAX_FLUX = 7
OUTPUT_VOLTAGE_LIMIT = 5
FIELD_WEAKENING_GAIN = 308
FIELD_WEAKENING_THRESHOLD = 310
STEPPER_VOLTAGE_MAX = 16383
Q4_20 = 1 << 20
FILTER_ENABLE = {"torque": 318, "velocity": 324}
FILTER_SETTINGS = {
    bank: {bank + "_filter_enabled": (enable, 0, 1),
           **{bank + "_filter_" + name: (enable + index, -(1 << 23), (1 << 23) - 1)
              for index, name in enumerate(("a1", "a2", "b0", "b1", "b2"), 1)}}
    for bank, enable in FILTER_ENABLE.items()
}
UINT32_MAX = (1 << 32) - 1
I2T_SETTINGS = {"i2t_short_time": (224, 1000, 60000), "i2t_short_limit": (225, 0, UINT32_MAX),
                "i2t_long_time": (227, 1000, 60000), "i2t_long_limit": (228, 0, UINT32_MAX)}
I2T_TIMES = (224, 227)
I2T_LIMITS = (225, 228)
LIVE_SETTINGS = {**FILTER_SETTINGS["torque"], **FILTER_SETTINGS["velocity"], **I2T_SETTINGS}
VELOCITY_SENSOR = 123
SPI_TRANSFER = 189
SPI_ANGLE = 192
SPI_DIRECTION = 195
SPI_FEEDBACK = 4
FOC_READOUT = {"pwm_hz": 3, "voltage_limit": 5, "max_torque_ma": 6, "max_flux_ma": 7,
               "separate_loops": 113, "velocity_divider": 135, "total_current_ma": 231,
               "i2t_short": 226, "i2t_long": 229, "bus_decivolts": 290,
               "chip_temperature_raw": 296, "voltage_x": 305, "voltage_y": 306, "voltage_q": 314}
STEP_DIVIDER = 205
STEP_ENABLE = 206
RAMP_POSITION = 70
GENERAL_STATUS = 289
GENERAL_ERROR_FLAGS = 299
POSITION_REGULATION = 0x00000008
DEVIATION_STOP = 0x00004000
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
FIELD_SETTINGS = {
    "field_weakening_gain": (FIELD_WEAKENING_GAIN, 1, 32767),
    "field_weakening_threshold": (FIELD_WEAKENING_THRESHOLD, 1, STEPPER_VOLTAGE_MAX),
    "field_weakening_flux_ma": (MAX_FLUX, 1, 65535),
}
FIELD_AXES = (FIELD_WEAKENING_GAIN, MAX_TORQUE, MAX_FLUX, FIELD_WEAKENING_THRESHOLD)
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


class InsufficientExcitation(DriverError):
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


def stepper_tuning_snapshot(tmcl, full_steps):
    if tmcl.get(MOTOR_TYPE) != TWO_PHASE_STEPPER:
        raise DriverError("Autotune requires TMC9660 two-phase stepper mode (AP0=2)")
    poles = tmcl.get(POLE_PAIRS)
    if full_steps % 4 or poles != full_steps // 4 or not 1 <= poles <= 127:
        raise DriverError("Set AP1 to the motor's full steps per revolution divided by four")
    if tmcl.get(GENERAL_STATUS) & Y2_BRAKING:
        raise DriverError("FOC2 requires Y2 for the second winding")
    # Parameter Mode pp. 41-42, 59-62, 67 and 76. Reuse the commissioned
    # gains only at the same normalization, feedback configuration and clocks.
    parameters = (PWM_FREQUENCY, 4, OUTPUT_VOLTAGE_LIMIT, MAX_TORQUE, MAX_FLUX,
                  12, 21, 90, 91, 93, 108, 113, CURRENT_NORM_P, CURRENT_NORM_I,
                  FLUX_OFFSET, 123, 129, 130, VELOCITY_DOWNSAMPLING, 148, 149,
                  POSITION_DOWNSAMPLING, STEP_DIVIDER, STEP_ENABLE,
                  FIELD_WEAKENING_GAIN, FIELD_WEAKENING_THRESHOLD, *I2T_TIMES, *I2T_LIMITS)
    values = {MOTOR_TYPE: TWO_PHASE_STEPPER, POLE_PAIRS: poles,
              **{ap: tmcl.get(ap) for ap in parameters}}
    pwm = values[PWM_FREQUENCY]
    velocity_div = values[VELOCITY_DOWNSAMPLING]
    position_div = values[POSITION_DOWNSAMPLING]
    if (not 10000 <= pwm <= 100000 or not 0 <= velocity_div <= 127
            or not 0 <= position_div <= 127 or values[CURRENT_NORM_P] not in (0, 1)
            or values[CURRENT_NORM_I] not in (0, 1)):
        raise DriverError("Check the commissioned FOC2 PWM and loop scaling")
    timing = {"pole_pairs": poles, "current_hz": pwm, "velocity_hz": pwm / (velocity_div + 1),
              "position_hz": pwm / (position_div + 1), "separate_flux": bool(values[113]),
              "current_norm_p": values[CURRENT_NORM_P], "current_norm_i": values[CURRENT_NORM_I]}
    return values, timing


class AS5047D:
    # RipFin One single-transfer settings, also used in read_as5047d.py.
    transfer_settings = {181: 500, 182: 2, 183: 2, 184: 0}
    decimal_counts = (2000, 1600, 1200, 800, 400, 200, 100, 32)
    binary_counts = (2048, 1024)
    continuous_settings = {**transfer_settings, 185: 0xffff, 190: 0x3fff, 191: 0}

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

    def sample_feedback(self, settle):
        # The drive still uses its commissioned ABN feedback during this check.
        tmcl = self.tmcl
        for ap, value in self.transfer_settings.items():
            checked_axis_write(tmcl, ap, value)
        if self.read(0x3ffc) & 0xf00 != 0x100:
            raise DriverError("Check the AS5047D magnet alignment and field strength")
        angle = self.read(0x3fff)
        self.start_feedback(0)
        settle()
        tracked = tmcl.get(SPI_ANGLE)
        if not 0 <= tracked < 16384 or abs(spi_angle_delta(angle, tracked)) > 8:
            raise DriverError("Continuous SPI angle does not match the checked AS5047D reading")
        return angle, tmcl.get(144), tmcl.get(100)

    def start_feedback(self, direction):
        checked_axis_write(self.tmcl, SPI_TRANSFER, 0)
        for ap, value in self.continuous_settings.items():
            checked_axis_write(self.tmcl, ap, value)
        # ADI requires an explicit direction write even when using the default.
        checked_axis_write(self.tmcl, SPI_DIRECTION, direction)
        checked_axis_write(self.tmcl, SPI_TRANSFER, 2)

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


def spi_angle_delta(before, after):
    return ((after - before + 8192) % 16384) - 8192


def spi_feedback_direction(first, second, counts_per_turn):
    angle = spi_angle_delta(first[0], second[0])
    position = position_delta(first[1], second[1])
    if not 64 <= abs(angle) <= 4096 or abs(position) < 8:
        raise DriverError("With motors disabled, move the selected motor by hand less than a quarter turn and check again")
    abi = position_delta(first[2], second[2])
    expected = abs(angle) * counts_per_turn / 16384
    if not counts_per_turn or abs(abs(abi) - expected) > max(4., .15 * expected):
        raise DriverError("SPI and ABN1 measured different travel. Check the encoder scale and turn the shaft a small amount.")
    return int((angle < 0) != (position < 0))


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


def gain_candidates(p, i, center=None, fraction=.15):
    if not 1 <= p <= 32767 or not 0 <= i <= 32767:
        raise DriverError("Establish working baseline PI gains before autotuning")
    initial = (p, i)
    center = center or initial
    results = [center]
    for axis, value in enumerate(center):
        low = max(1 if axis == 0 else 0, math.ceil(.75 * initial[axis]))
        high = min(32767, math.floor(1.25 * initial[axis]))
        for scale in (1. - fraction, 1. + fraction):
            adjusted = max(low, min(high, round(value * scale)))
            candidate = (adjusted, center[1]) if axis == 0 else (center[0], adjusted)
            if candidate not in results:
                results.append(candidate)
    return results


def gain_trace_errors(rows, start, end):
    measured = rows[start:end]
    if not 0 <= start < end <= len(rows) or len(measured) < 3:
        raise DriverError("RamDebug did not capture the complete XY motion")
    positions = [position_delta(measured[0][1], row[1]) for row in measured]
    if max(positions) - min(positions) < 8:
        raise DriverError("Encoder did not report motion during the XY pattern")
    return measured, max(positions) - min(positions)


def score_gain_trial(rows, start, end):
    measured, _ = gain_trace_errors(rows, start, end)
    return math.sqrt(math.fsum(row[0] ** 2 for row in measured) / len(measured))


def measure_gain_trace(rows, loop, current_limit):
    if loop == "torque":
        if len(rows) < 3 or max(row[0] for row in rows) - min(row[0] for row in rows) < .05 * current_limit:
            if any(row[3] > current_limit for row in rows):
                raise DriverError("Measured motor current exceeded the autotune current limit")
            raise InsufficientExcitation("Motion did not produce enough torque demand to tune the current loop")
        rows = [(target - actual, position, current) for target, actual, position, current in rows]
    measured, travel = gain_trace_errors(rows, 0, len(rows))
    errors = sorted(abs(row[0]) for row in measured)
    return {"rms": math.sqrt(math.fsum(value ** 2 for value in errors) / len(errors)),
            "p95": errors[math.ceil(.95 * len(errors)) - 1], "peak": errors[-1],
            "current": max(abs(row[2]) for row in measured), "travel": travel}


def measure_flux_capture(rows, rate, peak_ma, current_limit):
    if len(rows) < 20 or not math.isfinite(rate) or rate <= 0:
        raise InsufficientExcitation("Flux capture was incomplete")
    if max(abs(row[2]) for row in rows) > current_limit:
        raise DriverError("Measured winding current exceeded the autotune limit")
    start = next((i for i, row in enumerate(rows) if row[0] == peak_ma), len(rows))
    if start < 3 or len(rows) - start < 16 or any(row[0] for row in rows[:start]):
        raise InsufficientExcitation("Flux capture missed the commanded current step")
    before, after = rows[:start], rows[start:]
    if any(row[0] != peak_ma for row in after):
        raise InsufficientExcitation("Flux pulse ended before the capture completed")
    hold = before[0][3]
    jitter = max(abs(position_delta(hold, row[3])) for row in before)
    if any(abs(position_delta(hold, row[3])) > max(24, 4 * jitter) for row in after):
        raise DriverError("Motor moved during the stationary flux pulse")
    sign = 1 if peak_ma > 0 else -1
    amplitude = abs(peak_ma)
    offset = median(row[1] for row in before)
    response = [sign * (row[1] - offset) for row in after]
    tail = median(response[-max(4, len(response) // 8):])
    if not .75 * amplitude <= tail <= 1.25 * amplitude:
        raise InsufficientExcitation("Flux did not follow the bounded current step")
    errors = [abs(amplitude - value) for value in response]
    tolerance = max(5., .10 * amplitude)
    last_unsettled = max((i for i, value in enumerate(errors) if value > tolerance), default=-1)
    ordered = sorted(errors)
    return {"rms": math.sqrt(math.fsum(value ** 2 for value in errors) / len(errors)),
            "p95": ordered[math.ceil(.95 * len(errors)) - 1], "peak": ordered[-1],
            "current": max(abs(row[2]) for row in rows), "travel": amplitude,
            "overshoot_ma": max(0., max(response) - amplitude),
            "settling_ms": 1000. * (last_unsettled + 1) / rate,
            "settled": last_unsettled < len(response) - max(4, round(.005 * rate))}


def gain_trial_acceptable(candidate, baseline, current_limit):
    accepted = (candidate["current"] <= current_limit
                and .95 * baseline["travel"] <= candidate["travel"] <= 1.05 * baseline["travel"]
                and candidate["peak"] <= 1.10 * baseline["peak"])
    if "settled" in candidate:
        accepted = (accepted and candidate["settled"]
                    and candidate["overshoot_ma"] <= max(5., 1.10 * baseline["overshoot_ma"])
                    and candidate["settling_ms"] <= 1.10 * baseline["settling_ms"] + 2.)
    return accepted


def gain_trial_rank(reading):
    return reading["rms"] + .25 * (reading["p95"] + reading.get("overshoot_ma", 0.))


def settling_samples(capture, end):
    rate = capture["rate"]
    first = max(0, math.ceil((end - .4 - capture["started_at"]) * rate))
    last = math.floor((end - capture["started_at"]) * rate) + 1
    samples = [row[0] for row in capture["rows"][first:last]]
    if len(samples) < max(32, rate * .35):
        raise DriverError("The capture did not include the settling window")
    center = median(samples)
    return [value - center for value in samples]


def settling_resonance(capture, end):
    samples = settling_samples(capture, end)
    count, rate = len(samples), capture["rate"]
    if max(samples) - min(samples) < 8:
        return None
    windowed = [value * (.5 - .5 * math.cos(math.tau * n / (count - 1)))
                for n, value in enumerate(samples)]

    def power(bin_number):
        angle = math.tau * bin_number / count
        real = sum(value * math.cos(n * angle) for n, value in enumerate(windowed))
        imag = sum(value * math.sin(n * angle) for n, value in enumerate(windowed))
        return real ** 2 + imag ** 2

    high = math.floor(min(150., .35 * rate) * count / rate)
    powers = [0.] + [power(k) for k in range(1, high + 2)]
    peak = max(range(1, high + 1), key=powers.__getitem__)
    frequency = peak * rate / count
    if (frequency < 18. or peak == high or not powers[peak]
            or powers[peak] < .40 * sum(powers)):
        return None
    return frequency


def autotune_waveform(loop, capture, start, end):
    rate = capture["rate"]
    origin = capture["started_at"]
    first = max(0, math.ceil((start - origin) * rate - 1e-9))
    last_expected = math.floor((end - origin) * rate + 1e-9)
    rows = capture["rows"]
    last = min(last_expected, len(rows) - 1)
    # Keep the same sample grid as the recording downloads and preserve its newest point.
    stride = max(1, math.ceil((last_expected - first + 1) / 200))
    indices = list(range(first, last + 1, stride))
    if indices and indices[-1] != last:
        indices.append(last)
    points = []
    for index in indices:
        elapsed = round(origin + index / rate - start, 6)
        if loop == "torque":
            target, actual, _, total_current = rows[index]
            points.append((elapsed, target - actual, total_current, target, actual))
        elif loop == "flux":
            offset, actual, total_current, _ = rows[index]
            points.append((elapsed, offset - actual, total_current, offset, actual))
        else:
            error, _, total_current = rows[index]
            points.append((elapsed, error, total_current))
    return {"id": capture["id"], "loop": loop, "points": points}


def validate_filter(bank, settings):
    enable = FILTER_ENABLE[bank]
    limits = FILTER_SETTINGS[bank]
    if set(settings) != set(range(enable, enable + 6)) or any(
            type(settings[ap]) is not int or not lo <= settings[ap] <= hi
            for ap, lo, hi in limits.values()):
        raise DriverError("Expected one complete signed Q4.20 %s filter" % bank)
    a1, a2 = settings[enable + 1], settings[enable + 2]
    # ADI adds the stored feedback terms. Check the quantized poles of z² - a1*z - a2.
    if abs(a2) >= Q4_20 or Q4_20 - a2 <= abs(a1):
        raise DriverError("The quantized %s filter is unstable. Check frequency and Q." % bank)


def biquad_notch(sample_rate, frequency, quality, bank):
    if (not all(math.isfinite(value) for value in (sample_rate, frequency, quality))
            or not 0 < frequency < .5 * sample_rate or not .25 <= quality <= 100):
        raise DriverError("Set a notch below half the filter sample rate with Q from 0.25 to 100")
    omega = 2 * math.pi * frequency / sample_rate
    alpha = math.sin(omega) / (2 * quality)
    denominator = 1 + alpha
    a1 = round(Q4_20 * 2 * math.cos(omega) / denominator)
    a2 = round(Q4_20 * (alpha - 1) / denominator)
    b0 = round(Q4_20 / denominator)
    b1 = -a1
    # Preserve unity DC gain after fixed-point rounding.
    b2 = Q4_20 - a1 - a2 - b0 - b1
    enable = FILTER_ENABLE[bank]
    settings = dict(zip(range(enable, enable + 6), (1, a1, a2, b0, b1, b2)))
    validate_filter(bank, settings)
    return settings


def velocity_notch(sample_rate, frequency, quality):
    return biquad_notch(sample_rate, frequency, quality, "velocity")


def signed_bits(value, width):
    sign = 1 << (width - 1)
    return ((value + sign) % (sign * 2)) - sign


def i2t_divider(pwm_hz):
    return (pwm_hz + 24999) // 25000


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


def select_field_profile(rows):
    baseline = [row for row in rows if row["label"] == "baseline" and row["tracked"]]
    if not baseline:
        return None
    fastest = max(row["measured_speed"] for row in baseline)
    requested = max(row["requested_speed"] for row in baseline)
    flux_floor = min(min(row["flux_ma"] for row in baseline), 0) - 5
    return max((row for row in rows if row["label"] == "candidate" and row["tracked"]
                and row["measured_speed"] > fastest + max(1., .01 * fastest)
                and row["requested_speed"] > requested
                and row["flux_ma"] <= flux_floor),
               key=lambda row: (row["measured_speed"], -row["gain"], row["threshold"]), default=None)


def position_delta(before, after):
    return signed_bits(after - before, 32)


def identify_drive_response(rows, rate):
    if len(rows) < 40:
        return {}
    target_change = [after[0] - before[0] for before, after in zip(rows, rows[1:])]
    actual_change = [after[1] - before[1] for before, after in zip(rows, rows[1:])]
    model = {}
    max_lag = min(round(rate * .02), len(target_change) // 4)
    if max_lag and max(abs(value) for value in target_change) >= 10:
        count = len(target_change) - max_lag
        power = sum(value ** 2 for value in target_change[:count])
        if power:
            mismatches = [sum((target_change[i] - actual_change[i + lag]) ** 2 for i in range(count))
                          for lag in range(max_lag + 1)]
            lag = min(range(len(mismatches)), key=mismatches.__getitem__)
            if mismatches[lag] < .7 * power:
                model["current_delay_ms"] = 1000. * lag / rate

    span = max(2, round(rate * .008))
    if len(rows) < 6 * span:
        return model
    data = []
    dt = span / rate
    for index in range(span, len(rows) - span, span):
        before, row, after = rows[index - span], rows[index], rows[index + span]
        acceleration = (position_delta(row[2], after[2]) - position_delta(before[2], row[2])) / dt ** 2
        current = sum(sample[1] for sample in rows[index - span // 2:index + span // 2 + 1])
        data.append((acceleration, current / (2 * (span // 2) + 1)))
    accel_mean = sum(row[0] for row in data) / len(data)
    current_mean = sum(row[1] for row in data) / len(data)
    accel_power = sum((accel - accel_mean) ** 2 for accel, _ in data)
    current_power = sum((current - current_mean) ** 2 for _, current in data)
    if accel_power and current_power >= 25 * len(data):
        covariance = sum((accel - accel_mean) * (current - current_mean) for accel, current in data)
        fit = covariance ** 2 / (accel_power * current_power)
        if covariance > 0 and fit >= .45:
            slope = covariance / accel_power
            model.update(load_fit=min(fit, 1.), current_per_acceleration=slope,
                         modeled_current_ma=slope * math.sqrt(accel_power / len(data)))
    return model


def model_gain_seed(loop, gains, model):
    if loop == "torque" and (model.get("current_delay_ms") or 0) >= 2.:
        p_factor, i_factor = 1.10, .92
    elif loop == "velocity" and model.get("load_fit", 0) >= .45:
        weight = model["load_fit"] * min(1., model["modeled_current_ma"] / 250.)
        p_factor, i_factor = 1. + .12 * weight, 1. - .10 * weight
    else:
        return gains
    p, i = gains
    return (min(32767, max(p, round(p * p_factor))),
            max(math.ceil(.75 * i), round(i * i_factor)))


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
    def __init__(self, loop, parent=None):
        self.id = uuid4().hex
        self.loop = loop
        self.parent = parent
        self.state = "running"
        self.results = []
        self.recommended = None
        self.total = 0
        self.cancel = False
        self.error = ""
        self.stages = []
        self.settings = {}
        self.original_settings = {}
        self.verification = None
        self.waveform = None
        self.model = {}
        self.checks = {}
        self.filters = {}
        self.original_filters = {}
        self.field = None
        self.field_settings = {}
        self.motion = None
        self.progress = None
        self.conditions = {}
        self.control_timing = {}

    def record_waveform(self, waveform):
        if self.parent is not None:
            self.parent.record_waveform(waveform)
        else:
            self.waveform = waveform

    @property
    def cancelled(self):
        return self.cancel or (self.parent is not None and self.parent.cancelled)

    def status(self):
        return {"id": self.id, "loop": self.loop, "state": self.state,
                "results": list(self.results), "recommended": self.recommended,
                "total": self.total, "error": self.error,
                "stages": [stage.status() for stage in self.stages],
                "settings": dict(self.settings), "verification": self.verification,
                "waveform": self.waveform, "model": self.model,
                "checks": dict(self.checks), "filters": dict(self.filters),
                "field": self.field, "field_settings": dict(self.field_settings),
                "control_timing": dict(self.control_timing),
                "progress": self.motion.progress if self.motion else self.progress}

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
    started_at: float = 0.
    arm_uncertainty: float = 0.

    def metadata(self):
        return {"id": self.id, "frames": self.captured or self.frames,
                "rate": self.rate, "pretrigger": self.pretrigger,
                "started_at": self.started_at, "arm_uncertainty": self.arm_uncertainty}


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

    def start(self, settings, lease=RAMDEBUG_LEASE):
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
                before_arm = self.reactor.monotonic()
                self.command(7, threshold if edge else 0, bank=edge)
                after_arm = self.reactor.monotonic()
            except DriverError:
                try:
                    self.command(0)
                except DriverError:
                    pass
                raise
            self.active = Capture(uuid4().hex, tuple(channels), frames, clock / (prescaler + 1),
                                  pretrigger, after_arm + lease,
                                  started_at=(before_arm + after_arm) * .5,
                                  arm_uncertainty=(after_arm - before_arm) * .5)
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
        spec = (GAINS.get(name) or ENCODER.get(name) or STEP_RESPONSE.get(name)
                or LIVE_SETTINGS.get(name) or FIELD_SETTINGS.get(name))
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
        field = self._configured_parameters(FIELD_SETTINGS)
        if field:
            if len(field) != len(FIELD_SETTINGS) or "run_current" not in self.settings:
                raise DriverError("Field weakening requires all three field settings and run_current")
            _, field[MAX_TORQUE] = self._encode_setting("run_current", self.settings["run_current"])
            self.validate_field(field)
            self._write_and_check(FIELD_WEAKENING_GAIN, 0)
        for name in (*ENCODER, "run_current", *GAINS, *STEP_RESPONSE):
            if name in self.settings:
                if name in FLUX_GAINS and self.tmcl.get(113) != 1:
                    continue
                parameter, encoded = self._encode_setting(name, self.settings[name])
                if name in ENCODER:
                    if self.tmcl.get(parameter) == encoded:
                        continue
                    require_system_off(self.tmcl)
                self._write_and_check(parameter, encoded)
        for bank, keys in FILTER_SETTINGS.items():
            filter_config = self._configured_parameters(keys)
            if filter_config:
                original = self.read_filter(bank)
                self._program_filter(bank, original, {**original, **filter_config})
        i2t = self._configured_parameters(I2T_SETTINGS)
        if i2t:
            original = self.read_i2t()
            self._apply_i2t(original, {**original, **i2t}, force=True)
        if field:
            self.program_field(field)
        self._write_and_check(STEP_ENABLE, 1)
        self.pending.clear()
        self.initialized = True

    def require_ready(self):
        if not self.initialized:
            raise DriverError("TMC9660 needs INIT_TMC")
        if self.tmcl.get(STEP_ENABLE) != 1:
            self.initialized = False
            raise DriverError("TMC9660 lost STEP/DIR initialization")

    def _configured_parameters(self, keys):
        return {ap: self.settings[name] for name, (ap, _, _) in keys.items() if name in self.settings}

    def validate_field(self, values):
        voltage = min(self.tmcl.get(OUTPUT_VOLTAGE_LIMIT), STEPPER_VOLTAGE_MAX)
        if not 0 < values[FIELD_WEAKENING_THRESHOLD] < voltage:
            raise DriverError("Field weakening threshold must be below the motor voltage limit")
        self._check_field_current(values[MAX_TORQUE], values[MAX_FLUX])

    def _check_field_current(self, torque, flux):
        ceiling = math.floor(self.max_run_current * CURRENT_SCALE) if self.max_run_current else 0
        if torque <= 0 or flux <= 0 or torque ** 2 + flux ** 2 > ceiling ** 2:
            raise DriverError("Torque and flux current exceed the commissioned combined current limit")

    def _check_live_field_current(self, torque):
        if self.tmcl.get(FIELD_WEAKENING_GAIN):
            self._check_field_current(torque, self.tmcl.get(MAX_FLUX))

    def program_field(self, values):
        # Disable the integrator before changing either current limit or the threshold.
        if self.tmcl.get(FIELD_WEAKENING_GAIN):
            self._write_and_check(FIELD_WEAKENING_GAIN, 0)
        for ap in (MAX_TORQUE, MAX_FLUX, FIELD_WEAKENING_THRESHOLD):
            if self.tmcl.get(ap) != values[ap]:
                self._write_and_check(ap, values[ap])
        if values[FIELD_WEAKENING_GAIN]:
            self._write_and_check(FIELD_WEAKENING_GAIN, values[FIELD_WEAKENING_GAIN])

    def read_filter(self, bank):
        enable = FILTER_ENABLE[bank]
        return {enable: self.tmcl.get(enable),
                **{ap: signed_bits(self.tmcl.get(ap), 24) for ap in range(enable + 1, enable + 6)}}

    def _program_filter(self, bank, original, values):
        enable = FILTER_ENABLE[bank]
        validate_filter(bank, values)
        if original == values:
            return

        def write_coefficients(coefficients, current):
            self._write_and_check(enable, 0)
            for ap in range(enable + 1, enable + 6):
                if current[ap] == coefficients[ap]:
                    continue
                self.tmcl.set(ap, coefficients[ap])
                if signed_bits(self.tmcl.get(ap), 24) != coefficients[ap]:
                    raise DriverError("AP%d did not read back the requested filter coefficient" % ap)
            if coefficients[enable]:
                self._write_and_check(enable, 1)

        try:
            write_coefficients(values, original)
        except DriverError as error:
            try:
                write_coefficients(original, self.read_filter(bank))
            except DriverError as restore_error:
                self.initialized = False
                raise DriverError("Could not restore the original %s filter: %s" % (bank, restore_error)) from error
            raise

    def apply_filter(self, bank, values):
        self.require_ready()
        original = self.read_filter(bank)
        self._program_filter(bank, original, values)
        self._stage_parameters(FILTER_SETTINGS[bank], original, values)
        return original

    def read_i2t(self):
        return {ap: self.tmcl.get(ap) & UINT32_MAX for ap, _, _ in I2T_SETTINGS.values()}

    def _apply_i2t(self, original, values, force=False):
        if set(values) != set(original) or any(
                type(values[ap]) is not int or not lo <= values[ap] <= hi
                for ap, lo, hi in I2T_SETTINGS.values()):
            raise DriverError("Enter both I²t window times (1000–60000) and unsigned 32-bit limits")
        if values[I2T_TIMES[0]] > values[I2T_TIMES[1]]:
            raise DriverError("Set the short I²t window no longer than the long window")
        if any(values[ap] < UINT32_MAX for ap in I2T_LIMITS):
            divider = i2t_divider(self.tmcl.get(3))
            peak = max(math.hypot(self.tmcl.get(MAX_TORQUE), self.tmcl.get(MAX_FLUX)), self.tmcl.get(231))
            # ADI erratum 2. Leave room for measured current to overshoot the target cap.
            maximum_time = max(values[ap] for ap in I2T_TIMES) * divider
            if not divider or peak <= 0:
                raise DriverError("Commission PWM and peak current before setting I²t limits")
            if math.ceil(1.1 * peak) ** 2 * maximum_time > UINT32_MAX * 100:
                raise DriverError("I²t accumulator may overflow at this current. Use shorter windows.")
        if not force and original == values:
            return

        def write_windows(windows):
            for ap in I2T_LIMITS:
                self._write_and_check(ap, -1)
            for ap in I2T_TIMES * 2:
                self._write_and_check(ap, windows[ap])
            for ap in I2T_LIMITS:
                self._write_and_check(ap, signed_bits(windows[ap], 32))

        try:
            write_windows(values)
        except DriverError as error:
            try:
                write_windows(original)
            except DriverError as restore_error:
                self.initialized = False
                raise DriverError("Could not restore the original I²t windows: %s" % restore_error) from error
            raise

    def apply_i2t(self, values):
        self.require_ready()
        original = self.read_i2t()
        self._apply_i2t(original, values)
        self._stage_parameters(I2T_SETTINGS, original, values)
        return original

    def _stage_parameters(self, keys, original, values):
        for name, (ap, _, _) in keys.items():
            self.settings.setdefault(name, original[ap])
            if self.settings[name] != values[ap] or original[ap] != values[ap]:
                self.pending[name] = values[ap]

    def read_setting(self, name):
        if name == "run_current":
            return self.tmcl.get(MAX_TORQUE) / CURRENT_SCALE
        spec = GAINS.get(name) or STEP_RESPONSE.get(name)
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
        if name == "run_current":
            self._check_live_field_current(encoded)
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
        allowed = (*setup, *ENCODER, *GAINS, *STEP_RESPONSE, "run_current")
        if (not isinstance(values, dict) or not values
                or any(name not in allowed or type(value) not in (int, float)
                       or (name != "run_current" and type(value) is not int)
                       for name, value in values.items())):
            raise DriverError("Select supported numeric TMC9660 profile settings")
        ordered = (name for name in (*setup, "separate_torque_flux", *ENCODER, *STEP_RESPONSE,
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
        if "run_current" in values:
            self._check_live_field_current(commands[-1][2])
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


class MotionTest:
    def __init__(self, mode, settings, parent=None):
        self.id = uuid4().hex
        self.mode = mode
        self.settings = settings
        self.state = "running"
        self.progress = "Checking printer and encoders"
        self.cancel = False
        self.parent = parent
        self.error = None
        self.result = {}

    @property
    def cancelled(self):
        return self.cancel or (self.parent is not None and self.parent.cancelled)

    def status(self):
        return {"id": self.id, "mode": self.mode, "state": self.state,
                "progress": self.progress, "error": self.error, "result": self.result}


class MotionTests:
    def __init__(self, driver, kinematics):
        self.driver = driver
        self.printer = driver.printer
        self.reactor = self.printer.get_reactor()
        self.kinematics = kinematics
        self.test = None

    def _axes(self):
        return [self.printer.lookup_object("tmc9660 " + name, None)
                for name in ("stepper_x", "stepper_y")]

    def _check(self, test, drivers):
        if test.cancelled:
            raise DriverError("Motion test cancelled")
        if self.printer.is_shutdown() or any(driver.faulted for driver in drivers):
            raise DriverError("Drive fault or Klipper shutdown during motion test")

    def _check_winding_headroom(self, test, drivers):
        owner = getattr(test, "parent", None) or test
        if not getattr(owner, "conditions", None):
            return
        for limit_ap in I2T_LIMITS:
            limit = owner.conditions[limit_ap] & UINT32_MAX
            if limit == UINT32_MAX:
                continue
            for driver in drivers:
                winding_sum = driver.tuning.tmcl.get(limit_ap + 1) & UINT32_MAX
                if 10 * winding_sum >= 9 * limit:
                    raise DriverError("Motor winding load is near the I²t limit. Let the motor cool before retrying.")

    def _field_limits(self, tmcl):
        values = {ap: tmcl.get(ap) for ap in (OUTPUT_VOLTAGE_LIMIT, MAX_TORQUE, MAX_FLUX,
                                             FIELD_WEAKENING_GAIN, FIELD_WEAKENING_THRESHOLD)}
        budget = values[MAX_TORQUE]
        configured = self.driver.tuning.max_run_current
        if configured is not None:
            budget = min(budget, math.floor(configured * CURRENT_SCALE))
        return values, budget

    def handle(self, action, request):
        if action == "motion_status":
            return self.test.status() if self.test else {"state": "idle"}
        if action == "motion_cancel":
            if self.test and self.test.id == request.get_str("id"):
                self.test.cancel = True
            return {}
        if self.kinematics != "corexy" or self.driver.stepper_name not in ("stepper_x", "stepper_y"):
            raise DriverError("Select a RipFin One on a CoreXY X or Y motor")
        tmcl = self.driver.tuning.tmcl
        if action == "motion_settings":
            field, budget = self._field_limits(tmcl)
            return {"voltage_limit": min(field[OUTPUT_VOLTAGE_LIMIT], STEPPER_VOLTAGE_MAX),
                    "current_limit_ma": budget, "flux_limit_ma": field[MAX_FLUX],
                    "field_gain": field[FIELD_WEAKENING_GAIN],
                    "field_threshold": field[FIELD_WEAKENING_THRESHOLD],
                    "step": {name: tmcl.get(spec[0]) for name, spec in STEP_RESPONSE.items()},
                    "paired": all(self._axes())}
        if action == "motion_apply_step":
            return self._apply_step(request)
        if action != "motion_start":
            raise DriverError("Unknown motion test action")
        if any(axis and getattr(axis, "trials", None) and axis.trials.state == "running"
               for axis in self._axes()):
            raise DriverError("Finish autotune before starting another motion test")
        if any(axis and axis.motion_tests.test and axis.motion_tests.test.state == "running"
               for axis in self._axes()):
            raise DriverError("A RipFin One motion test is already running")
        mode = request.get_str("mode")
        if mode not in ("field", "step", "corexy", "drag"):
            raise DriverError("Select a supported motion test")
        settings = request.get("settings", {})
        if not isinstance(settings, dict):
            raise DriverError("Expected motion test settings")
        test = self.test = MotionTest(mode, dict(settings))
        self.reactor.register_callback(lambda eventtime: self._run(test, request))
        return test.status()

    @staticmethod
    def _number(settings, name, minimum, maximum):
        value = settings.get(name)
        if type(value) not in (int, float) or not math.isfinite(value) or not minimum <= value <= maximum:
            raise DriverError("Enter %s from %g to %g" % (name.replace("_", " "), minimum, maximum))
        return value

    @staticmethod
    def _step_candidate(settings):
        if not isinstance(settings, dict):
            raise DriverError("Expected STEP/DIR test settings")
        return {name: RamDebug._integer(settings.get(name), lo, hi, name.replace("_", " "))
                for name, (_, lo, hi) in STEP_RESPONSE.items()}

    def _apply_step(self, request):
        test = self.test
        if (not test or test.id != request.get_str("id") or test.state != "complete"
                or test.mode != "step" or not test.result.get("candidate_tracked")):
            raise DriverError("Complete a successful STEP/DIR comparison before applying its settings")
        with self.printer.lookup_object("gcode").get_mutex():
            self.driver._wait_idle(request)
            self._check(test, [self.driver])
            tmcl = self.driver.tuning.tmcl
            if any(tmcl.get(spec[0]) != test.result["original"][name]
                   for name, spec in STEP_RESPONSE.items()):
                raise DriverError("STEP/DIR settings changed since the test. Run a fresh comparison.")
            try:
                applied = self.driver.tuning.apply_profile(test.result["candidate"])
            except DriverError:
                if not self.driver.tuning.initialized:
                    self.printer.invoke_shutdown("RipFin One STEP/DIR settings could not be restored")
                raise
            self.driver.status.update(applied)
            return {"settings": applied}

    def _run(self, test, request):
        try:
            with self.printer.lookup_object("gcode").get_mutex():
                self._run_locked(test, request)
            test.state = "cancelled" if test.cancelled else "complete"
        except (DriverError, request.error, self.printer.command_error) as exc:
            test.state = "cancelled" if test.cancelled and not self.printer.is_shutdown() else "failed"
            test.error = str(exc)
        except Exception:
            logging.exception("TMC9660 motion test failed")
            test.state = "failed"
            test.error = "Motion test failed. Check klippy.log."

    def _run_locked(self, test, request):
        self.driver._wait_idle(request)
        drivers = self._axes() if test.mode in ("corexy", "drag") else [self.driver]
        if not all(drivers):
            raise DriverError("Configure both CoreXY motor UARTs first")
        self._check(test, drivers)
        for driver in drivers:
            driver.tuning.require_ready()
            tmcl = driver.tuning.tmcl
            if tmcl.get(4) != 5 or tmcl.get(93) != 3:
                raise DriverError("Complete ABN alignment on each selected drive before testing")
        toolhead = self.printer.lookup_object("toolhead")
        status = toolhead.get_status(self.reactor.monotonic())
        if not {"x", "y"}.issubset(status["homed_axes"]):
            raise DriverError("Home X and Y before running a motion test")
        size = self._number(test.settings, "size", 1, 1000)
        speed = self._number(test.settings, "speed", 1, status["max_velocity"])
        center = tuple(toolhead.get_position()[:2])
        pattern = xy_test_pattern(center, size, status["axis_minimum"], status["axis_maximum"])
        lower, upper = pattern[0], pattern[1]
        slow = min(20., speed)
        if test.mode in ("field", "step"):
            trial = self._comparison_settings(test, speed, status["max_velocity"])
        elif test.mode == "drag":
            row_count = RamDebug._integer(test.settings.get("rows"), 2, 8, "Drag rows")
            columns = RamDebug._integer(test.settings.get("columns"), 2, 12, "Drag columns")
        test.progress = "Measuring encoder scale with a slow X move"
        references, scales = self._calibrate(test, drivers, toolhead, lower, upper, slow)
        accel = status["max_accel"]
        if test.mode in ("field", "step"):
            ends = (lower, upper) if self.driver.stepper_name == "stepper_x" else (pattern[2], pattern[3])
            self._compare(test, drivers, toolhead, ends, slow, accel, scales[0], trial)
        elif test.mode == "corexy":
            test.progress = "Recording target and encoder position on both drives"
            captures, start, end = self._record(test, drivers, toolhead, pattern[1:], speed, accel, [70, 144, 105])
            trace = corexy_trace(*captures, references, scales, lower, start, end)
            if len(trace) < 3:
                raise DriverError("The CoreXY captures did not overlap during motion")
            test.result = {"trace": trace,
                           "peak_error": max(math.hypot(row[3] - row[1], row[4] - row[2]) for row in trace),
                           "timing_ms": self._timing_ms(captures)}
        else:
            self._map_drag(test, drivers, toolhead, lower, upper, slow, speed, accel,
                           references, scales, row_count, columns)
        self._check(test, drivers)
        if test.mode != "corexy":
            self.driver._move_pattern(toolhead, [center], slow)

    def _calibrate(self, test, drivers, toolhead, lower, upper, speed):
        self.driver._move_pattern(toolhead, [lower], speed)
        self._check(test, drivers)
        devices = [driver.tuning.tmcl for driver in drivers]
        initial = [(device.get(70), device.get(144)) for device in devices]
        self.driver._move_pattern(toolhead, [(upper[0], lower[1])], speed)
        self._check(test, drivers)
        scales = []
        for device, (target, actual) in zip(devices, initial):
            ramp_delta = position_delta(target, device.get(70))
            actual_delta = position_delta(actual, device.get(144))
            if abs(ramp_delta) < 8 or not .9 <= actual_delta / ramp_delta <= 1.1:
                raise DriverError("Encoder travel did not match the slow X calibration move")
            scales.append((upper[0] - lower[0]) / ramp_delta)
        self.driver._move_pattern(toolhead, [lower], speed)
        self._check(test, drivers)
        references = [device.get(70) for device in devices]
        return references, scales

    @staticmethod
    def _timing_ms(captures):
        # Includes UART arming uncertainty and the next sample on each drive.
        return 1000. * sum(capture["arm_uncertainty"] + 1. / capture["rate"] for capture in captures)

    def _record(self, test, drivers, toolhead, points, speed, accel, channels, settle=0.,
                maximum_rate=100, on_samples=None):
        locations = [toolhead.get_position()[:2], *points]
        duration = 1.5 + settle + sum(math.dist(a, b) / speed + 2. * speed / accel
                                      for a, b in zip(locations, locations[1:]))
        capacity = RAMDEBUG_SLOTS // len(channels)
        rate = min(maximum_rate, math.floor((capacity - 1) / duration))
        if rate < 10:
            raise DriverError("Move is too long for the capture. Use a smaller box or a higher test speed.")
        captures = []
        try:
            self._check(test, drivers)
            self._check_winding_headroom(test, drivers)
            for driver in drivers:
                self._check(test, drivers)
                metadata = driver.ramdebug.start({"channels": channels, "rate": rate,
                                                 "frames": math.ceil(duration * rate)},
                                                 lease=duration + RAMDEBUG_LEASE)
                captures.append({**metadata, "rows": []})
            start = self.reactor.monotonic()
            self.driver._move_pattern(toolhead, points, speed)
            if settle:
                self.reactor.pause(self.reactor.monotonic() + settle)
            end = self.reactor.monotonic()
            self._check(test, drivers)
            self._check_winding_headroom(test, drivers)
            for driver, capture in zip(drivers, captures):
                deadline = capture["started_at"] + capture["frames"] / capture["rate"] + 2.
                while True:
                    self._check(test, drivers)
                    part = driver.ramdebug.fetch(capture["id"], len(capture["rows"]))
                    capture["rows"].extend(part["rows"])
                    if on_samples is not None and part["rows"]:
                        capture.update(rate=part["rate"])
                        on_samples(capture, start, end)
                    if part["state"] == "complete":
                        capture.update(rate=part["rate"])
                        break
                    if part["state"] != "downloading":
                        now = self.reactor.monotonic()
                        if now >= deadline:
                            raise DriverError("The drive did not finish recording the test")
                        self.reactor.pause(now + .05)
                if capture["started_at"] + (len(capture["rows"]) - 1) / capture["rate"] < end:
                    raise DriverError("The capture ended before the move did. Reduce the test distance.")
            return captures, start, end
        finally:
            for driver, capture in zip(drivers, captures):
                try:
                    driver.ramdebug.cancel(capture["id"])
                except DriverError:
                    logging.warning("Could not clear the TMC9660 motion capture on %s", driver.section)

    def _comparison_settings(self, test, speed, max_speed):
        tmcl = self.driver.tuning.tmcl
        tolerance = self._number(test.settings, "tolerance", .001, 10.)
        if test.mode == "step":
            candidate = self._step_candidate(test.settings.get("step", {}))
            original = {name: tmcl.get(spec[0]) for name, spec in STEP_RESPONSE.items()}
            if candidate == original:
                raise DriverError("Change at least one STEP/DIR setting for the comparison")
            test.result.update(original=original, candidate=candidate, runs=[])
            profiles = [{spec[0]: values[name] for name, spec in STEP_RESPONSE.items()}
                        for values in (original, candidate)]
            return profiles, profiles[0], [speed], tolerance, None
        original, budget = self._field_limits(tmcl)
        high = self._number(test.settings, "end_speed", speed, max_speed)
        steps = RamDebug._integer(test.settings.get("steps"), 2, 8, "Speed steps")
        flux = RamDebug._integer(test.settings.get("flux"), 1, 65535, "Flux cap")
        voltage = min(original[OUTPUT_VOLTAGE_LIMIT], STEPPER_VOLTAGE_MAX)
        if test.settings.get("auto") is True:
            near, early = int(.98 * voltage), int(.94 * voltage)
            baseline, gentle = field_weakening_profiles(original, 1, near, flux, budget)
            _, earlier = field_weakening_profiles(original, 1, early, flux, budget)
            _, stronger = field_weakening_profiles(original, 4, early, flux, budget)
            profiles = (baseline, gentle, earlier, stronger)
        else:
            gain = RamDebug._integer(test.settings.get("gain"), 1, 32767, "Field weakening gain")
            threshold = RamDebug._integer(test.settings.get("threshold"), 1, STEPPER_VOLTAGE_MAX, "Voltage threshold")
            profiles = field_weakening_profiles(original, gain, threshold, flux, budget)
        speeds = [speed + index * (high - speed) / (steps - 1) for index in range(steps)] if high > speed else [speed]
        test.result.update(runs=[], current_limit_ma=budget, voltage_limit=voltage)
        return profiles, {ap: original[ap] for ap in profiles[0]}, speeds, tolerance, budget

    def _compare(self, test, drivers, toolhead, ends, slow, accel, scale, trial):
        profiles, original, speeds, tolerance, budget = trial
        tmcl = self.driver.tuning.tmcl
        with_field = test.mode == "field"
        runs = test.result["runs"]
        settle = .2
        if not with_field:
            timeout = STEP_RESPONSE["step_timeout_ms"][0]
            extrapolation = STEP_RESPONSE["step_extrapolation"][0]
            settle += max(profile[timeout] if profile[extrapolation] else 0 for profile in profiles) / 1000.

        def program_profile(index):
            self._check(test, drivers)
            profile = profiles[index]
            if with_field:
                checked_axis_write(tmcl, FIELD_WEAKENING_GAIN, 0)
            for ap, value in profile.items():
                if ap != FIELD_WEAKENING_GAIN and tmcl.get(ap) != value:
                    checked_axis_write(tmcl, ap, value)
            if with_field and index:
                checked_axis_write(tmcl, FIELD_WEAKENING_GAIN, profile[FIELD_WEAKENING_GAIN])

        def measure(index, speed, progress, phase="sweep", reverse=False):
            self._check(test, drivers)
            test.progress = "%s at %.1f mm/s" % (progress, speed)
            first, last = ends[::-1] if reverse else ends
            self.driver._move_pattern(toolhead, [first], slow)
            self._check(test, drivers)
            points = [last] if with_field else [last, first]

            def publish(capture, start, end):
                rows = [(position_delta(target, actual), actual, current)
                        for target, actual, _, current in capture["rows"]]
                test.parent.record_waveform(autotune_waveform(
                    "position", {**capture, "rows": rows}, start, end))

            captures, start, end = self._record(test, drivers, toolhead, points, speed, accel,
                                                [70, 144, 107, 231], settle=settle,
                                                on_samples=publish if test.parent else None)
            score = axis_motion_score(captures[0], scale / math.sqrt(2.), start, end, speed, tolerance)
            row = {**score, "label": "candidate" if index else "baseline", "requested_speed": speed}
            if with_field:
                profile = profiles[index]
                row.update(gain=profile[FIELD_WEAKENING_GAIN], threshold=profile[FIELD_WEAKENING_THRESHOLD],
                           flux_cap=profile[MAX_FLUX], phase=phase)
            runs.append(row)
            if with_field and score["peak_current_ma"] > budget:
                raise DriverError("Measured motor current exceeded the commissioned test budget")
            return row

        def confirm_field():
            baseline = [row for row in runs if row["label"] == "baseline"]
            if not any(row["tracked"] for row in baseline):
                return None, "baseline_untracked"
            if all(row["tracked"] for row in baseline):
                return None, "range_limited"
            winner = select_field_profile(runs)
            if winner is None:
                return None, "no_gain"

            # Revisit the first failed baseline pass to stay within its tested envelope.
            limit = next(row for row in baseline if not row["tracked"])
            program_profile(0)
            recheck = measure(0, limit["requested_speed"], "Rechecking baseline", "recheck")
            if recheck["tracked"]:
                return None, "baseline_changed"
            if recheck["measured_speed"] is None:
                return None, "recheck_missing_cruise"

            index = next(index for index, profile in enumerate(profiles)
                         if (profile[FIELD_WEAKENING_GAIN], profile[FIELD_WEAKENING_THRESHOLD])
                         == (winner["gain"], winner["threshold"]))
            program_profile(index)
            repeat = measure(index, winner["requested_speed"], "Rechecking fastest candidate", "recheck")
            if select_field_profile([*baseline, repeat]) is None:
                return None, "candidate_changed"
            checks = [winner, repeat]
            if test.parent:
                reverse = measure(index, winner["requested_speed"], "Checking reverse travel", "recheck", True)
                if select_field_profile([*baseline, reverse]) is None:
                    return None, "candidate_changed"
                checks.append(reverse)
            confirmed = {**repeat, "measured_speed": min(row["measured_speed"] for row in checks),
                         "flux_ma": max(row["flux_ma"] for row in checks),
                         "peak_error": max(row["peak_error"] for row in checks),
                         "peak_current_ma": max(row["peak_current_ma"] for row in checks)}
            return confirmed, "confirmed"

        try:
            for index in range(len(profiles)):
                program_profile(index)
                label = "Candidate %d/%d" % (index, len(profiles) - 1) if index else "Baseline"
                for number, speed in enumerate(speeds, 1):
                    progress = "%s · pass %d/%d" % (label, number, len(speeds))
                    if not measure(index, speed, progress)["tracked"]:
                        break
            if with_field:
                recommendation, verification = confirm_field()
        finally:
            try:
                # Restore the original gain last, after the original current limits.
                if with_field:
                    try:
                        checked_axis_write(tmcl, FIELD_WEAKENING_GAIN, 0)
                    except DriverError:
                        logging.warning("Field weakening did not acknowledge disable; restoring original settings")
                restore_settings(tmcl, original, original)
            except DriverError as exc:
                self.driver.tuning.initialized = False
                self.printer.invoke_shutdown("RipFin One motion test could not restore the drive settings")
                raise DriverError("Could not restore the original drive settings: %s" % exc) from exc
        if with_field:
            test.result["baseline_best"] = max((row["requested_speed"] for row in runs
                                                if row["label"] == "baseline" and row["tracked"]), default=None)
            test.result["candidate_best"] = recommendation["requested_speed"] if recommendation else None
            test.result["field_recommended"] = recommendation
            test.result["field_verification"] = verification
        else:
            test.result["candidate_tracked"] = any(row["label"] == "candidate" and row["tracked"] for row in runs)

    def _map_drag(self, test, drivers, toolhead, lower, upper, slow, speed, accel,
                  references, scales, rows, columns):
        cells = []
        test.result = {"cells": cells, "rows": rows, "columns": columns}
        for index in range(rows):
            self._check(test, drivers)
            test.progress = "Measuring drag in both directions on row %d/%d" % (index + 1, rows)
            y = lower[1] + index * (upper[1] - lower[1]) / (rows - 1)
            self.driver._move_pattern(toolhead, [(lower[0], y)], slow)
            passes = []
            for x in (upper[0], lower[0]):
                captures, start, end = self._record(test, drivers, toolhead, [(x, y)], speed, accel, [70, 144, 105])
                passes.append(corexy_trace(*captures, references, scales, lower, start, end))
            cells.extend({**cell, "row": index} for cell in drag_cells(
                *passes, lower[0], upper[0], y, speed, columns))
        if not cells:
            raise DriverError("No cells had steady motion in both directions. Use a longer or slower pass.")


class StepDirSync:
    def __init__(self, reactor, tmcl, units_per_step):
        self.reactor = reactor
        self.tmcl = tmcl
        self.units_per_step = units_per_step
        self.clear()

    def clear(self):
        self.reference = None
        self.last_result = None
        self.pending_mismatch = None
        self.next_check = -math.inf

    def set_reference(self, sample):
        self.clear()
        self.reference = sample

    def status(self):
        return {"referenced": self.reference is not None,
                "units_per_step": self.units_per_step, **(self.last_result or {})}

    def sample(self, toolhead, stepper, wait=False):
        now = self.reactor.monotonic()
        finish, clock, empty = toolhead.check_busy(now)
        if not empty or clock < finish:
            return None
        # The drive can extrapolate past the last pulse until its timeout.
        delay = .05 + (self.tmcl.get(208) / 1000. if self.tmcl.get(207) else 0.)
        if clock < finish + delay:
            if not wait:
                return None
            self.reactor.pause(now + finish + delay - clock + .01)
        target = self.tmcl.get(RAMP_POSITION)
        now = self.reactor.monotonic()
        new_finish, new_clock, empty = toolhead.check_busy(now)
        if not empty or new_finish != finish or new_clock < new_finish + delay:
            return None
        steps = stepper.get_past_mcu_position(stepper.get_mcu().estimated_print_time(now))
        return steps, target

    def compare(self, sample):
        steps = sample[0] - self.reference[0]
        travel = position_delta(self.reference[1], sample[1])
        result = {"steps": steps, "drive_units": travel}
        if self.units_per_step is not None:
            expected = steps * self.units_per_step
            error = travel - expected
            # Allow integer position rounding without ignoring a whole STEP pulse.
            tolerance = max(1., .25 * abs(self.units_per_step))
            result.update(expected_units=expected, error_units=error, matched=abs(error) <= tolerance)
        self.last_result = result
        return result

    def poll(self, toolhead, stepper, eventtime):
        reference = self.reference
        if self.units_per_step is None or reference is None or eventtime < self.next_check:
            return None
        self.next_check = eventtime + .25
        sample = self.sample(toolhead, stepper)
        if self.reference is not reference:
            return None
        if sample is None:
            self.pending_mismatch = None
            return None
        result = self.compare(sample)
        if result["matched"]:
            self.pending_mismatch = None
            return None
        confirmed = self.pending_mismatch == sample
        self.pending_mismatch = sample
        return result if confirmed else None


class DriveFaultMonitor:
    # ADI Parameter Mode, GENERAL_ERROR_FLAGS. Warnings and recovered retries
    # stay available in the raw register without interrupting the print.
    CRITICAL_FLAGS = {
        0x00000020: "Hall encoder feedback error",
        0x00000200: "drive watchdog trip",
        0x00002000: "external overtemperature",
        0x00004000: "chip overtemperature",
        0x00010000: "short winding I²t limit exceeded",
        0x00020000: "long winding I²t limit exceeded",
        0x00800000: "gate driver fault retries exhausted",
        0x04000000: "drive heartbeat lost",
    }
    INTERVAL = .1

    def __init__(self, driver, following_limit, following_time, sync_check=None):
        self.driver = driver
        self.printer = driver.printer
        self.reactor = self.printer.get_reactor()
        self.timer = self.reactor.register_timer(self.poll)
        self.following_limit = following_limit
        self.following_time = following_time
        self.sync_check = sync_check
        self.abn_expected = False
        self.enabled = False
        self.generation = 0
        self.last_fault = None
        self.last_sample = -math.inf
        self.over_limit_since = None
        self.read_failures = 0
        self.printer.register_event_handler("klippy:shutdown", self.stop)

    def set_enabled(self, enabled):
        self.enabled = enabled
        self.generation += 1
        self.last_sample = -math.inf
        self.over_limit_since = None
        self.read_failures = 0
        self.reactor.update_timer(self.timer, self.reactor.NOW if enabled else self.reactor.NEVER)

    def stop(self):
        self.set_enabled(False)

    def trip(self, eventtime, code, reason, *, synchronous=False, **details):
        if self.last_fault is not None or self.printer.is_shutdown():
            return
        message = "TMC9660 '%s' reports error: %s" % (self.driver.stepper_name, reason)
        self.last_fault = {"code": code, "message": message, "time": eventtime, **details}
        logging.error("%s", self.last_fault)
        self.stop()
        if synchronous:
            self.printer.invoke_shutdown(message)
        else:
            self.printer.invoke_async_shutdown(message)

    def _read(self, eventtime):
        tmcl = self.driver.tuning.tmcl
        status = tmcl.get(GENERAL_STATUS) & UINT32_MAX
        details = {"general_status_flags": status}
        if status & DEVIATION_STOP:
            return "drive_deviation", "drive stopped on following error (position or velocity deviation)", details

        errors = tmcl.get(GENERAL_ERROR_FLAGS) & UINT32_MAX
        details["general_error_flags"] = errors
        reasons = [name for bit, name in self.CRITICAL_FLAGS.items() if errors & bit]
        if reasons:
            return "drive_alarm", ", ".join(reasons), details
        mode = tmcl.get(STATUS["commutation_mode"])
        if mode == 5:
            alignment = tmcl.get(STATUS["encoder_init_state"])
            details["encoder_init_state"] = alignment
            if alignment != 3:
                return "abn_alignment", "ABN encoder alignment incomplete (AP93=%d)" % alignment, details
        elif self.abn_expected:
            details["commutation_mode"] = mode
            return "abn_alignment", "lost ABN encoder commutation (AP4=%d)" % mode, details
        if tmcl.get(STEP_ENABLE) != 1:
            return "step_dir_disabled", "lost STEP/DIR initialization", details
        if self.following_limit and status & POSITION_REGULATION:
            details["following_error"] = tmcl.get(STATUS["position_pi_error"])
        if self.sync_check is not None:
            mismatch = self.sync_check(eventtime)
            if mismatch is not None:
                return ("command_sync", "STEP/DIR target disagrees with Klipper by %.1f drive units"
                        % mismatch["error_units"], {**details, **mismatch})
        return None, None, details

    def poll(self, eventtime):
        if not self.enabled or self.printer.is_shutdown():
            return self.reactor.NEVER
        generation = self.generation
        try:
            code, reason, details = self._read(eventtime)
        except (DriverError, self.printer.command_error) as exc:
            if generation != self.generation:
                return eventtime + self.INTERVAL if self.enabled else self.reactor.NEVER
            self.read_failures += 1
            self.over_limit_since = None
            if self.read_failures < 2:
                return eventtime + self.INTERVAL
            self.trip(eventtime, "uart_fault", "lost UART fault monitoring (%s)" % exc)
            return self.reactor.NEVER
        if generation != self.generation:
            return eventtime + self.INTERVAL if self.enabled else self.reactor.NEVER
        self.read_failures = 0
        if code is not None:
            self.trip(eventtime, code, reason, **details)
            return self.reactor.NEVER
        if eventtime - self.last_sample > 2.5 * self.INTERVAL:
            self.over_limit_since = None
        self.last_sample = eventtime
        error = details.get("following_error", 0)
        if abs(error) <= self.following_limit:
            self.over_limit_since = None
        elif self.over_limit_since is None:
            self.over_limit_since = eventtime
        elif eventtime - self.over_limit_since >= self.following_time:
            self.trip(eventtime, "following_error",
                      "following error %d drive units exceeded %d for at least %.2f s"
                      % (error, self.following_limit, self.following_time),
                      following_error_limit=self.following_limit, **details)
            return self.reactor.NEVER
        return eventtime + self.INTERVAL


class TMC9660:
    def __init__(self, config):
        self.printer = printer = config.get_printer()
        self.section = config.get_name()
        self.stepper_name = self.section.split()[-1]
        if not config.has_section(self.stepper_name):
            raise config.error("A [%s] section is required" % (self.stepper_name,))
        stepper_config = config.getsection(self.stepper_name)
        microsteps = stepper_config.getint("microsteps", minval=1)
        self.full_steps = stepper_config.getint("full_steps_per_rotation", 200, minval=1)
        max_current = config.getfloat("max_run_current", None, above=0.,
                                      maxval=65535. / CURRENT_SCALE)
        current = config.getfloat("run_current", None, above=0.,
                                  maxval=max_current)
        if current is not None and max_current is None:
            raise config.error("run_current requires max_run_current")
        settings = {}
        for name, (_, minimum, maximum) in {
                **ENCODER, **GAINS, **STEP_RESPONSE, **LIVE_SETTINGS, **FIELD_SETTINGS}.items():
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
        following_time = config.getfloat("following_error_time", .2, minval=.1)
        if not math.isfinite(following_time):
            raise config.error("following_error_time must be finite")
        sync_units = config.getfloat("sync_units_per_step", None)
        if sync_units is not None and (not 0 < abs(sync_units) <= 0x7fffffff):
            raise config.error("sync_units_per_step must be a nonzero signed value within the drive position range")
        if sync_units is not None and self.stepper_name not in ("stepper_x", "stepper_y"):
            raise config.error("sync_units_per_step is supported on the X and Y motors")
        self.command_sync = StepDirSync(printer.get_reactor(), tmcl, sync_units)
        self.sync_stepper = None
        self.fault_monitor = DriveFaultMonitor(
            self, config.getint("following_error_limit", 0, minval=0, maxval=0x7fffffff),
            following_time, self._poll_command_sync if sync_units is not None else None)
        printer.register_event_handler("stepper:sync_mcu_position", self._handle_sync_reset)
        if sync_units is not None:
            printer.register_event_handler("homing:home_rails_begin", self._handle_sync_home_begin)
            printer.register_event_handler("homing:home_rails_end", self._handle_sync_home_end)
        self.sample_time = -math.inf
        self.sampling = False
        self.ramdebug = RamDebug(tmcl, printer.get_reactor())
        self.trials = None
        self.motion_tests = MotionTests(self, config.getsection("printer").get("kinematics"))
        self.foc_filter_backups = {}
        self.i2t_backup = None
        self.spi_check = None
        self.spi_backup = None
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
                ("CHECK_TMC9660_SYNC", self.cmd_CHECK_TMC9660_SYNC, "Compare scheduled steps with the settled drive target"),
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
        self.command_sync.clear()
        self.transport.connect()
        self.fault_monitor.abn_expected = self.tuning.tmcl.get(STATUS["commutation_mode"]) == 5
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
        if is_enable:
            self.spi_check = None
        else:
            self.command_sync.clear()
        if is_enable and (self.faulted or not self.tuning.initialized):
            now = self.fault_monitor.reactor.monotonic()
            if self.faulted:
                self.fault_monitor.trip(now, "fault_pin", "FAULTN asserted", synchronous=True)
            else:
                self.fault_monitor.trip(now, "driver_not_ready", "drive needs INIT_TMC", synchronous=True)
            return
        self.fault_monitor.set_enabled(is_enable)

    def _handle_sync_reset(self, stepper):
        if stepper is self.sync_stepper:
            self.command_sync.clear()

    def _handle_sync_home_begin(self, homing_state, rails):
        for rail in rails:
            for endstop, _ in rail.get_endstops():
                if any(stepper.get_name() == self.stepper_name for stepper in endstop.get_steppers()):
                    self.command_sync.clear()
                    return

    def _handle_sync_home_end(self, homing_state, rails):
        if self.stepper_name not in homing_state.trigger_mcu_pos:
            return
        if not self.fault_monitor.enabled or self.faulted:
            return
        try:
            sample = self._read_sync_checkpoint()
        except DriverError as exc:
            raise self.printer.command_error("%s: %s" % (self.section, exc)) from exc
        self.command_sync.set_reference(sample)

    def _read_sync_checkpoint(self):
        toolhead = self.printer.lookup_object("toolhead")
        self.sync_stepper = next((stepper for stepper in toolhead.get_kinematics().get_steppers()
                                  if stepper.get_name() == self.stepper_name), None)
        if self.sync_stepper is None:
            raise DriverError("Cannot find the Klipper stepper for %s" % self.section)
        self.tuning.require_ready()
        if self.tuning.tmcl.get(STEP_DIVIDER) != self.tuning.divider:
            raise DriverError("The TMC9660 microstep divider changed. Run INIT_TMC and rehome.")
        toolhead.wait_moves()
        sample = self.command_sync.sample(toolhead, self.sync_stepper, wait=True)
        if sample is None:
            raise DriverError("Wait for the motion queue and drive target to settle")
        return sample

    def _poll_command_sync(self, eventtime):
        if self.command_sync.reference is not None:
            toolhead = self.printer.lookup_object("toolhead")
            return self.command_sync.poll(toolhead, self.sync_stepper, eventtime)
        return None

    def _handle_fault(self, eventtime, state):
        self.faulted = bool(state)
        if self.faulted and self.tuning.initialized:
            self.fault_monitor.trip(eventtime, "fault_pin", "FAULTN asserted")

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

    def _gain_trial_motion(self, trial, toolhead, points, speed, accel, current_limit, settle=None):
        if trial.loop == "flux":
            return self._flux_trial_motion(trial, current_limit)
        channels = {"torque": [104, 105, 144, 231], "velocity": [132, 144, 231],
                    "position": [151, 144, 231]}[trial.loop]
        rate = 100
        if trial.loop == "torque":
            # AP104 writes bypass position regulation. Measure motion-generated
            # Iq demand while Klipper remains in control of the position.
            points = [points[1] if self.stepper_name == "stepper_x" else points[3], points[-1]]
            rate = 1000

        def publish(capture, start, end):
            trial.record_waveform(autotune_waveform(trial.loop, capture, start, end))

        if settle is None:
            tmcl = self.tuning.tmcl
            settle = .15 + (tmcl.get(208) / 1000. if tmcl.get(207) else 0.)
        captures, start, end = self.motion_tests._record(
            trial, [self], toolhead, points, speed, accel, channels, settle=settle, maximum_rate=rate,
            on_samples=publish)
        capture = captures[0]
        rows = [row for index, row in enumerate(capture["rows"])
                if start <= capture["started_at"] + index / capture["rate"] <= end]
        if (trial.loop == "torque" and not trial.results
                and (trial.parent is None or trial in trial.parent.stages)):
            owner = trial.parent or trial
            owner.model = identify_drive_response(rows, capture["rate"])
        return measure_gain_trace(rows, trial.loop, current_limit)

    def _restore_flux_probe(self, original):
        try:
            restore_settings(self.tuning.tmcl, original, tuple(original))
        except DriverError as exc:
            self.tuning.initialized = False
            self.printer.invoke_shutdown("%s failed to restore flux test settings" % self.section)
            raise DriverError("Unable to restore the flux test settings: %s" % exc) from exc

    def _flux_pulse(self, trial, peak_ma, current_limit):
        tmcl = self.tuning.tmcl
        reactor = self.printer.get_reactor()
        # Parameter Mode Fig. 13 and Table 37. AP120 adds to the Id target
        # without switching regulation modes. AP106 is read-only.
        capture = self.ramdebug.start({"channels": [FLUX_OFFSET, 107, 231, 144],
                                      "rate": 4000, "frames": 256, "pretrigger": 16,
                                      "trigger": 1 if peak_ma > 0 else 2,
                                      "source": FLUX_OFFSET, "threshold": peak_ma // 2})
        capture_id = capture["id"]
        try:
            if capture["rate"] < 2000.:
                raise InsufficientExcitation("The drive cannot sample the flux step fast enough")
            deadline = reactor.monotonic() + 1.
            while True:
                self.motion_tests._check(trial, [self])
                state = self.ramdebug.fetch(capture_id, 0)["state"]
                if state == "armed":
                    break
                now = reactor.monotonic()
                if state != "pretrigger" or now >= deadline:
                    raise DriverError("RamDebug failed to arm for the flux pulse")
                reactor.pause(now + .005)
            try:
                checked_axis_write(tmcl, FLUX_OFFSET, peak_ma)
                duration = (capture["frames"] - capture["pretrigger"] + 1) / capture["rate"]
                reactor.pause(reactor.monotonic() + duration)
            finally:
                # Remove the excitation before transferring the samples.
                self._restore_flux_probe({FLUX_OFFSET: 0})
            rows = []
            deadline = reactor.monotonic() + 2.
            while True:
                self.motion_tests._check(trial, [self])
                part = self.ramdebug.fetch(capture_id, len(rows))
                rows.extend(part["rows"])
                if rows:
                    rate = part["rate"]
                    trace = {"id": capture_id, "rows": rows, "started_at": 0., "rate": rate}
                    trial.record_waveform(autotune_waveform("flux", trace, 0., (part["frames"] - 1) / rate))
                if part["state"] == "complete":
                    return measure_flux_capture(rows, part["rate"], peak_ma, current_limit)
                if part["state"] != "downloading":
                    now = reactor.monotonic()
                    if now >= deadline:
                        raise InsufficientExcitation("RamDebug did not see the flux step")
                    reactor.pause(now + .015)
        finally:
            try:
                self.ramdebug.cancel(capture_id)
            except DriverError:
                logging.warning("Could not clear the TMC9660 flux capture on %s", self.section)

    def _flux_trial_motion(self, trial, current_limit):
        tmcl = self.tuning.tmcl
        self.motion_tests._check(trial, [self])
        self.motion_tests._check_winding_headroom(trial, [self])
        enable = self.printer.lookup_object("stepper_enable").lookup_enable(self.stepper_name)
        if not enable.is_motor_enabled() or not tmcl.get(GENERAL_STATUS) & POSITION_REGULATION:
            raise InsufficientExcitation("The drive must hold position for the flux test")
        if tmcl.get(FIELD_WEAKENING_GAIN) or tmcl.get(FLUX_OFFSET) or tmcl.get(106):
            raise InsufficientExcitation("Use zero flux offset with field weakening off for the flux test")
        pulse = min(300, tmcl.get(MAX_FLUX), current_limit // 10)
        if pulse < 30:
            raise InsufficientExcitation("The commissioned flux limit is too small for a measurable pulse")
        torque = tmcl.get(MAX_TORQUE)
        bounded_torque = min(torque, math.isqrt(current_limit ** 2 - pulse ** 2))
        try:
            if bounded_torque != torque:
                checked_axis_write(tmcl, MAX_TORQUE, bounded_torque)
            positive = self._flux_pulse(trial, pulse, current_limit)
            self.motion_tests._check_winding_headroom(trial, [self])
            negative = self._flux_pulse(trial, -pulse, current_limit)
        finally:
            if bounded_torque != torque:
                self._restore_flux_probe({MAX_TORQUE: torque})
        measurements = ("rms", "p95", "peak", "current", "travel", "overshoot_ma", "settling_ms")
        return {**{name: max(positive[name], negative[name]) for name in measurements},
                "settled": positive["settled"] and negative["settled"]}

    def _run_gain_trials(self, trial, request, size, speed):
        try:
            gcode = self.printer.lookup_object("gcode")
            with gcode.get_mutex():
                self._wait_idle(request)
                self.tuning.require_ready()
                trial.conditions, trial.control_timing = stepper_tuning_snapshot(
                    self.tuning.tmcl, self.full_steps)
                if trial.loop == "full":
                    self._test_full_autotune(trial, request, size, speed)
                else:
                    gain = trial.conditions[FIELD_WEAKENING_GAIN]
                    suspend_field = gain and trial.loop in ("all", "torque", "flux")
                    try:
                        if suspend_field:
                            checked_axis_write(self.tuning.tmcl, FIELD_WEAKENING_GAIN, 0)
                        if trial.loop == "all":
                            self._test_complete_gains(trial, request, size, speed)
                        else:
                            self._test_gain_candidates(trial, request, size, speed)
                    finally:
                        if suspend_field:
                            self._restore_flux_probe({FIELD_WEAKENING_GAIN: gain})
            trial.state = "cancelled" if trial.cancel else "complete"
        except (DriverError, request.error, self.printer.command_error) as exc:
            trial.state = "cancelled" if trial.cancel and not self.printer.is_shutdown() else "failed"
            if trial.state == "failed":
                trial.error = str(exc)
        except Exception:
            logging.exception("TMC9660 gain trials failed")
            trial.error = "Unexpected tuning error. Check klippy.log."
            trial.state = "failed"
        finally:
            if trial.state in ("cancelled", "failed"):
                for check in trial.checks.values():
                    if check["state"] == "running":
                        check["state"] = trial.state

    def _gain_test_current_limit(self, current_stage):
        tmcl = self.tuning.tmcl
        if tmcl.get(4) != 5 or tmcl.get(93) != 3:
            raise DriverError("Complete ABN encoder alignment and select ABN commutation before autotuning")
        if current_stage and tmcl.get(FIELD_WEAKENING_GAIN):
            raise DriverError("Turn off field weakening before tuning the current loop")
        current_limit = tmcl.get(MAX_TORQUE)
        if self.tuning.max_run_current is not None:
            current_limit = min(current_limit, math.floor(self.tuning.max_run_current * CURRENT_SCALE))
        if current_limit <= 0:
            raise DriverError("Commission the peak motor current limit before autotuning")
        return current_limit

    def _test_gain_candidates(self, trial, request, size, speed):
        if trial.cancelled:
            return
        tmcl = self.tuning.tmcl
        if trial.loop == "flux":
            if tmcl.get(113) != 1:
                raise DriverError("Flux and torque share gains. Select the torque loop to tune both.")
            motion = None
        else:
            motion = self._pattern(request, size, speed)
        current_limit = self._gain_test_current_limit(trial.loop in ("torque", "flux"))
        gain_aps = tuple(GAINS[name][0] for name in trial.names())
        original = {ap: tmcl.get(ap) for ap in gain_aps}
        seed = tuple(original.values())
        candidates = gain_candidates(*seed)
        if len(candidates) < 2:
            raise DriverError("The working baseline leaves no distinct gain candidates")
        trial.total = len(candidates) + 6

        def test(pair, stage, baseline=None):
            for ap, value in zip(gain_aps, pair):
                if tmcl.get(ap) != value:
                    checked_axis_write(tmcl, ap, value)
            if motion is None:
                score = self._flux_trial_motion(trial, current_limit)
            else:
                score = self._gain_trial_motion(trial, *motion, current_limit)
            reading = {"p": pair[0], "i": pair[1], "stage": stage, **score}
            reading["accepted"] = baseline is None or gain_trial_acceptable(reading, baseline, current_limit)
            trial.results.append(reading)
            if reading["current"] > current_limit:
                raise DriverError("Measured motor current exceeded the autotune current limit")
            return reading

        try:
            baseline = test(seed, "baseline")
            model = (trial.parent or trial).model
            guided = model_gain_seed(trial.loop, seed, model)
            if guided not in candidates:
                candidates.insert(1, guided)
                trial.total += 1
            for pair in candidates[1:]:
                if trial.cancelled:
                    return
                try:
                    test(pair, "search", baseline)
                except InsufficientExcitation:
                    continue
            best = min((row for row in trial.results if row["accepted"]), key=gain_trial_rank)
            tested = set(candidates)
            for fraction in (.05, .025):
                fine = [pair for pair in gain_candidates(*seed, (best["p"], best["i"]), fraction)
                        if pair not in tested]
                trial.total = len(tested) + len(fine) + 2 + (4 if fraction == .05 else 0)
                for pair in fine:
                    if trial.cancelled:
                        return
                    try:
                        test(pair, "refine", baseline)
                    except InsufficientExcitation:
                        continue
                tested.update(fine)
                best = min((row for row in trial.results if row["accepted"]), key=gain_trial_rank)
            best = min((row for row in trial.results if row["accepted"]), key=gain_trial_rank)
            if trial.cancelled or gain_trial_rank(best) >= .95 * gain_trial_rank(baseline):
                return
            try:
                repeat = test(seed, "baseline_check", baseline)
            except InsufficientExcitation:
                return
            if trial.cancelled or not repeat["accepted"] or not (.85 * gain_trial_rank(baseline)
                    <= gain_trial_rank(repeat) <= 1.15 * gain_trial_rank(baseline)):
                return
            try:
                verify = test((best["p"], best["i"]), "verify", baseline)
            except InsufficientExcitation:
                return
            if (not trial.cancelled and verify["accepted"] and gain_trial_acceptable(verify, repeat, current_limit)
                    and max(gain_trial_rank(best), gain_trial_rank(verify))
                    < .95 * min(gain_trial_rank(baseline), gain_trial_rank(repeat))):
                trial.recommended = verify
        finally:
            trial.total = len(trial.results)
            try:
                restore_settings(tmcl, original, gain_aps)
            except DriverError as exc:
                self.tuning.initialized = False
                self.printer.invoke_shutdown("%s failed to restore the baseline PI gains" % self.section)
                raise DriverError("Could not restore the baseline gains: %s" % exc) from exc

    def _verify_gain_stage(self, stage, trial, motion, limit):
        check = GainTrials(stage.loop, trial)
        if stage.loop != "flux":
            return self._gain_trial_motion(check, *motion, limit)
        tmcl = self.tuning.tmcl
        field_gain = tmcl.get(FIELD_WEAKENING_GAIN)
        try:
            if field_gain:
                checked_axis_write(tmcl, FIELD_WEAKENING_GAIN, 0)
            return self._flux_trial_motion(check, limit)
        finally:
            if field_gain:
                self._restore_flux_probe({FIELD_WEAKENING_GAIN: field_gain})

    def _test_complete_gains(self, trial, request, size, speed):
        if trial.cancelled:
            return
        motion = self._pattern(request, size, speed)
        tmcl = self.tuning.tmcl
        current_limit = self._gain_test_current_limit(True)
        loops = ("torque", "flux", "velocity", "position") if tmcl.get(113) else (
            "torque", "velocity", "position")
        names = [loop + "_" + suffix for loop in loops for suffix in ("p", "i")]
        original = {GAINS[name][0]: tmcl.get(GAINS[name][0]) for name in names}
        trial.original_settings = {name: original[GAINS[name][0]] for name in names}
        verify_position = GainTrials("position", trial)
        slow_motion = (*motion[:2], .6 * speed, motion[3])
        baseline = self._gain_trial_motion(verify_position, *motion, current_limit)
        slow_baseline = self._gain_trial_motion(verify_position, *slow_motion, current_limit)
        if max(baseline["current"], slow_baseline["current"]) > current_limit:
            raise DriverError("Baseline motion exceeded the autotune current limit")
        candidate = {}
        attempted = []
        try:
            for loop in loops:
                if trial.cancelled:
                    return
                stage = GainTrials(loop, trial)
                trial.stages.append(stage)
                try:
                    self._test_gain_candidates(stage, request, size, speed)
                except InsufficientExcitation as exc:
                    stage.state, stage.error = "skipped", str(exc)
                    continue
                except DriverError as exc:
                    stage.state = "cancelled" if trial.cancelled else "failed"
                    stage.error = str(exc)
                    raise
                stage.state = "cancelled" if trial.cancelled else "complete"
                if stage.recommended:
                    for name, suffix in zip(stage.names(), ("p", "i")):
                        value = stage.recommended[suffix]
                        ap = GAINS[name][0]
                        if value != original[ap]:
                            attempted.append(ap)
                            checked_axis_write(tmcl, ap, value)
                            candidate[name] = value
            if trial.cancelled or not candidate:
                return
            final = self._gain_trial_motion(verify_position, *motion, current_limit)
            slow_final = self._gain_trial_motion(verify_position, *slow_motion, current_limit)

            accepted = (self._autotune_no_regression(final, baseline, current_limit)
                        and self._autotune_no_regression(slow_final, slow_baseline, current_limit))
            if accepted:
                for stage in trial.stages:
                    if stage.loop == "position" or not stage.results or stage.state == "skipped":
                        continue
                    try:
                        combined = self._verify_gain_stage(stage, trial, motion, current_limit)
                    except InsufficientExcitation:
                        accepted = False
                        break
                    if not self._autotune_no_regression(combined, stage.results[0], current_limit):
                        accepted = False
                        break
            accepted = accepted and not trial.cancelled
            trial.verification = {"baseline": baseline, "final": final, "slow_baseline": slow_baseline,
                                  "slow_final": slow_final, "accepted": accepted}
            if accepted:
                trial.settings = candidate
        finally:
            try:
                restore_settings(tmcl, original, attempted)
            except DriverError as exc:
                trial.settings.clear()
                self.tuning.initialized = False
                self.printer.invoke_shutdown("%s could not restore the complete autotune baseline" % self.section)
                raise DriverError("Complete autotune could not restore the original gains: %s" % exc) from exc

    @staticmethod
    def _autotune_no_regression(result, reference, current_limit):
        return (gain_trial_acceptable(result, reference, current_limit)
                and gain_trial_rank(result) <= 1.05 * gain_trial_rank(reference))

    def _test_full_autotune(self, trial, request, size, speed):
        if trial.cancelled:
            return
        motion = self._pattern(request, size, speed)
        tmcl = self.tuning.tmcl
        self.motion_tests._check(trial, [self])
        limit = self._gain_test_current_limit(False)
        original = {ap: tmcl.get(ap) for ap in (
            3, 4, 5, 6, 7, 90, 91, 93, 113, 129, 130, 135, 148, 149, 206,
            *I2T_TIMES, *I2T_LIMITS, FIELD_WEAKENING_GAIN, FIELD_WEAKENING_THRESHOLD)}
        trial.conditions.update(original)
        trial.original_filters = {bank: self.tuning.read_filter(bank) for bank in FILTER_ENABLE}
        trial.checks.update(feedback={"state": "running"}, gains={"state": "waiting"}, step={"state": "waiting"},
                            resonance={"state": "waiting"}, field={"state": "waiting"},
                            verification={"state": "waiting"},
                            protection={"state": "commissioned"})
        verify = GainTrials("position", trial)
        crawl = self._autotune_crawl_motion(motion)
        motions = (motion, (*motion[:2], .6 * motion[2], motion[3]))
        settings, filters, attempted, field = {}, {}, {}, {}
        restore_field = None

        def set_temporary(name, value):
            ap = (GAINS.get(name) or STEP_RESPONSE[name])[0]
            attempted.setdefault(ap, tmcl.get(ap))
            checked_axis_write(tmcl, ap, value)

        def record_baselines():
            scores = [self._gain_trial_motion(verify, *m, limit) for m in (*motions, crawl)]
            if max(score["current"] for score in scores) > limit:
                raise DriverError("Measured motor current exceeded the autotune current limit")
            return scores

        try:
            self._autotune_feedback_check(trial, motion, limit)
            trial.checks["feedback"] = {"state": "verified"}
            trial.checks["gains"] = {"state": "running"}
            baseline = record_baselines()
            if original[FIELD_WEAKENING_GAIN]:
                attempted[FIELD_WEAKENING_GAIN] = original[FIELD_WEAKENING_GAIN]
                checked_axis_write(tmcl, FIELD_WEAKENING_GAIN, 0)
            self._test_complete_gains(trial, request, size, speed)
            settings, trial.settings = trial.settings, {}
            self.motion_tests._check(trial, [self])
            trial.checks["gains"] = {"state": "verified" if settings else "unchanged",
                                     "separate_flux": bool(original[113])}
            for name, value in settings.items():
                set_temporary(name, value)

            step_original = {name: tmcl.get(spec[0]) for name, spec in STEP_RESPONSE.items()}
            trial.original_settings.update(step_original)
            trial.checks["step"] = {"state": "running"}
            response, state = self._autotune_step_response(verify, motions, limit, step_original)
            trial.checks["step"] = {"state": state, "settings": response}
            for name, value in response.items():
                set_temporary(name, value)
            settings.update(response)
            self.motion_tests._check(trial, [self])

            trial.progress = "Tuning low-speed following error at %.1f mm/s" % crawl[2]
            crawl_changes = self._autotune_crawl_response(
                verify, crawl, motion, limit, trial.original_settings)
            for name, value in crawl_changes.items():
                set_temporary(name, value)
            settings.update(crawl_changes)
            settings = {name: value for name, value in settings.items()
                        if trial.original_settings[name] != value}
            step_changes = {name: settings[name] for name in STEP_RESPONSE if name in settings}
            trial.checks["step"] = {"state": "verified" if step_changes else "unchanged", "settings": step_changes}
            if any(name in GAINS for name in settings):
                trial.checks["gains"]["state"] = "verified"
            trial.progress = None
            self.motion_tests._check(trial, [self])

            trial.checks["resonance"] = {"state": "running"}
            candidates, state, result = self._autotune_resonance(trial, motion, limit)
            trial.checks["resonance"] = {"state": state, **result}
            for bank, values in candidates.items():
                filters[bank] = values
                self.tuning._program_filter(bank, trial.original_filters[bank], values)

            trial.checks["field"] = {"state": "running"}
            trial.field, state = self._autotune_field(trial, motion, limit)
            trial.checks["field"] = {"state": state}
            self.motion_tests._check(trial, [self])
            if FIELD_WEAKENING_GAIN in attempted:
                checked_axis_write(tmcl, FIELD_WEAKENING_GAIN, original[FIELD_WEAKENING_GAIN])
            recommendation = trial.field and trial.field["field_recommended"]
            if recommendation:
                _, field = field_weakening_profiles(
                    original, recommendation["gain"], recommendation["threshold"], recommendation["flux_cap"], limit)
                self.tuning.validate_field(field)
                restore_field = {ap: original[ap] for ap in FIELD_AXES}
                self.tuning.program_field(field)

            trial.checks["verification"] = {"state": "running"}
            if settings or filters or field:
                final = record_baselines()
                accepted = all(self._autotune_no_regression(new, reference, limit)
                               for new, reference in zip(final, baseline))
                for stage in trial.stages:
                    if (not accepted or stage.loop == "position" or not stage.results
                            or stage.state == "skipped"):
                        continue
                    try:
                        score = self._verify_gain_stage(stage, trial, motion, limit)
                    except InsufficientExcitation:
                        accepted = False
                    else:
                        accepted = self._autotune_no_regression(score, stage.results[0], limit)
                trial.verification = {"baseline": baseline[0], "final": final[0],
                                      "slow_baseline": baseline[1], "slow_final": final[1],
                                      "crawl_baseline": baseline[2], "crawl_final": final[2],
                                      "crawl_speed": crawl[2],
                                      "accepted": accepted}
                trial.checks["verification"] = {"state": "verified" if accepted else "rejected"}
                if not accepted:
                    settings, candidates, field = {}, {}, {}
                    if trial.field and trial.field["field_recommended"]:
                        trial.field["field_recommended"] = None
                        trial.checks["field"] = {"state": "rejected"}
            else:
                trial.checks["verification"] = {"state": "unchanged"}
        finally:
            try:
                self._restore_autotune_settings(attempted, filters, trial.original_filters, restore_field)
            finally:
                trial.motion = None
                trial.progress = None
        if not trial.cancelled:
            trial.settings, trial.filters = settings, candidates
            trial.field_settings = field

    def _autotune_feedback_check(self, trial, motion, limit):
        toolhead, points, speed, accel = motion
        center = points[-1]
        axis = 1 if self.stepper_name == "stepper_y" and self.motion_tests.kinematics != "corexy" else 0
        target = list(center)
        target[axis] += min(5., points[1][axis] - center[axis])
        tmcl = self.tuning.tmcl
        settle = .25 + (tmcl.get(208) / 1000. if tmcl.get(207) else 0.)
        for point in (target, center):
            captures, _, end = self.motion_tests._record(
                trial, [self], toolhead, [point], min(speed, 20.), accel, [70, 144, 231], settle=settle)
            capture = captures[0]
            first, last = capture["rows"][0], capture["rows"][
                math.floor((end - capture["started_at"]) * capture["rate"])]
            command = position_delta(first[0], last[0])
            actual = position_delta(first[1], last[1])
            if max(row[2] for row in capture["rows"]) > limit:
                raise DriverError("The slow feedback check exceeded the commissioned current limit")
            if abs(command) < 8 or not .9 <= actual / command <= 1.1:
                raise DriverError("Encoder travel did not match the slow STEP/DIR move. Check alignment, direction and wiring.")

    def _autotune_crawl_motion(self, motion):
        toolhead, points, speed, accel = motion
        center = points[-1]
        corner = points[1] if self.stepper_name == "stepper_x" else points[3]
        crawl_speed = min(5., .2 * speed)
        fraction = min(.4, .7 * crawl_speed / math.dist(center, corner))
        target = tuple(start + (finish - start) * fraction for start, finish in zip(center, corner))
        return toolhead, [target, center], crawl_speed, accel

    def _autotune_crawl_response(self, trial, crawl, standard, limit, commissioned):
        tmcl = self.tuning.tmcl
        gain_names = ("velocity_p", "velocity_i", "position_p", "position_i")
        feedforward = "velocity_feedforward"
        originals = {name: tmcl.get(GAINS[name][0]) for name in gain_names}
        originals[feedforward] = tmcl.get(STEP_RESPONSE[feedforward][0])
        parameters = {name: (GAINS.get(name) or STEP_RESPONSE[name])[0] for name in originals}
        profiles = [{**originals, feedforward: 1 - originals[feedforward]}]
        for p, i in (gain_names[:2], gain_names[2:]):
            initial = (commissioned[p], commissioned[i])
            working = (originals[p], originals[i])
            for p_value, i_value in gain_candidates(*initial, working, .10)[1:]:
                profiles.append({**originals, p: p_value, i: i_value})

        def measure(profile, motion):
            self.motion_tests._check(trial, [self])
            for name, value in profile.items():
                if tmcl.get(parameters[name]) != value:
                    checked_axis_write(tmcl, parameters[name], value)
            score = self._gain_trial_motion(trial, *motion, limit)
            if score["current"] > limit:
                raise DriverError("Low-speed tuning exceeded the commissioned current limit")
            return score

        def improved(score, reference):
            return (gain_trial_acceptable(score, reference, limit)
                    and score["current"] <= 1.10 * reference["current"] + 10
                    and gain_trial_rank(score) < .95 * gain_trial_rank(reference))

        try:
            baseline = measure(originals, crawl)
            candidates = []
            for profile in profiles:
                score = measure(profile, crawl)
                if improved(score, baseline):
                    candidates.append((gain_trial_rank(score), profile))
            if not candidates:
                return {}
            repeat = measure(originals, crawl)
            normal = measure(originals, standard)
            for _, profile in sorted(candidates, key=lambda candidate: candidate[0])[:3]:
                if (improved(measure(profile, crawl), baseline)
                        and improved(measure(profile, crawl), repeat)
                        and self._autotune_no_regression(measure(profile, standard), normal, limit)):
                    return {name: value for name, value in profile.items() if value != originals[name]}
            return {}
        finally:
            attempted = {ap: originals[name] for name, ap in parameters.items()}
            self._restore_autotune_settings(attempted, {}, {})

    def _restore_autotune_settings(self, attempted, filters, original_filters, field=None):
        tuning = self.tuning
        failures = []
        if field:
            try:
                tuning.program_field(field)
            except DriverError as exc:
                failures.append(str(exc))
        for bank in reversed(filters):
            try:
                tuning._program_filter(bank, tuning.read_filter(bank), original_filters[bank])
            except DriverError as exc:
                failures.append(str(exc))
        try:
            restore_settings(tuning.tmcl, attempted, attempted)
        except DriverError as exc:
            failures.append(str(exc))
        if failures or not tuning.initialized:
            tuning.initialized = False
            self.printer.invoke_shutdown("%s could not restore the autotune settings" % self.section)
            raise DriverError("Autotune could not restore the starting settings"
                              + (": " + "; ".join(failures) if failures else ""))

    def _autotune_step_response(self, trial, motions, current_limit, original):
        tmcl = self.tuning.tmcl
        feedforward = "velocity_feedforward"
        extrapolation = "step_extrapolation"
        timeout = "step_timeout_ms"
        maximum = "step_extrapolation_max_erpm"
        allowed = original[maximum] > 0 and 1 <= original[timeout] <= 2000
        profiles = [{**original, feedforward: feed, extrapolation: extra}
                    for feed in (0, 1) for extra in ((0, 1) if allowed else (original[extrapolation],))]
        profiles = [profile for profile in profiles if profile != original]
        attempted = {ap: original[name] for name, (ap, _, _) in STEP_RESPONSE.items()}

        def measure(profile, motion):
            self.motion_tests._check(trial, [self])
            for name, (ap, _, _) in STEP_RESPONSE.items():
                if tmcl.get(ap) != profile[name]:
                    checked_axis_write(tmcl, ap, profile[name])
            score = self._gain_trial_motion(trial, *motion, current_limit)
            if score["current"] > current_limit:
                raise DriverError("STEP/DIR test exceeded the commissioned current limit")
            return score

        def improved(score, reference):
            return (gain_trial_acceptable(score, reference, current_limit)
                    and score["current"] <= 1.1 * reference["current"] + 10
                    and gain_trial_rank(score) < .95 * gain_trial_rank(reference))

        try:
            baseline = measure(original, motions[0])
            best, best_score = original, baseline
            for profile in profiles:
                score = measure(profile, motions[0])
                if improved(score, baseline) and gain_trial_rank(score) < gain_trial_rank(best_score):
                    best, best_score = profile, score
            if allowed and best[extrapolation]:
                for name in (timeout, maximum):
                    if best[name] < 2:
                        continue
                    shorter = {**best, name: best[name] // 2}
                    score = measure(shorter, motions[0])
                    if improved(score, baseline) and gain_trial_rank(score) < gain_trial_rank(best_score):
                        best, best_score = shorter, score
            if best == original:
                return {}, "unchanged"
            repeat = measure(original, motions[0])
            slow = measure(original, motions[1])
            candidate = measure(best, motions[0])
            slower = measure(best, motions[1])
            if (improved(candidate, baseline) and improved(candidate, repeat)
                    and self._autotune_no_regression(slower, slow, current_limit)):
                return {name: value for name, value in best.items() if value != original[name]}, "verified"
            return {}, "unchanged"
        finally:
            self._restore_autotune_settings(attempted, {}, {})

    def _autotune_resonance(self, trial, motion, limit):
        toolhead, points, speed, accel = motion
        center = points[-1]
        corner = points[1] if self.stepper_name == "stepper_x" else points[3]
        target = tuple(origin + .35 * (end - origin) for origin, end in zip(center, corner))
        speed = min(speed, math.sqrt(accel * math.dist(center, target)))
        tmcl = self.tuning.tmcl

        def measure(point):
            def publish(capture, start, end):
                rows = [(error, 0, current) for error, current in capture["rows"]]
                trial.record_waveform(autotune_waveform(
                    "position", {**capture, "rows": rows}, start, end))

            captures, _, end = self.motion_tests._record(
                trial, [self], toolhead, [point], speed, accel, [151, 231],
                settle=.5, maximum_rate=600, on_samples=publish)
            capture = captures[0]
            current = max(abs(row[1]) for row in capture["rows"])
            if current > limit:
                raise DriverError("Resonance test exceeded the commissioned current limit")
            samples = settling_samples(capture, end)
            return (settling_resonance(capture, end),
                    math.sqrt(math.fsum(value ** 2 for value in samples) / len(samples)), current)

        baseline = [measure(target), measure(center)]
        frequencies = [score[0] for score in baseline]
        if None in frequencies or abs(frequencies[0] - frequencies[1]) > .10 * max(frequencies):
            return {}, "no_resonance", {}
        frequency = sum(frequencies) / len(frequencies)
        best, detail, best_ratio = {}, {"frequency": frequency}, .8
        for bank in ("velocity", "torque"):
            original = trial.original_filters[bank]
            validate_filter(bank, original)
            rate = tmcl.get(3)
            if bank == "velocity":
                rate /= tmcl.get(135) + 1
            if rate < 5 * frequency:
                continue
            for quality in (4., 8.):
                try:
                    values = biquad_notch(rate, frequency, quality, bank)
                except DriverError:
                    continue
                try:
                    self.tuning._program_filter(bank, original, values)
                    candidate = [measure(target), measure(center)]
                finally:
                    self._restore_autotune_settings({}, {bank: values}, trial.original_filters)
                ratio = max(new[1] / old[1] for new, old in zip(candidate, baseline))
                if ratio < best_ratio and all(new[2] <= 1.10 * old[2] + 10
                                              for new, old in zip(candidate, baseline)):
                    best_ratio = ratio
                    best = {bank: values}
                    detail = {"frequency": frequency, "bank": bank, "quality": quality,
                              "reduction": round(100 * (1 - ratio))}
        return best, "verified" if best else "unchanged", detail

    def _autotune_field(self, trial, motion, limit):
        if trial.conditions[FIELD_WEAKENING_GAIN]:
            return None, "already_enabled"
        if self.motion_tests.kinematics != "corexy":
            return None, "requires_corexy"
        if self.tuning.max_run_current is None:
            return None, "no_flux_budget"
        flux = min(trial.conditions[MAX_FLUX], limit // 10)
        if flux < 6 or min(trial.conditions[OUTPUT_VOLTAGE_LIMIT], STEPPER_VOLTAGE_MAX) < 32:
            return None, "no_flux_budget"
        toolhead, points, speed, accel = motion
        center = points[-1]
        ends = (points[0], points[1]) if self.stepper_name == "stepper_x" else (points[2], points[3])
        distance = math.dist(*ends)
        status = toolhead.get_status(self.printer.get_reactor().monotonic())
        # Reserve cruise time for the encoder's velocity window and capture samples.
        high = min(speed, status["max_velocity"],
                   2 * distance / (.13 + math.sqrt(.13 ** 2 + 4 * distance / accel)))
        if high < 10:
            return None, "range_limited"
        start = min(speed, .65 * high)
        slow = min(20., start)
        test = trial.motion = MotionTest("field", {
            "end_speed": high, "steps": 4, "flux": flux, "tolerance": .1, "auto": True}, trial)
        trial.field = test.result
        comparison = self.motion_tests._comparison_settings(test, start, high)
        profiles, original, speeds, tolerance, budget = comparison
        # Use the current drive's full torque allowance as the speed baseline.
        baseline = {**profiles[0], MAX_TORQUE: budget, MAX_FLUX: original[MAX_FLUX],
                    FIELD_WEAKENING_THRESHOLD: original[FIELD_WEAKENING_THRESHOLD]}
        comparison = ((baseline, *profiles[1:]), original, speeds, tolerance, budget)
        _, scales = self.motion_tests._calibrate(test, [self], toolhead, points[0], points[1], slow)
        self.motion_tests._compare(test, [self], toolhead, ends, slow, accel, scales[0], comparison)
        self.motion_tests._check(trial, [self])
        self._move_pattern(toolhead, [center], slow)
        trial.motion = None
        return test.result, test.result["field_verification"]

    def _apply_autotune(self, trial):
        tuning = self.tuning
        tmcl = tuning.tmcl
        tuning.require_ready()
        field = trial.field_settings
        if not (trial.settings or trial.filters or field):
            raise DriverError("No verified autotune settings are available")
        if (any(tuning.read_setting(name) != value for name, value in trial.original_settings.items())
                or any(tmcl.get(ap) != value for ap, value in trial.conditions.items())
                or any(tuning.read_filter(bank) != original for bank, original in trial.original_filters.items())):
            raise DriverError("The drive settings changed since the test. Run autotune again.")
        if field:
            tuning.validate_field(field)
        attempted_filters = {}
        restore_field = None
        try:
            for bank, values in trial.filters.items():
                attempted_filters[bank] = values
                tuning._program_filter(bank, trial.original_filters[bank], values)
            if field:
                restore_field = {ap: trial.conditions[ap] for ap in FIELD_AXES}
                tuning.program_field(field)
            applied = tuning.apply_profile(trial.settings) if trial.settings else {}
        except DriverError:
            self._restore_autotune_settings({}, attempted_filters, trial.original_filters, restore_field)
            raise
        for bank, values in trial.filters.items():
            tuning._stage_parameters(FILTER_SETTINGS[bank], trial.original_filters[bank], values)
        if field:
            values = {name: field[ap] for name, (ap, _, _) in FIELD_SETTINGS.items()}
            values["run_current"] = field[MAX_TORQUE] / CURRENT_SCALE
            tuning.pending.update(values)
            applied.update(values)
        return applied

    def _autotune(self, action, request):
        if action == "trial_status":
            return self.trials.status() if self.trials else {"state": "idle"}
        if action == "trial_cancel":
            if self.trials and self.trials.id == request.get_str("id"):
                self.trials.cancel = True
            return {}
        if self.trials and self.trials.state == "running":
            raise DriverError("Gain trials are already running for this drive")
        loop = request.get("loop", "all")
        if any(
                axis and ((axis.motion_tests.test and axis.motion_tests.test.state == "running")
                          or (axis.trials and axis.trials.state == "running"))
                for axis in self.motion_tests._axes()):
            raise DriverError("Finish the active RipFin One test before starting autotune")
        size = 40. if request.get("size", None) is None else request.get_float("size")
        reactor = self.printer.get_reactor()
        if request.get("speed", None) is None:
            toolhead = self.printer.lookup_object("toolhead")
            speed = min(75., toolhead.get_status(reactor.monotonic())["max_velocity"])
        else:
            speed = request.get_float("speed")
        if loop not in ("full", "all", "torque", "flux", "velocity", "position") or not (
                math.isfinite(size) and math.isfinite(speed) and size > 0 and speed > 0):
            raise DriverError("Select a loop, positive box size and speed")
        trial = self.trials = GainTrials(loop)
        reactor.register_callback(
            lambda eventtime: self._run_gain_trials(trial, request, size, speed))
        return trial.status()

    def _foc_tools(self, action, request):
        tmcl = self.tuning.tmcl
        bank = request.get("bank", "velocity")
        if not isinstance(bank, str) or bank not in FILTER_ENABLE:
            raise DriverError("Select the velocity or torque filter")
        if action == "foc_read":
            values = {name: tmcl.get(ap) for name, ap in FOC_READOUT.items()}
            for name in ("i2t_short", "i2t_long"):
                values[name] &= UINT32_MAX
            return {**values, "sample_rate": values["pwm_hz"] / (values["velocity_divider"] + 1),
                    "filter": self.tuning.read_filter(bank), "filter_backup": bank in self.foc_filter_backups,
                    "i2t": self.tuning.read_i2t(), "i2t_divider": i2t_divider(values["pwm_hz"]),
                    "i2t_backup": self.i2t_backup is not None}

        def preview():
            rate = tmcl.get(3)
            if bank == "velocity":
                rate /= tmcl.get(135) + 1
            return biquad_notch(rate, request.get_float("frequency"), request.get_float("quality"), bank)

        if action == "foc_preview":
            return {"filter": preview()}
        if action not in ("foc_apply", "foc_restore", "foc_i2t_apply", "foc_i2t_restore"):
            raise DriverError("Unknown FOC tool")
        with self.printer.lookup_object("gcode").get_mutex():
            self._wait_idle(request, require_disabled=True)
            if self.faulted:
                raise DriverError("Clear the drive fault before changing FOC settings")
            try:
                if action.startswith("foc_i2t_"):
                    restore = action == "foc_i2t_restore"
                    if restore:
                        values = self.i2t_backup
                        if values is None:
                            raise DriverError("There are no previous I²t settings to restore")
                    else:
                        values = {ap: RamDebug._integer(request.get(name), lo, hi, name)
                                  for name, (ap, lo, hi) in I2T_SETTINGS.items()}
                    previous = self.tuning.apply_i2t(values)
                    self.i2t_backup = None if restore else previous
                    return {"i2t": values, "i2t_backup": self.i2t_backup is not None}
                if action == "foc_restore":
                    values = self.foc_filter_backups.get(bank)
                    if values is None:
                        raise DriverError("There is no previous filter from this session to restore")
                    self.tuning.apply_filter(bank, values)
                    del self.foc_filter_backups[bank]
                else:
                    values = preview()
                    self.foc_filter_backups[bank] = self.tuning.apply_filter(bank, values)
                return {"filter": values, "filter_backup": bank in self.foc_filter_backups}
            except DriverError:
                if not self.tuning.initialized:
                    self.printer.invoke_shutdown("TMC9660 could not restore its FOC settings")
                raise

    def _restore_spi(self, original):
        tmcl = self.tuning.tmcl
        try:
            checked_axis_write(tmcl, VELOCITY_SENSOR, original[VELOCITY_SENSOR])
            checked_axis_write(tmcl, SPI_TRANSFER, 0)
            for ap in (*AS5047D.continuous_settings, SPI_DIRECTION):
                checked_axis_write(tmcl, ap, original[ap])
        except DriverError as exc:
            self.tuning.initialized = False
            self.printer.invoke_shutdown("TMC9660 could not restore its encoder feedback")
            raise DriverError("SPI encoder rollback failed: %s" % exc) from exc

    def _spi_tools(self, action, request):
        tmcl = self.tuning.tmcl

        def status():
            source = tmcl.get(VELOCITY_SENSOR)
            return {"active": source == SPI_FEEDBACK and tmcl.get(SPI_TRANSFER) == 2,
                    "source": source, "checking": self.spi_check is not None,
                    "restorable": self.spi_backup is not None}

        if action == "spi_status":
            return status()
        if action not in ("spi_begin", "spi_enable", "spi_restore"):
            raise DriverError("Unknown SPI encoder tool")
        with self.printer.lookup_object("gcode").get_mutex():
            self._wait_idle(request, require_disabled=True)
            self.tuning.require_ready()
            if self.faulted or tmcl.get(4) != 5 or tmcl.get(93) != 3 or tmcl.get(142) not in (0, 2):
                raise DriverError("Commission ABN1 commutation and position feedback before the SPI check")
            if action == "spi_restore":
                if self.spi_backup is None:
                    raise DriverError("There is no SPI feedback change from this session to restore")
                self._restore_spi(self.spi_backup)
                self.spi_backup = None
                return status()
            if tmcl.get(VELOCITY_SENSOR) not in (0, 2) or tmcl.get(SPI_TRANSFER) == 2:
                raise DriverError("Start with ABN1 velocity feedback and continuous SPI off")
            original = {ap: tmcl.get(ap) for ap in (*AS5047D.continuous_settings, SPI_DIRECTION, VELOCITY_SENSOR)}
            if action == "spi_enable" and (self.spi_check is None or original != self.spi_check[0]):
                self.spi_check = None
                raise DriverError("The drive settings changed. Start the SPI check again.")
            reactor = self.printer.get_reactor()
            sensor = AS5047D(tmcl)
            applied = False
            try:
                sample = sensor.sample_feedback(lambda: reactor.pause(reactor.monotonic() + .015))
                if action == "spi_begin":
                    self.spi_check = original, sample
                else:
                    direction = spi_feedback_direction(self.spi_check[1], sample, tmcl.get(90))
                    sensor.start_feedback(direction)
                    checked_axis_write(tmcl, VELOCITY_SENSOR, SPI_FEEDBACK)
                    self.spi_backup = original
                    self.spi_check = None
                    applied = True
            finally:
                if not applied:
                    self._restore_spi(original)
            return status()

    def cmd_CHECK_TMC9660_SYNC(self, gcmd):
        sync = self.command_sync
        reference = gcmd.get_int("REFERENCE", 0, minval=0, maxval=1)
        if self.stepper_name not in ("stepper_x", "stepper_y"):
            raise gcmd.error("STEP/DIR sync checks support the X and Y motors")
        if not reference and sync.reference is None:
            raise gcmd.error("Home X and Y and run CHECK_TMC9660_SYNC with REFERENCE=1 first")
        toolhead = self.printer.lookup_object("toolhead")
        if not {"x", "y"}.issubset(toolhead.get_status(sync.reactor.monotonic())["homed_axes"]):
            raise gcmd.error("Home X and Y before checking STEP/DIR synchronization")
        if not self.fault_monitor.enabled or self.faulted:
            raise gcmd.error("Enable the motor and clear drive faults first")
        try:
            sample = self._read_sync_checkpoint()
        except DriverError as exc:
            self._fail(gcmd, exc)
        if reference:
            sync.set_reference(sample)
            gcmd.respond_info("%s STEP/DIR command reference captured" % self.section)
            return
        result = sync.compare(sample)
        if sync.units_per_step is None:
            if not result["steps"] or not result["drive_units"]:
                raise gcmd.error("Move the selected motor before measuring its drive units per step")
            gcmd.respond_info("%s measured sync_units_per_step: %.12g"
                              % (self.section, result["drive_units"] / result["steps"]))
        elif result["matched"]:
            gcmd.respond_info("%s command targets match across %d steps (%.1f drive units difference)"
                              % (self.section, result["steps"], result["error_units"]))
        else:
            raise gcmd.error("%s command targets differ by %.1f drive units. Check STEP/DIR and rehome."
                             % (self.section, result["error_units"]))

    def cmd_DUMP_TMC(self, gcmd):
        fault = self.fault_monitor.last_fault
        try:
            self.status = self.tuning.snapshot()
            error_flags = self.tuning.tmcl.get(GENERAL_ERROR_FLAGS) & UINT32_MAX
        except DriverError as exc:
            if fault:
                gcmd.respond_info("%s\nCurrent UART diagnostics unavailable (%s)" % (fault, exc))
                return
            raise gcmd.error("%s: %s" % (self.section, exc)) from exc
        lines = ["%s parameters (position and velocity in drive units)" % self.section]
        lines.extend("%s: %s" % item for item in self.status.items())
        lines.append("general_error_flags: 0x%08x" % error_flags)
        lines.append("fault_pin_asserted: %d" % self.faulted)
        if fault:
            lines.append("last_fault: %s" % fault)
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
            elif action.startswith("motion_"):
                result = self.motion_tests.handle(action, request)
            elif action.startswith("foc_"):
                result = self._foc_tools(action, request)
            elif action.startswith("spi_"):
                result = self._spi_tools(action, request)
            elif action == "read":
                result = inspect_parameter(tmcl, request)
            elif action == "encoder":
                result = encoder_feedback(tmcl)
            elif action == "profile":
                result = {"settings": self.tuning.profile()}
            elif action == "trial_apply" and self.trials and self.trials.loop == "full":
                with self.printer.lookup_object("gcode").get_mutex():
                    trial = self.trials
                    if trial.id != request.get_str("id") or trial.state != "complete":
                        raise DriverError("No completed autotune is available")
                    self._wait_idle(request)
                    if self.faulted:
                        raise DriverError("Clear the drive fault before applying a profile")
                    result = {"settings": self._apply_autotune(trial)}
                    self.status = {}
            elif action in ("sensor", "apply", "trial_apply"):
                with self.printer.lookup_object("gcode").get_mutex():
                    values = request.get("settings", {})
                    if action == "trial_apply":
                        trial = self.trials
                        if not trial or trial.id != request.get_str("id") or trial.state != "complete":
                            raise DriverError("No completed trial recommendation is available")
                        if trial.loop == "all" and trial.settings:
                            original = trial.original_settings
                            values = trial.settings
                        elif trial.recommended:
                            names = trial.names()
                            original = dict(zip(names, (trial.results[0]["p"], trial.results[0]["i"])))
                            values = dict(zip(names, (trial.recommended["p"], trial.recommended["i"])))
                        else:
                            raise DriverError("No completed trial recommendation is available")
                        if (any(self.tuning.read_setting(name) != value for name, value in original.items())
                                or any(tmcl.get(ap) != value for ap, value in trial.conditions.items())):
                            raise DriverError("The drive settings changed since the trial. Run autotune again.")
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
                actual = self.tuning.tmcl.get(parameter)
                if name in I2T_SETTINGS:
                    actual &= UINT32_MAX
                elif name in LIVE_SETTINGS:
                    actual = signed_bits(actual, 24)
                if actual != encoded:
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
            "last_fault": self.fault_monitor.last_fault,
            "command_sync": self.command_sync.status(),
            "driver_status": dict(self.status),
            "pending_tuning": dict(self.tuning.pending),
        }


def load_config_prefix(config):
    return TMC9660(config)


def load_config(config):
    return Bench9660(config)
