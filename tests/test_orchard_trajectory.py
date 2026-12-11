import json
import sys
import time
import unittest
from contextlib import nullcontext
from threading import Event, get_ident
from types import SimpleNamespace
from unittest.mock import Mock, patch

from lab import orchard_circle as patrol
from lab import vision_agent


class TrajectoryTests(unittest.TestCase):
    plan = ("left", "right", "straight") * 4

    def setUp(self):
        self.args = SimpleNamespace(hardware=True, live_camera=object(), qwen_port=8088, duty=55)
        self.board = SimpleNamespace(role="picar", record=Mock(), check_running=lambda: None)
        token = patrol.runtime.set(self.board)
        self.addCleanup(patrol.runtime.reset, token)

    def test_samples_real_steering_plans_and_keeps_existing_queries_deterministic(self):
        response = Mock()
        response.read.return_value = json.dumps({"choices": [{"message": {"content": " ".join(self.plan)}}]}).encode()
        with patch.object(vision_agent, "urlopen", return_value=nullcontext(response)) as http:
            generated = patrol._choose_headings(8088, ("straight",))
            self.assertEqual(generated, self.plan)
            self.board.record.assert_called_with("action", "Qwen chose the next headings: " +
                                                 ", ".join(self.plan) + ".")
            payload = json.loads(http.call_args.args[0].data)
            self.assertGreater(payload["temperature"], 0)
            self.assertIn("straight", payload["grammar"])
            self.assertIn("last plan was straight", payload["messages"][0]["content"])
            vision_agent.chat(8088, [], 2)
            self.assertEqual(json.loads(http.call_args.args[0].data)["temperature"], 0)
        for result in ("left", "forward " * 12, "right " * 12):
            with self.subTest(result=result), patch.object(patrol, "chat", return_value={"content": result}):
                with self.assertRaises(ValueError):
                    patrol._choose_headings(8088, ())

    def test_steering_changes_and_renewals_use_one_child_pipe(self):
        headings = ("left", "straight", "straight", "right")
        route = SimpleNamespace(heading=Mock(side_effect=headings))
        source = ("import sys; "
                  "lines = [sys.stdin.readline().strip() for _ in range(4)]; "
                  "assert lines == ['left','straight','straight','right'], lines; "
                  "print('stop=cliff threshold updates=16 left_ticks=5 straight_ticks=10 right_ticks=1')")
        with patch.object(patrol, "control_command", return_value=[sys.executable, "-c", source]) as command:
            report = patrol._drive(self.args, Event(), lambda: None, route=route)
        self.assertIn("left_ticks=5", report)
        command.assert_called_once_with(self.args, "trajectory", self.args.duty)
        self.assertEqual([c.args[1] for c in self.board.record.call_args_list],
                         ["Qwen steering sent: left.", "Qwen steering sent: straight.", "Qwen steering sent: right."])

    def test_clearance_requires_four_new_ranges_at_or_above_25_cm(self):
        sonar = Mock(side_effect=["range_cm=19", "range_cm=25.1", "range_cm=29", "range_cm=24.9",
                                 "range_cm=25.0", "range_cm=27", "range_cm=34", "range_cm=26"])
        starts = []
        def drive(*args, route):
            starts.append(sonar.call_count)
            return "stop=obstacle updates=15" if len(starts) == 1 else "stop=cliff threshold updates=8"
        with (patch.object(patrol, "_drive", side_effect=drive),
              patch.object(patrol, "control", sonar), patch.object(patrol, "PING_INTERVAL", 0)):
            status = patrol._supervise_drive(self.args, Event(), lambda: None, route=object())
        self.assertIn("cliff", status)
        self.assertEqual(starts, [0, 8])

    def test_moving_echo_loss_waits_for_eight_healthy_parked_echoes(self):
        readings = [91, 92, "unavailable", 85, 86, 400, 70, 71, 72, 73, 74, 75, 76, 24.99,
                    25, 25.1, 42, 100, 33.84, 58, 34, 27]
        sonar = Mock(side_effect=[f"range_cm={cm}" for cm in readings])
        starts = []
        def drive(*args, route):
            starts.append(sonar.call_count)
            return "stop=no echo updates=153 min_cm=33.84" if len(starts) == 1 else "stop=supervisor closed updates=19"
        with (patch.object(patrol, "_drive", side_effect=drive),
              patch.object(patrol, "control", sonar), patch.object(patrol, "PING_INTERVAL", 0)):
            status = patrol._supervise_drive(self.args, Event(), lambda: None, route=object())
        self.assertIn("supervisor closed", status)
        self.assertEqual(starts, [0, len(readings)])
        self.assertTrue(any("8 consecutive" in c.args[1] for c in self.board.record.call_args_list))

    def test_legacy_circle_still_treats_moving_echo_loss_as_terminal(self):
        with (patch.object(patrol, "_drive", return_value="stop=no echo updates=153") as drive,
              patch.object(patrol, "control") as sonar):
            status = patrol._supervise_drive(self.args, Event(), lambda: None)
        self.assertIn("no echo", status)
        drive.assert_called_once()
        sonar.assert_not_called()

    def test_pause_while_reacquiring_sonar_prevents_a_restart(self):
        paused = Event()
        def check():
            if paused.is_set():
                raise InterruptedError("Pause")
        def ping(*args, check_running, timeout):
            paused.set()
            check_running()
        with (patch.object(patrol, "_drive", return_value="stop=no echo updates=153") as drive,
              patch.object(patrol, "control", side_effect=ping), patch.object(patrol, "PING_INTERVAL", 0)):
            with self.assertRaisesRegex(InterruptedError, "Pause"):
                patrol._supervise_drive(self.args, Event(), check, route=object())
        drive.assert_called_once()

    def test_changes_course_through_slow_vision_and_station_wait(self):
        phase = "initial"
        samples = {"vision": [], "ros": []}
        enough = {name: Event() for name in samples}
        done, parked = Event(), Event()
        owner = get_ident()
        second_plan = ("straight", "right", "left") * 4
        def drive(args, finish, check, *, route):
            try:
                while not done.is_set() and not finish.is_set():
                    check()
                    heading = route.heading()
                    key = phase
                    if key in samples:
                        samples[key].append(heading)
                        if len(samples[key]) >= 8:
                            enough[key].set()
                    finish.wait(.01)
            finally:
                parked.set()
            return "stop=control deadline updates=20"
        def detect(port, frame, check):
            nonlocal phase
            phase = "vision"
            self.assertTrue(enough["vision"].wait(3))
            check()
            return "left"
        def alert(*, check_running):
            nonlocal phase
            self.assertEqual(get_ident(), owner)
            phase = "ros"
            self.assertTrue(enough["ros"].wait(3))
            check_running()
            done.set()
            self.assertTrue(parked.wait(3))
            return "PiDog finished."

        with (patch.object(patrol, "_drive", side_effect=drive),
              patch.object(patrol, "HEADING_SECONDS", .004),
              patch.object(patrol, "_camera_frame", return_value=b"live"),
              patch.object(patrol, "_find_deer", side_effect=detect),
              patch.object(patrol, "pick_tool"), patch.object(patrol, "control") as stop,
              patch.object(patrol, "_choose_headings", side_effect=lambda _, prev: second_plan if prev else self.plan)
              as choose):
            sent = Event()
            result = patrol.run_trajectory(self.args, alert, lambda: None, handoff_sent=sent)
        self.assertIn("control deadline", result)
        self.assertTrue(sent.is_set())
        self.assertGreaterEqual(choose.call_count, 2)
        for items in samples.values():
            self.assertEqual(set(items), set(patrol.HEADINGS))
        stop.assert_called_once_with(self.args, "stop")

    def _run_timed_patrol(self, sent, detect, summon_after):
        done, parked = Event(), Event()
        owner = get_ident()
        alerts = []

        def drive(args, finish, check, *, route):
            try:
                deadline = time.monotonic() + 3
                while not done.is_set() and not finish.is_set():
                    if time.monotonic() > deadline:
                        return "stop=timeout updates=1"
                    check()
                    finish.wait(.01)
            finally:
                parked.set()
            return "stop=control deadline updates=20"

        def alert(*, check_running):
            self.assertEqual(get_ident(), owner)
            self.assertFalse(parked.is_set())
            alerts.append(time.monotonic())
            check_running()
            done.set()
            self.assertTrue(parked.wait(3))
            return "PiDog finished."

        with (patch.object(patrol, "_drive", side_effect=drive),
              patch.object(patrol, "_camera_frame", return_value=b"live"),
              patch.object(patrol, "_find_deer", side_effect=detect),
              patch.object(patrol, "pick_tool") as choose,
              patch.object(patrol, "control"),
              patch.object(patrol, "_choose_headings", return_value=self.plan)):
            result = patrol.run_trajectory(self.args, alert, lambda: None, handoff_sent=sent,
                                           summon_after=summon_after)
        return result, alerts, choose

    def test_demo_timer_summons_once_during_vision_without_a_deer(self):
        sent = Event()
        saw_vision = Event()

        def detect(port, frame, check):
            saw_vision.set()
            deadline = time.monotonic() + 2
            while time.monotonic() < deadline and not sent.is_set():
                check()
                time.sleep(.01)
            self.assertTrue(sent.is_set())
            return None

        started = time.monotonic()
        result, alerts, choose = self._run_timed_patrol(sent, detect, .25)
        self.assertIn("control deadline", result)
        self.assertEqual(len(alerts), 1)
        self.assertGreaterEqual(alerts[0] - started, .2)
        self.assertTrue(saw_vision.is_set())
        choose.assert_not_called()
        self.assertIn("call_pidog()", [call.args[1] for call in self.board.record.call_args_list])
        self.assertTrue(any("after 0.25 seconds" in call.args[1] for call in self.board.record.call_args_list))

        def detect_again(*_args):
            return "center"

        again = Mock()
        with (patch.object(patrol, "_drive", return_value="stop=supervisor closed updates=1"),
              patch.object(patrol, "_camera_frame", return_value=b"live"),
              patch.object(patrol, "_find_deer", side_effect=detect_again),
              patch.object(patrol, "pick_tool") as choose,
              patch.object(patrol, "control"),
              patch.object(patrol, "_choose_headings", return_value=self.plan)):
            patrol.run_trajectory(self.args, again, lambda: None, handoff_sent=sent, summon_after=0)
        again.assert_not_called()
        choose.assert_not_called()

    def test_demo_timer_waits_out_an_early_deer_confirmation(self):
        sent = Event()

        def detect(port, frame, check):
            deadline = time.monotonic() + 2
            while time.monotonic() < deadline and not sent.is_set():
                check()
                time.sleep(.01)
            # The handoff is sent while this vision call is still polling.
            self.assertTrue(sent.is_set())
            return "center"

        started = time.monotonic()
        _result, alerts, choose = self._run_timed_patrol(sent, detect, .25)
        self.assertEqual(len(alerts), 1)
        self.assertGreaterEqual(alerts[0] - started, .2)
        choose.assert_not_called()

    def test_model_failure_interrupts_active_work_and_reaps_drive(self):
        parked = Event()
        def drive(args, finish, check, *, route):
            try:
                while not finish.wait(.01):
                    check()
            finally:
                parked.set()
            return ""
        def wait_for_plan(port, frame, check):
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                check()
                time.sleep(.01)
            self.fail("refill failure was not propagated")
        with (patch.object(patrol, "_drive", side_effect=drive),
              patch.object(patrol, "_choose_headings", side_effect=[self.plan, ValueError("invalid plan")]),
              patch.object(patrol, "_camera_frame", return_value=b"live"),
              patch.object(patrol, "_find_deer", side_effect=wait_for_plan),
              patch.object(patrol, "control") as stop):
            with self.assertRaisesRegex(ValueError, "invalid plan"):
                patrol.run_trajectory(self.args, Mock(), lambda: None)
        stop.assert_called_once_with(self.args, "stop")
        self.assertTrue(parked.is_set())
