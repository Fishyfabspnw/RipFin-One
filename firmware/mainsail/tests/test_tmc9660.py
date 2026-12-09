from contextlib import nullcontext
import math
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from klippy.extras import tmc9660


def reply(operation, value, status=100):
    data = bytes((255, 1, status, operation)) + value.to_bytes(4, 'big', signed=True)
    return data + bytes((sum(data) & 255,))


class FakeDrive:
    def __init__(self, values=None):
        self.values = dict(values or {})
        self.writes = []
        self.ignore_write = None

    def get(self, parameter):
        return self.values.get(parameter, 0)

    def set(self, parameter, value):
        self.writes.append((parameter, value))
        if parameter != self.ignore_write:
            self.values[parameter] = value


def commissioned_drive(values=None):
    return FakeDrive({0: 2, 289: 0x00800000, **(values or {})})


class ProtocolTests(unittest.TestCase):
    def test_read_uses_adi_parameter_layout_and_signed_reply(self):
        def exchange(request):
            self.assertEqual(request, bytes.fromhex('01 06 23 10 00 00 00 00 3a'))
            return reply(6, -42)

        self.assertEqual(tmc9660.TMCL(exchange, 1, 255).get(0x123), -42)

    def test_write_checks_acknowledgement(self):
        def exchange(request):
            self.assertEqual(request, bytes.fromhex('01 05 5a 00 00 00 07 d0 37'))
            return reply(5, 2000)

        tmc9660.TMCL(exchange, 1, 255).set(90, 2000)

    def test_bad_checksum_wrong_address_and_wrong_operation_are_rejected(self):
        correct = reply(6, 42)
        wrong_address = bytes((254,)) + correct[1:8]
        wrong_address += bytes((sum(wrong_address) & 255,))
        for data in (correct[:-1], correct[:-1] + bytes((0,)),
                     wrong_address, reply(5, 42), reply(6, 42, status=4)):
            with self.subTest(reply=data.hex()), self.assertRaises(tmc9660.DriverError):
                tmc9660.TMCL(lambda request: data, 1, 255).get(205)


class ScopeTests(unittest.TestCase):
    def setUp(self):
        self.drive = commissioned_drive({104: 200, 105: -100, 106: 50, 107: 35})
        self.tuning = tmc9660.Tuning(self.drive, 16, {}, None)
        self.tuning.initialized = True

    def test_reads_target_and_actual_current_without_writing(self):
        self.assertEqual(self.tuning.sample("current"), {
            "target_torque_ma": 200, "actual_torque_ma": -100,
            "target_flux_ma": 50, "actual_flux_ma": 35,
        })
        self.assertEqual(self.drive.writes, [])

    def test_captures_channels_for_multiple_graphs_in_a_single_request(self):
        self.drive.values.update({70: -120, 125: 900, 296: 19500})
        sample = self.tuning.sample("all")
        self.assertEqual(sample["ramp_position"], -120)
        self.assertEqual(sample["actual_velocity"], 900)
        self.assertEqual(sample["actual_flux_ma"], 35)
        self.assertEqual(sample["chip_temperature_raw"], 19500)
        self.assertEqual(self.drive.writes, [])

    def test_rejects_unknown_groups_and_uninitialized_drive(self):
        with self.assertRaisesRegex(tmc9660.DriverError, "Unknown scope group"):
            self.tuning.sample("arbitrary")
        self.tuning.initialized = False
        with self.assertRaises(tmc9660.DriverError):
            self.tuning.sample("current")

    def test_scope_endpoint_timestamps_and_rate_limits_reads(self):
        driver = tmc9660.TMC9660.__new__(tmc9660.TMC9660)
        driver.tuning = self.tuning
        driver.sample_time = -math.inf
        driver.sampling = False
        timer = SimpleNamespace(monotonic=lambda: 17.0)
        driver.printer = SimpleNamespace(get_reactor=lambda: timer)
        replies = []
        request = SimpleNamespace(
            get_str=lambda name: "current", get=lambda name, default: default,
            error=ValueError, send=replies.append,
        )
        driver._handle_scope(request)
        self.assertEqual(replies[0]["time"], 17.0)
        self.assertEqual(replies[0]["values"]["actual_torque_ma"], -100)
        with self.assertRaisesRegex(ValueError, "Scope sample"):
            driver._handle_scope(request)
        self.assertEqual(len(replies), 1)

    def test_reads_extra_axis_parameters_and_validates_before_access(self):
        self.drive.values[334] = -42
        self.assertEqual(self.tuning.sample("velocity", [334])["ap_334"], -42)
        with self.assertRaisesRegex(tmc9660.DriverError, "axis parameters"):
            self.tuning.sample("velocity", [-1])
        with self.assertRaisesRegex(tmc9660.DriverError, "axis parameters"):
            self.tuning.sample("velocity", [True])
        self.assertEqual(self.drive.writes, [])


