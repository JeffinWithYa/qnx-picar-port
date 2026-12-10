import io
import json
import subprocess
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from lab.agent_mission import choose_intent, control


class AgentTests(unittest.TestCase):
    def test_marker_visibility_masks_the_approach_skill(self):
        with patch("lab.agent_mission.urlopen", return_value=io.BytesIO(b'{"content":"1"}')) as call:
            with self.assertRaisesRegex(ValueError, "unrecognized mission"):
                choose_intent(8081, "Approach the marker", {"visible": False})
        request = call.call_args.args[0]
        self.assertEqual(json.loads(request.data)["grammar"], 'root ::= "2" | "3"')

    def test_a_bounded_digit_selects_the_native_approach_skill(self):
        with patch("lab.agent_mission.urlopen", return_value=io.BytesIO(b'{"content":"1"}')):
            self.assertEqual(choose_intent(8081, "Approach the marker", {"visible": True}),
                             "APPROACH_AND_LOOK")


class ControllerWatchdogTests(unittest.TestCase):
    def setUp(self):
        self.args = SimpleNamespace(controller="picar-native", hardware=False, scenario="clear")
        popen = self.enterContext(patch("lab.agent_mission.subprocess.Popen"))
        self.process = popen.return_value.__enter__.return_value
        self.process.returncode = 0
        self.clock = self.enterContext(patch("lab.agent_mission.time.monotonic"))

    def test_extended_call_can_complete_across_the_default_deadline(self):
        # A poll beginning just before 8 seconds expires, then the controller exits normally.
        self.clock.side_effect = [0, 7.95, 8.05, 8.05]
        self.process.communicate.side_effect = [subprocess.TimeoutExpired("donut", .1), ("completed\n", "")]
        check_running = Mock()
        result = control(self.args, "donut", 100, check_running=check_running, timeout=11)
        self.assertEqual(result, "completed")
        self.assertEqual(self.process.communicate.call_args_list, [call(timeout=.1), call(timeout=.1)])
        self.assertEqual(check_running.call_count, 2)
        self.process.terminate.assert_not_called()

    def test_default_and_extended_calls_both_terminate_at_their_deadline(self):
        for options, deadline in (({}, 8), ({"timeout": 11}, 11)):
            with self.subTest(deadline=deadline):
                self.process.reset_mock()
                self.clock.side_effect = [0, deadline - .04, deadline]
                self.process.communicate.side_effect = [subprocess.TimeoutExpired("donut", .04), ("", "")]
                with self.assertRaises(subprocess.TimeoutExpired):
                    control(self.args, "donut", 100, check_running=Mock(), **options)
                self.assertAlmostEqual(self.process.communicate.call_args_list[0].kwargs["timeout"], .04)
                self.process.terminate.assert_called_once_with()
                self.process.kill.assert_not_called()

    def test_operator_can_still_interrupt_after_eight_seconds(self):
        self.clock.side_effect = [0, 7.95, 8.05]
        self.process.communicate.side_effect = [subprocess.TimeoutExpired("donut", .1),
                                                subprocess.TimeoutExpired("donut", .75), ("", "")]
        check_running = Mock(side_effect=[None, InterruptedError("Operator paused")])
        with self.assertRaisesRegex(InterruptedError, "Operator paused"):
            control(self.args, "donut", 100, check_running=check_running, timeout=11)
        self.process.terminate.assert_called_once_with()
        self.process.kill.assert_called_once_with()
        self.assertEqual(self.process.communicate.call_args_list, [call(timeout=.1), call(timeout=.75), call()])
