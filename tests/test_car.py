import errno
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

from picarx import Picarx
from qnx_picar.config import Settings
from qnx_picar.hat import RobotHat, measure_echo, servo_ticks
from qnx_picar.media import tone
from qnx_picar.navigation import line_angle, run_feedback
from qnx_picar.sim import SimBus


def last_pwm_writes(bus, count):
    return [data.hex() for op, *fields in bus.trace
            if op == "send" and len(data := fields[1]) == 3 and 0x20 <= data[0] <= 0x2f][-count:]


class CarTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.config = Path(temp.name) / "picar-x.conf"
        self.speed_file = Path(temp.name) / "speed-percent"
        speed_path = patch("qnx_picar.motors.SPEED_FILE", self.speed_file)
        speed_path.start()
        self.addCleanup(speed_path.stop)
        self.bus = SimBus(address=0x15)

    def car(self, revision="v5"):
        return Picarx(bus=self.bus, config=self.config, revision=revision)

    def test_constructor_and_sensors_do_not_write_pwm_or_motor_gpio(self):
        with self.car() as car:
            self.assertFalse(self.bus.trace)
            self.assertEqual(car.get_grayscale_data(), [2550, 780, 2570])
            self.assertEqual(car.get_line_status([2550, 780, 2570]), [1, 0, 1])
            self.assertFalse(car.get_cliff_status([2550, 780, 2570]))
            self.assertTrue(car.get_cliff_status([2550, 300, 2570]))
            self.assertEqual(car.get_distance(), 42)
            self.assertAlmostEqual(car.get_battery_voltage(), 7.736, places=3)
        self.assertEqual(last_pwm_writes(self.bus, 4), [])
        self.assertFalse(any(entry[0].startswith("gpio") for entry in self.bus.trace))

    def test_adc_combines_two_separate_bytes_and_address_probe(self):
        hat = RobotHat(self.bus)
        self.assertEqual(hat.adc(4), 3200)
        self.assertEqual(list(self.bus.trace), [
            ("send", 0x14, b"\x00"), ("send", 0x15, b"\x00"),
            ("send", 0x15, b"\x13\x00\x00"),
            ("recv", 0x15, 1, None), ("recv", 0x15, 1, None),
        ])

    def test_servo_registers_clamping_and_calibration(self):
        with self.car() as car:
            car.set_dir_servo_angle(100)
            self.assertEqual(car.dir_current_angle, 30)
            car.cam_pan_servo_calibrate(10)
            car.set_cam_pan_angle(30)
            car.set_cam_tilt_angle(-10)
        self.assertEqual(last_pwm_writes(self.bus, 4),
                         ["220177", "200149", "200105", "210149"])
        self.assertEqual(Settings(self.config).get("picarx_cam_pan_servo", None), 10)
        self.assertEqual([entry for entry in self.bus.trace if entry[0] == "send"
                          and entry[2][0] in (0x44, 0x40)],
                         [("send", 0x15, b"\x44\x0f\xff"), ("send", 0x15, b"\x40\x01\x5f")])
        self.assertEqual(servo_ticks(-90), 102)
        with self.assertRaises(ValueError):
            servo_ticks(float("nan"))

    def test_v4_motor_gpio_and_pwm_then_close_zero(self):
        with self.car("v4") as car:
            car.forward(25)
            pins = [entry for entry in self.bus.trace if entry[0] == "gpio-write"]
            self.assertEqual(pins[-2:], [("gpio-write", 23, False), ("gpio-write", 24, True)])
            self.assertEqual(last_pwm_writes(self.bus, 2), ["2d03ff", "2c03ff"])
        self.assertEqual(last_pwm_writes(self.bus, 2), ["2d0000", "2c0000"])

    def test_v5_motor_outputs_are_zeroed_before_reversal(self):
        with self.car() as car:
            car.forward(25)
            self.assertEqual(last_pwm_writes(self.bus, 4),
                             ["2d0000", "2c03ff", "2e0000", "2f03ff"])
            self.bus.trace.clear()
            car.backward(25)
            self.assertEqual(last_pwm_writes(self.bus, 8), [
                "2c0000", "2d0000", "2e0000", "2f0000",
                "2c0000", "2d03ff", "2f0000", "2e03ff",
            ])
            self.assertFalse(any(entry[0].startswith("gpio") for entry in self.bus.trace))
        self.assertEqual(last_pwm_writes(self.bus, 4),
                         ["2c0000", "2d0000", "2e0000", "2f0000"])

    def test_right_steering_slows_right_wheel(self):
        with self.car() as car:
            car.set_dir_servo_angle(20)
            car.forward(50)
            self.assertEqual(car.motors.commanded, (50.0, -40.0))

    def test_motor_bus_error_attempts_every_stop_write(self):
        with self.car() as car:
            car.forward(20)
            send = self.bus.send
            self.bus.trace.clear()

            def break_positive(address, data):
                if len(data) == 3 and data[0] == 0x2c and data[1:] != b"\x00\x00":
                    raise OSError(errno.EIO, "test motor transfer failed")
                send(address, data)

            with patch.object(self.bus, "send", side_effect=break_positive):
                with self.assertRaisesRegex(OSError, "test motor transfer failed"):
                    car.forward(30)
            self.assertEqual(last_pwm_writes(self.bus, 4),
                             ["2c0000", "2d0000", "2e0000", "2f0000"])
            with self.assertRaisesRegex(OSError, "faulted"):
                car.forward(30)

    def test_speed_update_and_restore_on_same_controller(self):
        for revision in ("v4", "v5"):
            with self.subTest(revision=revision), self.car(revision) as car:
                self.speed_file.write_bytes(b"100\n")
                car.forward(100)
                self.assertEqual(car.motors.commanded, (100, -100))
                car.stop()
                self.speed_file.write_bytes(b"50\r\n")
                car.backward(100)
                self.assertEqual(car.motors.commanded, (-50, 50))
                self.assertIn("2c07ff" if revision == "v4" else "2e07ff",
                              last_pwm_writes(self.bus, 4))
                car.set_dir_servo_angle(20)
                car.forward(100)
                self.assertEqual(car.motors.commanded, (50, -40))
                car.stop()
                self.speed_file.write_bytes(b"0\n")
                car.set_motor_speed(1, 100)
                self.assertEqual(car.motors.commanded, (0, 0))
                car.stop()
                self.speed_file.write_bytes(b"100\n")
                car.set_motor_speed(1, 100)
                self.assertEqual(car.motors.commanded, (100, 0))

    def test_invalid_speed_file_blocks_drive_and_allows_stop(self):
        with self.car("v4") as car:
            for value in (b"", b"-1", b"101", b"50\n100", b"50\x00", b"5.0"):
                self.speed_file.write_bytes(value)
                with self.assertRaisesRegex(ValueError, "speed limit"):
                    car.forward(100)
                car.stop(force=True)
                self.assertEqual(last_pwm_writes(self.bus, 2), ["2d0000", "2c0000"])

    def test_existing_config_keys_survive_changes(self):
        self.config.write_text("# original\npicarx_dir_servo = 5\nline_reference = [800, 800, 800]\n",
                               encoding="utf-8")
        with self.car() as car:
            self.assertEqual(car.dir_cali_val, 5)
            self.assertEqual(car.line_reference, [800, 800, 800])
            car.set_cliff_reference([300] * 3)
            car.motor_direction_calibrate(1, -1)
        with self.car() as car:
            self.assertEqual(car.cali_dir_value, [-1, 1])
            self.assertEqual(car.cliff_reference, [300, 300, 300])
        self.assertIn("# original", self.config.read_text(encoding="utf-8"))

    def test_missing_echo_stops_feedback_before_motion(self):
        self.bus.distance_cm = -1
        with self.car() as car:
            run_feedback(car, 20, 2, 25, follow_line=False)
        self.assertFalse(last_pwm_writes(self.bus, 4))

    def test_line_interpretation_rejects_lost_ambiguous_and_cliff(self):
        self.assertEqual(line_angle([0, 1, 1], False), -20)
        self.assertEqual(line_angle([1, 0, 0], False), 10)
        self.assertIsNone(line_angle([1, 1, 1], False))
        self.assertIsNone(line_angle([0, 1, 0], False))
        self.assertIsNone(line_angle([1, 0, 1], True))

    def test_audio_tone_format(self):
        path = self.config.with_suffix(".wav")
        tone(path)
        with wave.open(str(path), "rb") as wav:
            self.assertEqual((wav.getnchannels(), wav.getsampwidth(), wav.getframerate(),
                              wav.getnframes()), (1, 2, 16000, 3200))

    def test_echo_timeout_returns_idle_trigger(self):
        class Clock:
            value = 0

            def __call__(self):
                self.value += 0.00001
                return self.value

        self.bus.setup(27, output=True)
        self.bus.setup(22)
        self.assertEqual(measure_echo(self.bus, 27, 22, .001, clock=Clock(),
                                      pause=lambda _: None), -1.0)
        self.assertFalse(self.bus.pins[27])