class RamDebugTests(unittest.TestCase):
    def setUp(self):
        self.commands = []
        self.now = 0.
        self.state = 1
        self.count = 0
        self.prescaler = 4
        self.debug = tmc9660.RamDebug(
            SimpleNamespace(ramdebug=self.command),
            SimpleNamespace(monotonic=lambda: self.now, mutex=nullcontext),
        )

    def command(self, command, value=0, bank=0):
        self.commands.append((command, bank, value))
        if command == 10:
            return {0: 4, 1: 4096, 2: 25000, 3: self.count, 4: self.prescaler}[value]
        if command == 1:
            self.count = value
        if command == 8:
            return self.state
        if command == 9:
            return value - 4095
        return 0

    def test_sample_read_uses_full_index_in_value_field(self):
        def exchange(request):
            self.assertEqual(request, bytes.fromhex('01 8e 09 00 00 00 0f ff a6'))
            return reply(142, -81)

        self.assertEqual(tmc9660.TMCL(exchange, 1, 255).ramdebug(9, 4095), -81)

    def test_capture_uses_total_slot_count_and_trigger_then_reads_frames(self):
        start = self.debug.start({
            "channels": [104, 105, 106, 107], "rate": 5000, "frames": 1024,
            "trigger": 1, "source": 105, "threshold": -250, "pretrigger": 256,
        })
        self.assertEqual(start["rate"], 5000)
        self.assertIn((1, 0, 4096), self.commands)
        self.assertIn((3, 0, 4), self.commands)
        self.assertIn((13, 0, 1024), self.commands)
        self.assertIn((4, 1, 104), self.commands)
        self.assertIn((5, 1, 105), self.commands)
        self.assertEqual(self.commands[-1], (7, 1, -250))
        self.assertEqual(self.debug.fetch(start["id"], 0)["state"], "armed")
        self.state = 3
        part = self.debug.fetch(start["id"], 0)
        self.assertEqual(part["state"], "downloading")
        self.assertEqual(len(part["rows"]), 16)
        self.assertEqual(part["rows"][0], [-4095, -4094, -4093, -4092])
        end = self.debug.fetch(start["id"], 1023)
        self.assertEqual(end["state"], "complete")
        self.assertEqual(end["rows"], [[-3, -2, -1, 0]])

    def test_invalid_requests_leave_active_capture_alone(self):
        settings = {"channels": [290], "rate": 25000, "frames": 128}
        capture = self.debug.start(settings)
        before = list(self.commands)
        with self.assertRaises(tmc9660.DriverError):
            self.debug.start({**settings, "channels": [False]})
        with self.assertRaises(tmc9660.DriverError):
            self.debug.fetch("previous", 0)
        self.debug.cancel("previous")
        self.assertEqual(self.commands, before)
        self.debug.cancel(capture["id"])
        self.assertEqual(self.commands[-1], (0, 0, 0))


class MotionPatternTests(unittest.TestCase):
    def test_pattern_matches_box_and_diagonals_with_return_to_start(self):
        result = tmc9660.xy_test_pattern((100., 90.), 40., (0., 0.), (200., 200.))
        self.assertEqual(result[:4], [(80., 70.), (120., 110.), (80., 110.), (120., 70.)])
        self.assertEqual(result[-1], (100., 90.))

    def test_pattern_rejects_out_of_bounds_moves_before_motion(self):
        with self.assertRaisesRegex(tmc9660.DriverError, "travel limits"):
            tmc9660.xy_test_pattern((5., 90.), 40., (0., 0.), (200., 200.))


