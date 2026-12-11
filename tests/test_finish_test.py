import sys
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from lab.finish_test import travel_forward
from lab.orchard_station import visit


class SimulatedWalk:
    FORWARD, STRAIGHT = 1, 0
    LEG_STEP_WIDTH = 80
    LEG_STEP_HEIGHT = 20

    def __init__(self, *_):
        pass

    def get_coords(self):
        return [(self.LEG_STEP_WIDTH, self.LEG_STEP_HEIGHT)] * 49


class TestDistancePlan(unittest.TestCase):
    def setUp(self):
        self.body = Mock(tilt_limit=25)
        self.dog = self.body.dog
        self.dog.pitch = self.dog.roll = 0
        self.dog.legs_angle_calculation.side_effect = lambda coord: coord
        self.body._touch.return_value = None
        self.body.trick.return_value = "Howled once."
        self.pending_frames = []
        self.finished_frames = []
        self.dog.legs_move.side_effect = lambda frames, **_: self.pending_frames.extend(frames)
        self.dog.legs_stop.side_effect = self.pending_frames.clear
        self.dog.is_legs_done.side_effect = self.advance_driver
        self.body._distance.side_effect = AssertionError("Unexpected cached or terminal sonar read")
        self.enterContext(patch("lab.finish_test.time.sleep"))
        self.enterContext(patch.dict(sys.modules, {"pidog.walk": SimpleNamespace(Walk=SimulatedWalk)}))

    def advance_driver(self):
        self.finished_frames.extend(self.pending_frames[:5])
        del self.pending_frames[:5]
        return not self.pending_frames

    def travel(self, distance=125, start=135, **options):
        return travel_forward(self.body, distance, start, time.monotonic() + 30, **options)

    def test_125_cm_plan_queues_twelve_full_gaits_and_one_half_width_gait_in_one_call(self):
        result = self.travel()
        self.assertTrue(result.arrived, result.message)
        self.assertIn("estimated travel", result.message)
        expected = [(80, 20)] * (12 * 49) + [(40, 20)] * 49
        self.dog.legs_move.assert_called_once_with(expected, immediately=False, speed=97)
        self.assertEqual(self.finished_frames, expected)
        self.body._distance.assert_not_called()
        self.dog.read_distance.assert_not_called()
        self.dog.read_distance_fresh.assert_not_called()
        self.assertEqual(self.body.set_posture.call_args_list, [call("stand"), call("sit")])
        self.body.trick.assert_called_once_with("howl")

    def test_exact_cycles_and_partial_only_requests(self):
        for distance, expected in [(140, [(80, 20)] * (14 * 49)), (290, [(80, 20)] * (29 * 49)),
                                   (2.5, [(20, 20)] * 49)]:
            with self.subTest(distance=distance):
                self.finished_frames.clear()
                self.dog.legs_move.reset_mock()
                self.assertTrue(self.travel(distance, distance + 10).arrived)
                self.assertEqual(self.finished_frames, expected)
                self.dog.legs_move.assert_called_once()

    def test_zero_and_near_zero_travel_do_not_walk(self):
        for start in (10, 10.3, 12):
            with self.subTest(start=start):
                result = self.travel(round(start - 10, 1), start)
                self.assertTrue(result.arrived)
                self.assertIn("No walking gait issued", result.message)
                self.dog.legs_move.assert_not_called()

    def test_one_seated_capture_and_one_tool_drive_the_entire_sequence(self):
        events = []
        self.body.HEAD = {"ahead": [0, 0, 0]}
        self.body.settle = 0
        self.body.set_posture.side_effect = lambda pose: events.append(pose)
        self.body._head.side_effect = lambda *_: events.append("center")

        def capture(name, value):
            self.assertIn("sit", events)
            self.assertNotIn("stand", events)
            events.append(name)
            return value

        self.dog.read_distance_fresh.side_effect = lambda: capture("echo", 135)
        photo = Mock(side_effect=lambda: capture("photo", b"deer"))

        def recognize(port, frame, *args):
            self.assertEqual(frame, b"deer")
            return capture("vision", "REINDEER")

        def choose_tool(*args, **kwargs):
            self.assertIn("echo", events)
            self.assertIn("vision", events)
            events.append("tool")
            return {"tool_calls": [{"type": "function", "function": {
                "name": "travel_forward", "arguments": '{"distance_cm":125}'}}]}

        def queue(frames, **kwargs):
            events.append("walk")
            self.pending_frames.extend(frames)

        def howl(name):
            self.assertEqual(name, "howl")
            self.assertFalse(self.pending_frames)
            events.append(name)
            return "Howled once."

        self.dog.legs_move.side_effect = queue
        self.body.trick.side_effect = howl
        with (patch("lab.orchard_station.picture_answer", side_effect=recognize),
              patch("lab.orchard_station.chat", side_effect=choose_tool) as model):
            result = visit(self.body, photo, 8087, time.monotonic() + 30)
        self.assertTrue(result.arrived, result.message)
        self.assertEqual(events[:2], ["sit", "center"])
        self.assertEqual(events[events.index("tool"):], ["tool", "stand", "walk", "sit", "howl"])
        photo.assert_called_once_with()
        model.assert_called_once()
        self.dog.read_distance_fresh.assert_called_once_with()
        self.dog.read_distance.assert_not_called()
        self.body._distance.assert_not_called()
        self.dog.legs_move.assert_called_once()
        self.assertEqual(len(self.finished_frames), 13 * 49)

    def test_invalid_requests_do_not_issue_any_motion(self):
        for start, distance in [(300.01, 290.01), (135, 126), (12, -1), (9, 0),
                                (None, 0), (float("nan"), 0), (50, float("inf"))]:
            with self.subTest(start=start, distance=distance):
                self.assertFalse(self.travel(distance, start).arrived)
                self.dog.legs_move.assert_not_called()
                self.body.set_posture.assert_not_called()

    def test_expiry_touch_and_tilt_before_travel_do_not_queue_frames(self):
        self.assertFalse(travel_forward(self.body, 125, 135, time.monotonic()).arrived)
        self.dog.roll = 30
        self.assertIn("roll 30", self.travel().message)
        self.dog.roll = float("nan")
        self.assertIn("tilt", self.travel().message)
        self.dog.roll = 0
        self.body._touch.return_value = "front pad"
        self.assertIn("Touch detected on the front pad", self.travel().message)
        self.dog.legs_move.assert_not_called()

    def test_operator_interrupt_clears_remaining_frames(self):
        def interrupt_when_moving(_):
            if self.finished_frames:
                raise InterruptedError("Operator paused")
        with patch("lab.finish_test.time_left", side_effect=interrupt_when_moving):
            result = self.travel()
        self.assertFalse(result.arrived)
        self.assertIn("Operator paused", result.message)
        self.assertTrue(self.finished_frames)
        self.assertLess(len(self.finished_frames), 12 * 49)
        self.assertFalse(self.pending_frames)
        self.dog.legs_stop.assert_called_once()
        self.body._distance.assert_not_called()
        self.body.trick.assert_not_called()

    def test_driver_error_clears_remaining_frames(self):
        self.dog.is_legs_done.side_effect = OSError("driver failed")
        with self.assertRaisesRegex(OSError, "driver failed"):
            self.travel()
        self.dog.legs_stop.assert_called_once()
        self.assertFalse(self.pending_frames)
        self.body.trick.assert_not_called()

    def test_demo_records_sustained_roll_and_runs_the_whole_plan(self):
        self.dog.pitch, self.dog.roll = -9.72, 50.05948297825766
        with patch("builtins.print") as log, patch("lab.finish_test.emit") as feed:
            result = self.travel(log_tilt_only=True)
        self.assertTrue(result.arrived, result.message)
        self.assertEqual(len(self.finished_frames), 13 * 49)
        self.dog.legs_stop.assert_not_called()
        samples = [c.args[0].split(",") for c in log.call_args_list]
        self.assertGreater(len(samples), 100)
        self.assertTrue(all(row[0] == "IMU_SAMPLE" and float(row[1]) >= 0 and
                            list(map(float, row[2:])) == [self.dog.pitch, self.dog.roll] for row in samples))
        events = [c.args[1] for c in feed.call_args_list if c.args[0] == "imu"]
        self.assertEqual(len(events), 2)
        self.assertIn("exceeded 25", events[0])
        self.assertIn("peak pitch -9.7", events[-1])
        self.assertIn("peak roll 50.1", events[-1])
        self.assertIn(f"{len(samples)} samples, {len(samples)} over", events[-1])

    def test_demo_records_partial_and_missing_imu_values(self):
        del self.dog.roll
        self.dog.pitch = float("nan")
        def advance():
            self.dog.pitch = -12.5
            self.dog.roll = float("inf")
            return self.advance_driver()
        self.dog.is_legs_done.side_effect = advance
        with patch("builtins.print") as log, patch("lab.finish_test.emit") as feed:
            self.assertTrue(self.travel(log_tilt_only=True).arrived)
        samples = [c.args[0].split(",") for c in log.call_args_list]
        self.assertEqual(samples[0][2:], ["", ""])
        self.assertEqual(samples[-1][2:], ["-12.5", ""])
        events = [c.args[1] for c in feed.call_args_list if c.args[0] == "imu"]
        self.assertEqual(len(events), 2)
        self.assertIn("incomplete", events[0])
        self.assertIn("peak pitch -12.5", events[-1])
        self.assertIn("peak roll unavailable", events[-1])
        self.assertIn(f"0 over 25°, {len(samples)} incomplete", events[-1])

    def test_demo_emits_imu_summary_for_level_walk(self):
        with patch("builtins.print"), patch("lab.finish_test.emit") as feed:
            self.assertTrue(self.travel(10, 20, log_tilt_only=True).arrived)
        events = [c.args[1] for c in feed.call_args_list if c.args[0] == "imu"]
        self.assertEqual(len(events), 1)
        self.assertIn("peak roll 0.0", events[0])
        self.assertIn("0 over 25°, 0 incomplete", events[0])

    def test_demo_touch_cancels_queued_motion(self):
        self.dog.roll = 50.1
        self.body._touch.side_effect = lambda: "front pad" if self.finished_frames else None
        with patch("builtins.print"), patch("lab.finish_test.emit") as feed:
            result = self.travel(log_tilt_only=True)
        self.assertFalse(result.arrived)
        self.assertIn("front pad", result.message)
        self.dog.legs_stop.assert_called_once()
        self.assertFalse(self.pending_frames)
        self.assertIn("peak roll 50.1", feed.call_args.args[1])

    def test_demo_pause_cancels_queued_motion(self):
        def pause(_):
            if self.finished_frames:
                raise InterruptedError("Operator paused")
        self.dog.roll = 50.1
        with (patch("lab.finish_test.time_left", side_effect=pause), patch("builtins.print"),
              patch("lab.finish_test.emit")):
            result = self.travel(log_tilt_only=True)
        self.assertFalse(result.arrived)
        self.assertIn("Operator paused", result.message)
        self.dog.legs_stop.assert_called_once()
        self.assertFalse(self.pending_frames)
        self.body.trick.assert_not_called()
