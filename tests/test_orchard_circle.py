import sys
from concurrent.futures import Future
from contextlib import nullcontext
from threading import Condition, Event, get_ident
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from lab import orchard_circle as circle


class CircleTests(unittest.TestCase):
    def setUp(self):
        self.args = SimpleNamespace(hardware=True, live_camera=object(), qwen_port=8088, duty=55)
        self.board = SimpleNamespace(role="picar", record=Mock())
        token = circle.runtime.set(self.board)
        self.addCleanup(circle.runtime.reset, token)
        self.driving, self.parked = Event(), Event()

    def _motor(self, args, finish, check_running):
        self.driving.set()
        try:
            self.assertTrue(finish.wait(3))
        finally:
            self.parked.set()
        return "stop=supervisor closed updates=6"

    def _park(self, args, action):
        self.assertEqual((args, action), (self.args, "stop"))
        self.assertTrue(self.parked.is_set(), "Native circle must be reaped before issuing stop")

    def test_confirmation_uses_same_capture_and_handoff_runs_once_on_owner_thread(self):
        owner = get_ident()
        answers = ["NO", "YES", "UNSURE", "YES", "LEFT", "YES", "RIGHT"]
        tool = Mock(return_value="call_pidog")

        def alert(*, check_running):
            self.assertEqual(get_ident(), owner)
            self.assertFalse(self.parked.is_set())
            check_running()
            return "PiDog arrived and sat."

        handoff = Mock(side_effect=alert)
        sequence = iter(answers)
        frames = []

        def classify(port, frame, question, timeout, choices):
            frames.append(frame)
            answer = next(sequence, None)
            if answer is None:
                raise InterruptedError("Paused")
            return answer

        def fresh(args):
            if not frames:
                self.assertFalse(self.driving.is_set(), "capture the first scene before motor startup")
            else:
                self.assertTrue(self.driving.wait(3))
            return object()
        photo = Mock(side_effect=fresh)
        with (patch.object(circle, "control", side_effect=self._park) as stop,
              patch.object(circle, "_drive", side_effect=self._motor),
              patch.object(circle, "_camera_frame", photo),
              patch.object(circle, "picture_answer", side_effect=classify),
              patch.object(circle, "pick_tool", tool)):
            with self.assertRaisesRegex(InterruptedError, "Paused"):
                circle.run_circle(self.args, handoff, lambda: None)
        self.assertEqual(photo.call_count, 5)
        self.assertIsNot(frames[0], frames[1])
        self.assertIs(frames[1], frames[2])
        self.assertIs(frames[3], frames[4])
        self.assertIs(frames[5], frames[6])
        tool.assert_called_once()
        handoff.assert_called_once()
        stop.assert_called_once()
        self.assertIs(circle.runtime.get(), self.board)

    def test_leg_completed_during_inference_supplies_one_mid_leg_view_then_returns_to_live(self):
        cases = ((1, 65, 0, True), (46, 65, 0, False), (1, 0, 0, False), (1, 65, 2, False))
        for after_stop_s, duty, capture_lag, expect_moving in cases:
            with self.subTest(after_stop_s=after_stop_s, duty=duty, capture_lag=capture_lag):
                clock = [100.]
                blocked = Event()
                camera = self.args.live_camera = SimpleNamespace(condition=Condition(), jpeg=b"start",
                                                                  error=None, stamp=100.)
                mid_leg = b"moving-6"

                def motor(args, finish, poll):
                    for tick in range(1, 12):
                        clock[0] = 100. + tick
                        camera.stamp = clock[0] - capture_lag
                        camera.jpeg = mid_leg if tick == 6 else f"moving-{tick}".encode()
                        poll()
                    clock[0] = 111.2
                    camera.jpeg = b"wall"
                    return f"stop=obstacle updates=112 left_pct={duty} right_pct={duty}"

                def native(args, action, **kwargs):
                    if action == "sonar":
                        blocked.set()
                        return "range_cm=17.4"
                    self.assertEqual(action, "stop")

                frames = []
                def recognize(port, frame, question, timeout, choices):
                    frames.append(frame)
                    if frame == b"start":
                        self.assertTrue(blocked.wait(3))
                        clock[0] += after_stop_s
                        return "NO"
                    if frame is mid_leg:
                        return "YES" if choices[0] == "YES" else "CENTER"
                    self.assertEqual(frame, b"wall")
                    raise InterruptedError("Paused")

                with (patch.object(circle, "_drive", side_effect=motor) as drive,
                      patch.object(circle, "control", side_effect=native),
                      patch.object(circle, "time", SimpleNamespace(monotonic=lambda: clock[0])),
                      patch.object(circle, "PING_INTERVAL", .001),
                      patch.object(circle, "_camera_frame", side_effect=lambda _: camera.jpeg),
                      patch.object(circle, "picture_answer", side_effect=recognize),
                      patch.object(circle, "pick_tool")):
                    alert = Mock(return_value="PiDog finished.")
                    with self.assertRaisesRegex(InterruptedError, "Paused"):
                        circle.run_circle(self.args, alert, lambda: None)
                self.assertEqual(frames, [b"start", mid_leg, mid_leg, b"wall"] if expect_moving else
                                 [b"start", b"wall"])
                self.assertEqual(alert.call_count, int(expect_moving))
                drive.assert_called_once()

    def test_terminal_guard_parks_and_finishes_only_the_current_exposure_or_ros_call(self):
        for phase, present in (("inference", True), ("ros", True), ("inference", False)):
            with self.subTest(phase=phase, present=present):
                guard_fired, reported = Event(), Event()
                status = "stop=control deadline updates=8 range_cm=73.18"

                def drive(*_):
                    self.assertTrue(guard_fired.wait(3))
                    return status

                def record(kind, message):
                    if status in message:
                        self.assertEqual(kind, "result")
                        reported.set()

                def park_and_check(check):
                    guard_fired.set()
                    self.assertTrue(reported.wait(3), "Parked reason must be visible during the active call")
                    check()

                def model(port, frame, question, timeout, choices):
                    self.assertEqual(frame, b"first")
                    if choices[0] == "YES":
                        if phase == "inference":
                            park_and_check(circle.runtime.get().check_running)
                        return "YES" if present else "NO"
                    return "LEFT"

                def alert(*, check_running):
                    if phase == "ros":
                        park_and_check(check_running)
                    return "PiDog finished."

                self.board.record.side_effect = record
                with (patch.object(circle, "_drive", side_effect=drive) as motor,
                      patch.object(circle, "control") as stop,
                      patch.object(circle, "_camera_frame", side_effect=[b"first"]) as camera,
                      patch.object(circle, "picture_answer", side_effect=model),
                      patch.object(circle, "pick_tool") as choose):
                    handoff = Mock(side_effect=alert)
                    self.assertIn(status, circle.run_circle(self.args, handoff, lambda: None))
                    self.assertEqual(handoff.call_count, int(present))
                    self.assertEqual(choose.call_count, int(present))
                    camera.assert_called_once()
                    motor.assert_called_once()
                    stop.assert_called_once_with(self.args, "stop")

    def test_blocked_wheels_can_resume_during_confirmation_or_ros_without_second_handoff(self):
        for recover_during in ("confirmation", "ros"):
            with self.subTest(recover_during=recover_during):
                blocked, allow_clear, restarted, finished = Event(), Event(), Event(), Event()
                had_obstacle = False

                def drive(args, finish, check):
                    nonlocal had_obstacle
                    if not had_obstacle:
                        had_obstacle = True
                        return "stop=obstacle updates=7"
                    restarted.set()
                    self.assertTrue(finish.wait(3))
                    finished.set()
                    return ""

                def native(args, command, **kwargs):
                    if command == "stop":
                        self.assertTrue(finished.is_set())
                        return ""
                    self.assertEqual(command, "sonar")
                    self.assertFalse(restarted.is_set())
                    blocked.set()
                    self.assertTrue(allow_clear.wait(3))
                    kwargs["check_running"]()
                    return "range_cm=212.00"

                def wait_for_restart():
                    self.assertTrue(blocked.wait(3))
                    allow_clear.set()
                    self.assertTrue(restarted.wait(3))

                def classify(port, frame, question, timeout, choices):
                    if choices[0] == "YES":
                        return "YES"
                    if recover_during == "confirmation":
                        wait_for_restart()
                    return "CENTER"

                def notify(*, check_running):
                    if recover_during == "ros":
                        wait_for_restart()
                    check_running()
                    return "Dog finished the demo."

                with (patch.object(circle, "_drive", side_effect=drive) as motor,
                      patch.object(circle, "control", side_effect=native),
                      patch.object(circle, "PING_INTERVAL", .001),
                      patch.object(circle, "_camera_frame", side_effect=[b"first", InterruptedError("Paused")]),
                      patch.object(circle, "picture_answer", side_effect=classify),
                      patch.object(circle, "pick_tool") as choose):
                    alert = Mock(side_effect=notify)
                    with self.assertRaisesRegex(InterruptedError, "Paused"):
                        circle.run_circle(self.args, alert, lambda: None)
                    self.assertEqual(motor.call_count, 2)
                    choose.assert_called_once()
                    alert.assert_called_once()

    def test_stationary_recovery_requires_consecutive_clear_and_consistent_echoes(self):
        # Near, intermittent and jumpy echoes leave the wheels parked. After a
        # short failed restart the second release requires eight clear samples.
        echoes = [60, 61, 49, 60, 80, 60, 61, 62, 63] + [100]*8
        readings = iter(echoes)
        observed_at_start = []
        samples = 0
        def drive(*_):
            observed_at_start.append(samples)
            return "stop=cliff threshold updates=2" if len(observed_at_start) == 3 else "stop=obstacle updates=7"
        def read(args, command, **kwargs):
            nonlocal samples
            self.assertEqual(command, "sonar")
            samples += 1
            return f"range_cm={next(readings)}"
        with (patch.object(circle, "_drive", side_effect=drive),
              patch.object(circle, "control", side_effect=read),
              patch.object(circle, "PING_INTERVAL", 0)):
            self.assertIn("cliff", circle._supervise_drive(self.args, Event(), lambda: None))
        self.assertEqual(observed_at_start, [0, 9, 17])

    def test_far_background_echoes_resume_after_four_and_keep_short_restart_backoff(self):
        # The parked demo car alternated between distant surfaces in the room.
        cm = [85.96, 160.60, 152.22, 195.61, 161.25, 127.67, 190.43, 203.02,
              182.54, 162.11, 180.64, 153.78, 102.59, 194.12, 200.43, 207.85,
              160.30, 208.62, 219.17, 154.58, 220.49, 170.73, 165.12]
        sonar = Mock(side_effect=[f"range_cm={value}" for value in cm])
        reads_at_start = []
        def drive(*_):
            reads_at_start.append(sonar.call_count)
            return "stop=cliff threshold updates=2" if len(reads_at_start) == 3 else "stop=obstacle updates=7"
        with (patch.object(circle, "_drive", side_effect=drive),
              patch.object(circle, "control", sonar),
              patch.object(circle, "PING_INTERVAL", 0)):
            self.assertIn("cliff", circle._supervise_drive(self.args, Event(), lambda: None))
        self.assertEqual(reads_at_start, [0, 4, 12])

    def test_parked_echo_loss_and_short_ranges_require_an_entirely_new_clear_streak(self):
        samples = [90.2, 88, 89, "unavailable", "unavailable", 86, 86, 86,
                   17.46, 90, 91, 92, 0, 90, 91, 92, 93]
        read = Mock(side_effect=[f"range_cm={cm}" for cm in samples])
        starts = []
        def drive(*_):
            starts.append(read.call_count)
            return "stop=obstacle updates=54" if len(starts) == 1 else "stop=missing echo updates=6"
        with (patch.object(circle, "_drive", side_effect=drive),
              patch.object(circle, "control", read),
              patch.object(circle, "PING_INTERVAL", 0)):
            self.assertIn("missing echo", circle._supervise_drive(self.args, Event(), lambda: None))
        self.assertEqual(starts, [0, len(samples)])
        warnings = [c for c in self.board.record.call_args_list if "missed an echo" in c.args[1]]
        self.assertEqual(len(warnings), 1)

    def test_pause_preempts_stationary_sampling_through_missing_echoes(self):
        samples = ["range_cm=unavailable", "range_cm=unavailable", InterruptedError("Paused")]
        with (patch.object(circle, "_drive", return_value="stop=obstacle updates=2") as motor,
              patch.object(circle, "control", side_effect=samples),
              patch.object(circle, "PING_INTERVAL", 0)):
            with self.assertRaisesRegex(InterruptedError, "Paused"):
                circle._supervise_drive(self.args, Event(), lambda: None)
            motor.assert_called_once()

    def test_resuming_same_take_keeps_the_handoff_latch(self):
        sent = Event()
        sent.set()
        with (patch.object(circle, "_drive", side_effect=self._motor),
              patch.object(circle, "control"),
              patch.object(circle, "_camera_frame", return_value=b"live"),
              patch.object(circle, "_find_deer", side_effect=["center", InterruptedError("Paused")]),
              patch.object(circle, "pick_tool") as choose):
            alert = Mock()
            with self.assertRaisesRegex(InterruptedError, "Paused"):
                circle.run_circle(self.args, alert, lambda: None, handoff_sent=sent)
            choose.assert_not_called()
            alert.assert_not_called()

    def test_operator_preempts_inference_and_ros_after_a_terminal_guard(self):
        for phase in ("inference", "ros"):
            with self.subTest(phase=phase):
                drive = Future()
                worker = SimpleNamespace(submit=lambda *_: drive)
                cancelled = Event()
                def check_operator():
                    if cancelled.is_set():
                        raise InterruptedError("mode change")
                def pause_while_parked(check):
                    drive.set_result("stop=control deadline updates=10")
                    cancelled.set()
                    check()
                    self.fail("Operator cancellation was ignored")
                def detect(port, image, check):
                    if phase == "inference":
                        pause_while_parked(check)
                    return "center"
                with (patch.object(circle, "ThreadPoolExecutor", return_value=nullcontext(worker)),
                      patch.object(circle, "control") as stop,
                      patch.object(circle, "_camera_frame", return_value=b"deer"),
                      patch.object(circle, "_find_deer", side_effect=detect),
                      patch.object(circle, "pick_tool")):
                    alert = Mock(side_effect=lambda *, check_running: pause_while_parked(check_running))
                    with self.assertRaisesRegex(InterruptedError, "mode change"):
                        circle.run_circle(self.args, alert, check_operator)
                    self.assertEqual(alert.call_count, int(phase == "ros"))
                    stop.assert_called_once_with(self.args, "stop")

    def test_native_error_or_camera_error_stops_and_reaps_the_drive(self):
        def motor(*_):
            self.parked.set()
            raise OSError("native failed")
        def model(*_):
            self.assertTrue(self.parked.wait(3))
            for _ in range(50):
                circle.runtime.get().check_running()
                Event().wait(.005)
            self.fail("native error was not propagated")
        with (patch.object(circle, "_drive", side_effect=motor),
              patch.object(circle, "control", side_effect=self._park),
              patch.object(circle, "_camera_frame", return_value=b"first"),
              patch.object(circle, "_find_deer", side_effect=model)):
            with self.assertRaisesRegex(OSError, "native failed"):
                circle.run_circle(self.args, Mock(), lambda: None)
        with (patch.object(circle, "_drive") as motor,
              patch.object(circle, "control") as stop,
              patch.object(circle, "_camera_frame", side_effect=RuntimeError("camera failed"))):
            with self.assertRaisesRegex(RuntimeError, "camera failed"):
                circle.run_circle(self.args, Mock(), lambda: None)
            motor.assert_not_called()
            stop.assert_called_once_with(self.args, "stop")

    def test_guarded_native_process_receives_heartbeat_and_uses_eof_to_park(self):
        # A real local pipe and subprocess; the child simulates only the stdin protocol.
        code = ("import sys; assert sys.stdin.readline()=='beat\\n'; "
                "print('stop=obstacle updates=1 left_pct=0.0 right_pct=0.0',flush=True)")
        with patch.object(circle, "control_command", return_value=[sys.executable, "-B", "-c", code]) as cli:
            status = circle._drive(self.args, Event(), lambda: None)
        self.assertIn("stop=obstacle", status)
        cli.assert_called_once_with(self.args, "circle", self.args.duty)

        finish = Event()
        code = ("import sys; assert sys.stdin.readline()=='beat\\n'; "
                "assert not sys.stdin.read().strip(); print('stop=supervisor closed updates=1')")
        checks = 0
        def quit_after_beat():
            nonlocal checks
            checks += 1
            if checks == 3:
                finish.set()
        with patch.object(circle, "control_command", return_value=[sys.executable, "-B", "-c", code]):
            self.assertEqual(circle._drive(self.args, finish, quit_after_beat), "")


if __name__ == "__main__":
    unittest.main()