class MotionTestCalculations(unittest.TestCase):
    def test_field_trial_reserves_flux_from_the_same_current_budget_for_both_runs(self):
        original = {5: 12000, 6: 1000, 7: 0, 308: 0, 310: 32767}
        baseline, candidate = tmc9660.field_weakening_profiles(original, 2, 11000, 600, 1000)
        self.assertEqual(baseline, {308: 0, 6: 800, 7: 600, 310: 11000})
        self.assertEqual(candidate, {308: 2, 6: 800, 7: 600, 310: 11000})
        with self.assertRaises(tmc9660.DriverError):
            tmc9660.field_weakening_profiles(original, 2, 12000, 600, 1000)
        with self.assertRaises(tmc9660.DriverError):
            tmc9660.field_weakening_profiles(original, 2, 11000, 1000, 1000)

    def test_corexy_trace_interpolates_independent_capture_times_and_keeps_error_sign(self):
        a = {"started_at": 10., "rate": 2., "rows": [[100, 100, 300], [110, 106, 310], [120, 116, 320]]}
        b = {"started_at": 9.75, "rate": 2., "rows": [[200, 200, 400], [210, 210, 420], [220, 220, 440]]}
        result = tmc9660.corexy_trace(a, b, (100, 205), (.1, .1), (10., 20.), 10., 10.75)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0][:5], (0., 10., 20., 10., 20.))
        for actual, expected in zip(result[1], (.5, 11., 20., 10.8, 19.8, 310, 430)):
            self.assertAlmostEqual(actual, expected)

    def test_drag_cells_require_a_steady_pass_in_each_direction(self):
        forward = [(0, 0, 4, 0, 4, 100, -150), (1, 10, 4, 10, 4, 100, -150),
                   (2, 20, 4, 20, 4, 200, 300)]
        reverse = [(0, 10, 4, 10, 4, -300, 450), (1, 0, 4, 0, 4, -300, 450),
                   (2, 0, 4, 0, 4, 2000, 2000)]
        self.assertEqual(tmc9660.drag_cells(forward, reverse, 0, 20, 4, 10, 2),
                         [{"column": 0, "x": 5., "y": 4, "a_ma": 200., "b_ma": 300.}])

    def test_axis_speed_comparison_requires_a_cruise_segment_and_tracking(self):
        rows = [[n * 100, n * 98, -40, 500] for n in range(11)]
        capture = {"started_at": 4., "rate": 10., "rows": rows}
        result = tmc9660.axis_motion_score(capture, .01, 4., 5., 10., .25)
        self.assertAlmostEqual(result["measured_speed"], 9.8)
        self.assertAlmostEqual(result["peak_error"], .2)
        self.assertTrue(result["tracked"])
        self.assertEqual((result["flux_ma"], result["peak_current_ma"]), (-40, 500))
        self.assertFalse(tmc9660.axis_motion_score(capture, .01, 4., 5., 20., .25)["tracked"])
        self.assertFalse(tmc9660.axis_motion_score(capture, .01, 4., 5., 10., .1)["tracked"])


