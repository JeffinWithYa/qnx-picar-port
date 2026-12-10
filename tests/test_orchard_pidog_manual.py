from contextlib import contextmanager
from unittest import TestCase
from unittest.mock import Mock, call, patch

from lab.orchard_station import InspectionStation


class ManualPiDogTests(TestCase):
    def setUp(self):
        self.body = Mock(HEAD={"left": [40, 0, 0], "right": [-40, 0, 0], "up": [0, 0, 20],
                               "down": [0, 0, -25], "ahead": [0, 0, 0]},
                         tilt_limit=25, clearance=50)
        self.body.dog.pitch = self.body.dog.roll = 0
        self.body._touch.return_value = None
        self.body._distance.return_value = 80
        self.running = Mock()
        self.release = Mock()

        @contextmanager
        def connection():
            try:
                yield self.body
            finally:
                self.release()

        self.open_body = Mock(side_effect=lambda *_: connection())
        self.station = InspectionStation(self.open_body)
        self.addCleanup(self.station.close)

    def press(self, action):
        return self.station.manual(action, self.running)

    def test_pan_and_tilt_keep_both_axes_on_the_same_body_and_reset_on_handoff(self):
        for action in ["pan_left"] * 3 + ["pan_up"] * 2:
            self.press(action)
        self.body._head.assert_called_with([40, 0, 20])
        for action in ["pan_right"] * 6 + ["pan_down"] * 4:
            self.press(action)
        self.body._head.assert_called_with([-40, 0, -25])
        self.open_body.assert_called_once_with(True, 50)
        self.station.close()
        self.release.assert_called_once()
        self.press("pan_right")
        self.body._head.assert_called_with([-15, 0, 0])

    def test_forward_levels_the_sonar_before_one_gait(self):
        self.press("pan_right")
        self.body.reset_mock()
        self.press("forward")
        calls = self.body.method_calls
        self.assertLess(calls.index(call._head([0, 0, 0])), calls.index(call._distance()))
        self.assertLess(calls.index(call._distance()), calls.index(call.walk("forward", 1)))
        self.body.walk.assert_called_once_with("forward", 1)
        self.press("pan_up")
        self.body._head.assert_called_with([0, 0, 15])

    def test_center_uses_the_body_neutral_and_tracks_both_axes_for_subsequent_pans(self):
        self.body.HEAD["ahead"] = [2, 0, -3]
        self.press("pan_right")
        self.press("pan_up")
        self.body._head.reset_mock()
        self.assertEqual(self.press("center_camera"), "Camera centered.")
        self.body._head.assert_called_once_with([2, 0, -3])
        self.press("pan_left")
        self.body._head.assert_called_with([17, 0, -3])
        self.press("pan_up")
        self.body._head.assert_called_with([17, 0, 12])
        self.body.set_posture.assert_not_called()
        self.body._distance.assert_not_called()

    def test_center_superseded_while_head_is_moving_releases_the_body(self):
        def interrupt(_pose):
            self.running.side_effect = InterruptedError("pause")
        self.body._head.side_effect = interrupt
        with self.assertRaises(InterruptedError):
            self.press("center_camera")
        self.body._head.assert_called_once_with(self.body.HEAD["ahead"])
        self.release.assert_called_once()

    def test_sweeps_cover_each_axis_in_order_and_hold_the_final_pose(self):
        # Use asymmetric limits to catch hard-coded endpoints or reversed axes.
        self.body.HEAD.update(right=[-32, 0, 0], left=[37, 0, 0], down=[0, 0, -21], up=[0, 0, 18])
        self.press("pan_up")
        self.press("pan_left")
        for action, axis, start, end, fixed_angle in (
                ("sweep_horizontal", 0, -32, 37, 15), ("sweep_vertical", 2, -21, 18, 37)):
            with self.subTest(action=action), patch("lab.orchard_camera.time.sleep"):
                self.body._head.reset_mock()
                self.press(action)
                poses = [c.args[0] for c in self.body._head.call_args_list]
                angles = [pose[axis] for pose in poses]
                self.assertTrue(all(pose[2-axis] == fixed_angle for pose in poses))
                self.assertTrue(all(start <= a <= end for a in angles))
                at_start = angles.index(start)
                self.assertEqual(angles[:at_start+1], sorted(angles[:at_start+1], reverse=True))
                self.assertGreater(len(set(angles[at_start:])), 5)
                self.assertEqual(angles[at_start:], sorted(angles[at_start:]))
                self.assertEqual(angles[-1], end)
        self.press("pan_right")
        self.body._head.assert_called_with([22, 0, 18])
        self.body.set_posture.assert_not_called()
        self.body.dog.do_action.assert_not_called()

    def test_interrupt_stops_sweep_before_submitting_another_pose(self):
        def interrupt_after_frame():
            if self.body._head.call_count >= 5:
                raise InterruptedError("pause")
        self.running.side_effect = interrupt_after_frame
        with patch("lab.orchard_camera.time.sleep"), self.assertRaises(InterruptedError):
            self.press("sweep_horizontal")
        self.assertEqual(self.body._head.call_count, 5)
        self.assertNotEqual(self.body._head.call_args.args[0], self.body.HEAD["left"])
        self.release.assert_called_once()

    def test_short_unstable_and_missing_echoes_hold_forward(self):
        for readings in ([50] * 3, [78, 52, 78], [None] * 3, [float("inf")] * 3):
            with self.subTest(readings=readings):
                self.body._distance.side_effect = readings
                self.assertIn("held", self.press("forward"))
                self.body.walk.assert_not_called()

    def test_turns_and_tricks_use_the_port_presets(self):
        self.press("left")
        self.press("right")
        self.assertEqual(self.body.turn.call_args_list, [call("left", 1), call("right", 1)])
        self.press("howl")
        self.press("push_ups")
        self.assertEqual(self.body.trick.call_args_list, [call("howl"), call("push_up"), call("push_up")])

    def test_handoff_during_push_ups_prevents_second_repetition_and_releases_body(self):
        def interrupt(_name):
            self.running.side_effect = InterruptedError("handoff")
        self.body.trick.side_effect = interrupt
        with self.assertRaises(InterruptedError):
            self.press("push_ups")
        self.body.trick.assert_called_once_with("push_up")
        self.release.assert_called_once()

    def test_tilt_or_touch_holds_motion(self):
        for touch, pitch in (("front pad", 0), (None, 40), (None, float("nan"))):
            with self.subTest(touch=touch, pitch=pitch):
                self.body._touch.return_value = touch
                self.body.dog.pitch = pitch
                self.assertIn("held", self.press("left"))
                self.body.turn.assert_not_called()

    def test_stale_or_unsupported_actions_do_not_open_the_servos(self):
        with self.assertRaises(ValueError):
            self.press("donut")
        self.running.side_effect = InterruptedError
        with self.assertRaises(InterruptedError):
            self.press("forward")
        self.open_body.assert_not_called()
