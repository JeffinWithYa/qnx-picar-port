import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from lab.orchard_picar import center_camera, manual_action
from qnx_picar.hat import servo_ticks
from qnx_picar.sim import SimBus


class PiCarManualTests(unittest.TestCase):
    def setUp(self):
        self.args = SimpleNamespace(duty=55)
        self.check = Mock()

    @patch("lab.orchard_picar.control")
    def test_camera_steps_preserve_the_other_axis_and_respect_travel(self, control):
        for _ in range(8):
            manual_action(self.args, "pan_left", self.check)
            manual_action(self.args, "pan_up", self.check)
        self.assertEqual(self.args.manual_angles, {"pan": -90, "tilt": 65})
        manual_action(self.args, "pan_down", self.check)
        manual_action(self.args, "pan_right", self.check)
        self.assertEqual(self.args.manual_angles, {"pan": -75, "tilt": 50})
        center_camera(self.args)
        self.assertEqual(control.call_args_list[-2:], [
            call(self.args, "servo", "pan", 0), call(self.args, "servo", "tilt", 0)])
        self.assertEqual(self.args.manual_angles, {"pan": 0, "tilt": 0})

    @patch("lab.orchard_picar.control")
    def test_manual_center_tracks_each_axis_and_respects_interruption(self, control):
        self.args.manual_angles = {"pan": -90, "tilt": 65}
        def cancel_after_pan():
            if self.args.manual_angles["pan"] == 0:
                raise InterruptedError()
        with self.assertRaises(InterruptedError):
            manual_action(self.args, "center_camera", cancel_after_pan)
        control.assert_called_once_with(self.args, "servo", "pan", 0)
        self.assertEqual(self.args.manual_angles, {"pan": 0, "tilt": 65})
        control.reset_mock()
        self.assertEqual(manual_action(self.args, "center_camera", self.check), "Camera centered.")
        self.assertEqual(control.call_args_list, [
            call(self.args, "servo", "pan", 0), call(self.args, "servo", "tilt", 0)])
        self.assertEqual(self.args.manual_angles, {"pan": 0, "tilt": 0})
        manual_action(self.args, "pan_down", self.check)
        control.assert_called_with(self.args, "servo", "tilt", -15, check_running=self.check)

    @patch("lab.orchard_camera.time.sleep")
    def test_sweeps_use_only_the_selected_servo_and_hold_the_final_pose(self, _sleep):
        self.args.hardware, self.args.hat = False, "v4"
        self.args.config = Path("unused-simulated-config")
        for action, axis, first, last, reg in (
            ("sweep_horizontal", "pan", 90, -90, 0x20),
            ("sweep_vertical", "tilt", -35, 65, 0x21),
        ):
            with self.subTest(action=action):
                bus = SimBus()
                self.args.manual_angles = {"pan": 11, "tilt": 13}
                with patch("lab.orchard_picar.SimBus", return_value=bus):
                    manual_action(self.args, action, self.check)
                frames = [data for op, _, data in bus.trace if op == "send" and len(data) == 3
                          and 0x20 <= data[0] <= 0x2f]
                self.assertEqual({data[0] for data in frames}, {reg})
                pulses = [int.from_bytes(data[1:], "big") for data in frames]
                turn = pulses.index(servo_ticks(-first))
                self.assertGreater(turn, 0)
                self.assertEqual(pulses[-1], servo_ticks(-last))
                self.assertLessEqual(max(abs(a-b) for a,b in zip(pulses, pulses[1:])), 10)
                self.assertEqual(pulses[turn:], sorted(pulses[turn:], reverse=last > first))
                self.assertEqual(self.args.manual_angles, {"pan": 11, "tilt": 13} | {axis: last})

    @patch("lab.orchard_camera.time.sleep")
    def test_pause_halts_the_sweep_at_its_last_commanded_angle(self, _sleep):
        self.args.hardware, self.args.hat, self.args.config = False, "v4", Path("unused-simulated-config")
        self.args.manual_angles = {"pan": 90, "tilt": -5}
        bus = SimBus()
        def pause_mid_sweep():
            if self.args.manual_angles["pan"] < 50:
                raise InterruptedError()
        with patch("lab.orchard_picar.SimBus", return_value=bus), self.assertRaises(InterruptedError):
            manual_action(self.args, "sweep_horizontal", pause_mid_sweep)
        stopped = self.args.manual_angles["pan"]
        self.assertGreater(stopped, -90)
        self.assertEqual(self.args.manual_angles["tilt"], -5)
        self.assertEqual(int.from_bytes(bus.trace[-1][2][1:], "big"), servo_ticks(-stopped))
        with patch("lab.orchard_picar.control") as control:
            manual_action(self.args, "pan_left", self.check)
            control.assert_called_once_with(self.args, "servo", "pan", stopped-15, check_running=self.check)

    @patch("lab.orchard_picar.control", return_value="stop=time budget updates=13 left_pct=42.50 right_pct=34.00")
    def test_directions_and_donut_use_bounded_native_feedback(self, control):
        for action in ("left", "right", "forward"):
            result = manual_action(self.args, action, self.check)
            self.assertIn("42.5% left and 34% right", result)
            control.assert_called_with(self.args, "jog", action, check_running=self.check)
        control.return_value = "stop=cliff updates=0 left_pct=0.00 right_pct=0.00"
        self.assertIn("cliff", manual_action(self.args, "donut", self.check))
        control.assert_called_with(self.args, "donut", 100, 8.0, check_running=self.check, timeout=11.0)
        control.return_value = "stop=time budget updates=13 left_pct=0.00 right_pct=0.00"
        self.assertIn("stayed parked", manual_action(self.args, "forward", self.check))

    @patch("lab.orchard_picar.control", return_value="stop=time budget updates=94 left_pct=50.00 right_pct=35.00")
    def test_adjusted_donut_runs_once_with_time_to_report_its_stop(self, control):
        self.args.donut_seconds = 9.5
        result = manual_action(self.args, "donut", self.check)
        control.assert_called_once_with(self.args, "donut", 100, 9.5, check_running=self.check, timeout=12.5)
        self.assertIn("9.5-second donut", result)
        self.assertIn("50% left and 35% right", result)

    @patch("lab.orchard_picar.control", side_effect=[InterruptedError(), "zero duty requested"])
    def test_interrupted_motion_explicitly_stops_motors(self, control):
        with self.assertRaises(InterruptedError):
            manual_action(self.args, "donut", self.check)
        self.assertEqual(control.call_args, call(self.args, "stop"))
        control.reset_mock()
        self.check.side_effect = InterruptedError()
        with self.assertRaises(InterruptedError):
            manual_action(self.args, "forward", self.check)
        control.assert_not_called()