class SetupToolsTests(unittest.TestCase):
    def test_autotune_restores_baseline_after_scoring_and_on_failure(self):
        drive = commissioned_drive({4: 5, 6: 2000, 93: 3, 127: 1000, 128: 80})
        worker = tmc9660.TMC9660.__new__(tmc9660.TMC9660)
        worker.tuning = tmc9660.Tuning(drive, 16, {}, None)
        toolhead = SimpleNamespace(get_position=lambda: [100., 100.])
        worker._pattern = lambda request, size, speed: (toolhead, [(120., 120.)], speed, 1000.)
        def score(*args):
            error = 8. if (drive.get(127), drive.get(128)) == (850, 80) else 10.
            return dict(rms=error, p95=error, peak=error, current=1000, travel=200)

        worker._gain_trial_motion = score
        trial = tmc9660.GainTrials("velocity")
        worker._test_gain_candidates(trial, None, 40., 75.)
        self.assertEqual((trial.recommended["p"], trial.recommended["i"], trial.recommended["rms"]),
                         (850, 80, 8.))
        self.assertEqual((drive.get(127), drive.get(128)), (1000, 80))

        def fail_during_candidate(*args):
            if drive.get(127) != 1000:
                raise tmc9660.DriverError("capture expired")
            return score()

        worker._gain_trial_motion = fail_during_candidate
        trial = tmc9660.GainTrials("velocity")
        with self.assertRaisesRegex(tmc9660.DriverError, "capture expired"):
            worker._test_gain_candidates(trial, None, 40., 75.)
        self.assertEqual((drive.get(127), drive.get(128)), (1000, 80))

    def test_script_upload_validates_every_frame_and_ends_download_on_failure(self):
        sent = []
        def exchange(frame):
            sent.append(frame[1])
            status = 101 if frame[1] == 6 else 4 if frame[1] == 28 else 100
            ap = frame[2] | ((frame[3] >> 4) << 8)
            value = 0x40000000 if frame[1] == 6 and ap == 289 else 0
            if frame[1] == 6 and ap in (4, 289):
                status = 100
            return reply(frame[1], value, status=status)

        tmcl = tmc9660.TMCL(exchange, 1, 255)
        with self.assertRaisesRegex(tmc9660.DriverError, "instruction"):
            tmcl.download_script([[242, 0, 0, 0]], lambda: None)
        self.assertEqual(sent, [])
        with self.assertRaisesRegex(tmc9660.DriverError, "script may be incomplete"):
            tmcl.download_script([[6, 290, 0, 0], [28, 0, 0, 0]], lambda: None)
        self.assertEqual(sent, [6, 6, 135, 132, 6, 28, 133])

    def test_autotune_gain_trials_stay_close_to_the_stable_baseline(self):
        self.assertEqual(tmc9660.gain_candidates(1000, 80),
                         [(1000, 80), (850, 80), (1150, 80), (1000, 68), (1000, 92)])
        self.assertEqual(tmc9660.gain_candidates(32767, 0)[-1], (27852, 0))
        with self.assertRaisesRegex(tmc9660.DriverError, "baseline"):
            tmc9660.gain_candidates(0, 10)

    def test_autotune_scores_the_motion_and_rejects_stationary_or_missing_feedback(self):
        rows = [(1000, 24), (3, 32), (4, 36), (0, 41), (900, 41)]
        self.assertAlmostEqual(tmc9660.score_gain_trial(rows, 1, 4), (25 / 3) ** .5)
        with self.assertRaisesRegex(tmc9660.DriverError, "motion"):
            tmc9660.score_gain_trial([(99, 42)] * 4, 0, 4)
        with self.assertRaisesRegex(tmc9660.DriverError, "motion"):
            tmc9660.score_gain_trial([(0, i) for i in range(4)], 0, 4)

    def test_bootloader_uses_published_crc_and_checks_reply_addresses(self):
        request = bytes.fromhex("55 01 00 00 00 00 01 1D")
        response = bytes.fromhex("FF 01 00 00 01 00 00 5C")
        self.assertEqual(tmc9660.boot_crc(request[:-1]), request[-1])
        sent = []

        def exchange(frame, length):
            sent.append((frame, length))
            return response[:-1] + bytes((tmc9660.boot_crc(response[:-1]),))

        bootloader = tmc9660.Bootloader(exchange, 1, 255)
        self.assertEqual(bootloader.request(0, 1), 0x10000)
        self.assertEqual(sent, [(request, 8)])
        bootloader.host = 254
        with self.assertRaisesRegex(tmc9660.DriverError, "address"):
            bootloader.request(0, 1)

    def test_register_read_encodes_high_offset_and_checks_reply(self):
        sent = []
        registers = tmc9660.RegisterMode(lambda frame: sent.append(frame) or reply(148, 0x544d0001), 1, 255)
        self.assertEqual(registers.read(2, 0x321), 0x544d0001)
        body = bytes.fromhex("01 94 21 62 00 00 00 00")
        self.assertEqual(sent, [body + bytes((sum(body) & 255,))])

    def test_boot_addon_image_checks_checksum_and_refuses_unexpected_address(self):
        def record(kind, addr, data):
            body = bytes((len(data),)) + addr.to_bytes(2, 'big') + bytes((kind,)) + data
            return ':' + (body + bytes((-sum(body) & 255,))).hex()

        image = bytes(8) + bytes.fromhex('23 45 03 00') + bytes(36)
        source = '\n'.join((record(2, 0, b'\x20\0'), record(0, 0xb3c0, image), record(1, 0, b'')))
        self.assertEqual(tmc9660.parse_addon_hex(source), (0x2b3c0, image))
        sparse = '\n'.join((record(2, 0, b'\x20\0'), record(0, 0xb3c0, image[:14]),
                            record(0, 0xb3d0, image[16:]), record(1, 0, b'')))
        self.assertEqual(tmc9660.parse_addon_hex(sparse), (0x2b3c0, image))
        with self.assertRaisesRegex(tmc9660.DriverError, "checksum"):
            tmc9660.parse_addon_hex(source[:-1] + '0')
        bootloader = tmc9660.Bootloader(None, 1, 255)
        requests = []
        bootloader.request = lambda cmd, value, **kwargs: requests.append((cmd, value)) or {0: {0: 0x544d0001, 5: 1, 6: 1024}.get(value, 0)}.get(cmd, 0)
        with self.assertRaisesRegex(tmc9660.DriverError, "SRAM address"):
            bootloader.load_addon(source)
        self.assertEqual(requests, [(0, 0), (0, 5), (0, 6)])

    def test_feedback_reports_quadrature_and_availability(self):
        drive = commissioned_drive({4: 5, 90: 2000, 91: 1, 92: 3, 93: 3,
                                    100: 16777212, 289: 0x20800000})
        state = tmc9660.encoder_feedback(drive)
        self.assertEqual(state["counts"], 2000)
        self.assertEqual(state["counter"], 16777212)
        self.assertTrue(state["available"])
        self.assertEqual(state["initialization"], 3)
        self.assertEqual(drive.writes, [])

    def test_as5047d_read_has_parity_and_restores_tmc_spi_settings(self):
        registers = {0x16: 0, 0x17: 0, 0x18: 0, 0x19: 0,
                     0x3ffc: 0x0173, 0x3ffd: 7030, 0x3ffe: 4096}

        class Sensor(FakeDrive):
            def set(self, parameter, value):
                super().set(parameter, value)
                if parameter == 189 and value == 1:
                    data = self.values[185]
                    frame = ((data & 255) << 8) | (data >> 8)
                    bits = bin(frame).count('1')
                    if bits % 2 or not frame & 0x4000:
                        raise AssertionError("Invalid AS5047D read frame")
                    response = registers[frame & 0x3fff]
                    response |= (bin(response).count('1') & 1) << 15
                    self.values[185] = ((response & 255) << 8) | (response >> 8)

        drive = Sensor({4: 0, 181: 200, 182: 5, 183: 4, 184: 2, 185: 55, 189: 0})
        old = {key: drive.get(key) for key in range(181, 186)}
        data = tmc9660.read_as5047d(drive)
        self.assertEqual(data["angle"], 90.)
        self.assertEqual(data["abi_counts"], 2000)
        self.assertEqual(data["agc"], 115)
        self.assertTrue(data["healthy"])
        self.assertEqual({key: drive.get(key) for key in range(181, 186)}, old)

    def test_profile_rolls_back_all_written_fields_on_failed_readback(self):
        drive = commissioned_drive({109: 100, 110: 21, 206: 1})
        tuning = tmc9660.Tuning(drive, 16, {}, None)
        tuning.initialized = True
        drive.ignore_write = 110
        with self.assertRaisesRegex(tmc9660.DriverError, "read back"):
            tuning.apply_profile({"torque_p": 101, "torque_i": 25})
        self.assertEqual(drive.get(109), 100)
        self.assertEqual(drive.get(110), 21)
        self.assertEqual(tuning.pending, {})


class TwoPhaseAutotuneTests(unittest.TestCase):
    def test_motor_type_is_checked_before_other_reads_or_writes(self):
        class OtherMotor(FakeDrive):
            def get(self, parameter):
                if parameter != tmc9660.MOTOR_TYPE:
                    raise AssertionError("Read other settings before checking the motor type")
                return super().get(parameter)

        for motor in (0, 1, 3):
            with self.subTest(motor=motor):
                drive = OtherMotor({0: motor})
                with self.assertRaisesRegex(tmc9660.DriverError, "AP0=2"):
                    tmc9660.stepper_tuning_snapshot(drive, 200)
                self.assertEqual(drive.writes, [])

    def test_register_scaling_uses_the_commissioned_two_phase_settings(self):
        drive = commissioned_drive({1: 50, 3: 20000, 113: 1, 114: 0, 115: 1, 135: 4, 153: 9})
        settings, timing = tmc9660.stepper_tuning_snapshot(drive, 200)
        self.assertEqual(settings[0], 2)
        self.assertEqual((timing["current_hz"], timing["velocity_hz"], timing["position_hz"]),
                         (20000, 4000, 2000))
        self.assertTrue(timing["separate_flux"])
        with self.assertRaisesRegex(tmc9660.DriverError, "AP1"):
            tmc9660.stepper_tuning_snapshot(drive, 400)
        drive.values[289] |= tmc9660.Y2_BRAKING
        with self.assertRaisesRegex(tmc9660.DriverError, "Y2"):
            tmc9660.stepper_tuning_snapshot(drive, 200)
        self.assertFalse(drive.writes)

    @staticmethod
    def flux_rows(peak, tau):
        pretrigger = [(0, 3, 200, 123400)] * 16
        return pretrigger + [(peak, round(3 + peak * (1. - math.exp(-n / tau))), 420, 123401)
                             for n in range(240)]

    def test_flux_score_checks_positive_and_negative_responses_and_regressions(self):
        for peak in (200, -200):
            with self.subTest(peak=peak):
                slow = tmc9660.measure_flux_capture(self.flux_rows(peak, 12), 4000, peak, 1500)
                fast = tmc9660.measure_flux_capture(self.flux_rows(peak, 4), 4000, peak, 1500)
                self.assertLess(tmc9660.gain_trial_rank(fast), tmc9660.gain_trial_rank(slow))
                self.assertLess(fast["settling_ms"], slow["settling_ms"])
                self.assertTrue(tmc9660.gain_trial_acceptable(fast, slow, 1500))
                self.assertFalse(tmc9660.gain_trial_acceptable(
                    {**fast, "settled": False, "overshoot_ma": 80}, slow, 1500))

    def test_bad_flux_capture_cannot_recommend_gains(self):
        rows = self.flux_rows(200, 6)
        for sample, error, message in [
            ((200, 25, 1501, 123401), tmc9660.DriverError, "current exceeded"),
            ((200, 25, 420, 123501), tmc9660.DriverError, "Motor moved"),
            ((0, 25, 420, 123401), tmc9660.InsufficientExcitation, "ended before"),
        ]:
            with self.subTest(message=message), self.assertRaisesRegex(error, message):
                tmc9660.measure_flux_capture(rows[:25] + [sample] + rows[26:], 4000, 200, 1500)

    def test_captured_encoder_wrap_is_not_a_large_move(self):
        rows = [(0, (1 << 31) - 2), (2, (1 << 31) - 1), (3, -(1 << 31))]
        with self.assertRaisesRegex(tmc9660.DriverError, "Encoder did not report motion"):
            tmc9660.score_gain_trial(rows, 0, len(rows))

    def test_flux_offset_is_restored_before_samples_are_downloaded(self):
        for peak in (200, -200):
            with self.subTest(peak=peak):
                drive = commissioned_drive()
                worker = tmc9660.TMC9660.__new__(tmc9660.TMC9660)
                worker.tuning = tmc9660.Tuning(drive, 16, {}, None)
                worker.motion_tests = SimpleNamespace(_check=lambda *args: None)
                clock = SimpleNamespace(monotonic=lambda: 0., pause=lambda time: None)
                worker.printer = SimpleNamespace(get_reactor=lambda: clock)
                requests = []
                def fetch(capture_id, offset):
                    if not drive.writes:
                        return {"state": "armed"}
                    self.assertEqual(drive.get(tmc9660.FLUX_OFFSET), 0)
                    return {"state": "complete", "rows": self.flux_rows(peak, 6),
                            "rate": 4000, "frames": 256}

                worker.ramdebug = SimpleNamespace(
                    start=lambda data: requests.append(data) or
                    {"id": "flux", "frames": 256, "pretrigger": 16, "rate": 4000},
                    fetch=fetch, cancel=lambda capture_id: requests.append(capture_id))
                trial = tmc9660.GainTrials("flux")
                measurement = worker._flux_pulse(trial, peak, 1500)
                self.assertTrue(measurement["settled"])
                self.assertEqual(drive.writes, [(120, peak), (120, 0)])
                self.assertEqual(requests[0]["trigger"], 1 if peak > 0 else 2)
                self.assertEqual(requests[-1], "flux")
                self.assertEqual(trial.waveform["loop"], "flux")

    def test_failed_flux_write_still_restores_zero_offset(self):
        class LostAcknowledgement(FakeDrive):
            def set(self, parameter, value):
                super().set(parameter, value)
                if parameter == 120 and value:
                    raise tmc9660.DriverError("lost flux acknowledgement")

        drive = LostAcknowledgement()
        worker = tmc9660.TMC9660.__new__(tmc9660.TMC9660)
        worker.tuning = tmc9660.Tuning(drive, 16, {}, None)
        worker.motion_tests = SimpleNamespace(_check=lambda *args: None)
        clock = SimpleNamespace(monotonic=lambda: 0., pause=lambda time: None)
        worker.printer = SimpleNamespace(get_reactor=lambda: clock)
        cancellations = []
        worker.ramdebug = SimpleNamespace(
            start=lambda data: {"id": "flux", "frames": 256, "pretrigger": 16, "rate": 4000},
            fetch=lambda *args: {"state": "armed"}, cancel=cancellations.append)
        with self.assertRaisesRegex(tmc9660.DriverError, "lost flux acknowledgement"):
            worker._flux_pulse(tmc9660.GainTrials("flux"), 200, 1500)
        self.assertEqual(drive.writes, [(120, 200), (120, 0)])
        self.assertEqual(cancellations, ["flux"])


class SerialAdapterTests(unittest.TestCase):
    def setUp(self):
        self.now = 0.
        self.events = {}
        reactor = SimpleNamespace(monotonic=lambda: self.now,
                                  pause=self.pause, mutex=nullcontext)
        printer = SimpleNamespace(get_reactor=lambda: reactor,
                                  register_event_handler=self.events.__setitem__)
        self.config = SimpleNamespace(get_printer=lambda: printer,
                                      getchoice=lambda key, choices, default:
                                      choices[default])

    def pause(self, waketime):
        self.now = waketime

    def test_uses_direct_port_and_collects_partial_reads_and_writes(self):
        writes = []
        response = reply(6, 42)
        chunks = iter((b'', response[:2], response[2:]))
        port = SimpleNamespace(write=lambda data: writes.append(data[:4]) or len(data[:4]),
                               read=lambda size: next(chunks),
                               reset_input_buffer=lambda: None,
                               close=lambda: None)
        with patch('serial.Serial', return_value=port) as serial_open:
            uart = tmc9660.UsbUart(self.config, '/dev/serial/by-id/tower-a')
            uart.connect()
            self.assertEqual(tmc9660.TMCL(uart.exchange, 1, 255).get(205), 42)
        serial_open.assert_called_once_with('/dev/serial/by-id/tower-a', 115200,
                                            timeout=0, write_timeout=0, exclusive=True)
        self.assertEqual(b''.join(writes), bytes.fromhex('01 06 cd 00 00 00 00 00 d4'))
        self.assertGreater(self.now, 0.)

    def test_timeout_closes_port_until_reinitialized(self):
        closed = []
        port = SimpleNamespace(write=len, read=lambda size: b'',
                               reset_input_buffer=lambda: None,
                               close=lambda: closed.append(True))
        with patch('serial.Serial', return_value=port) as serial_open:
            uart = tmc9660.UsbUart(self.config, '/dev/serial/by-id/tower-a')
            uart.connect()
            with self.assertRaisesRegex(tmc9660.DriverError, 'timed out'):
                tmc9660.TMCL(uart.exchange, 1, 255).get(205)
            with self.assertRaisesRegex(tmc9660.DriverError, 'INIT_TMC'):
                uart.exchange(bytes(9))
            self.assertEqual(closed, [True])
            uart.connect()
            self.events['klippy:disconnect']()
        self.assertEqual(serial_open.call_count, 2)
        self.assertEqual(closed, [True, True])
        self.assertLess(self.now, 0.3)


class TuningTests(unittest.TestCase):
    def test_init_sets_step_divider_before_arming_step_dir(self):
        drive = commissioned_drive()
        tuner = tmc9660.Tuning(drive, 16, {'torque_p': 50}, None)
        tuner.initialize()
        self.assertEqual(drive.writes, [(206, 0), (205, 4), (109, 50), (206, 1)])

    def test_init_keeps_step_dir_disabled_after_failed_readback(self):
        drive = commissioned_drive({206: 1})
        drive.ignore_write = 109
        tuner = tmc9660.Tuning(drive, 16, {'torque_p': 50}, None)
        with self.assertRaises(tmc9660.DriverError):
            tuner.initialize()
        self.assertEqual(drive.get(206), 0)
        self.assertFalse(tuner.initialized)

    def test_tune_requires_known_parameter_and_saves_only_confirmed_values(self):
        drive = commissioned_drive({109: 50})
        tuner = tmc9660.Tuning(drive, 16, {}, None)
        tuner.initialize()
        tuner.adjust('torque_p', 55)
        with self.assertRaises(tmc9660.DriverError):
            tuner.adjust('commutation_mode', 5)
        drive.ignore_write = 109
        with self.assertRaises(tmc9660.DriverError):
            tuner.adjust('torque_p', 60)
        self.assertEqual(tuner.pending, {'torque_p': 55})
        self.assertEqual(drive.get(109), 55)

    def test_current_is_converted_and_limited(self):
        drive = commissioned_drive()
        tuner = tmc9660.Tuning(drive, 16, {'run_current': 1.25}, 1.5)
        tuner.initialize()
        self.assertEqual(drive.get(6), round(1.25 * math.sqrt(2) * 1000))
        tuner.adjust('run_current', 1.4)
        with self.assertRaises(tmc9660.DriverError):
            tuner.adjust('run_current', 1.6)
        self.assertEqual(drive.get(6), round(1.4 * math.sqrt(2) * 1000))
        self.assertEqual(tuner.pending, {'run_current': 1.4})

    def test_initialization_only_accepts_a_commissioned_stepper_profile(self):
        drive = FakeDrive()
        tuner = tmc9660.Tuning(drive, 16, {}, None)
        with self.assertRaises(tmc9660.DriverError):
            tuner.initialize()
        self.assertEqual(drive.writes, [])

    def test_missing_boot_pinmux_cannot_arm_step_dir(self):
        drive = FakeDrive({0: 2})
        tuner = tmc9660.Tuning(drive, 16, {}, None)
        with self.assertRaises(tmc9660.DriverError):
            tuner.initialize()
        self.assertEqual(drive.writes, [])

    def test_combined_mode_keeps_saved_flux_gains_inactive(self):
        drive = commissioned_drive()
        tuner = tmc9660.Tuning(drive, 16, {'flux_p': 50}, None)
        tuner.initialize()
        self.assertNotIn((111, 50), drive.writes)
        with self.assertRaises(tmc9660.DriverError):
            tuner.adjust('flux_p', 50)


if __name__ == '__main__':
    unittest.main()
