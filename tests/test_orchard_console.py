import json
from io import StringIO
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Event, Thread
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from lab.orchard_console import Board, ControlConflict, serve_board
from lab.orchard_dashboard import DashboardServer
from lab.orchard_node import (DEMO_SUMMON_SECONDS, dispatch, handle_control, inspection_frame,
                             inspection_runner, main, run_demo_stage)
from lab.orchard_patrol import describe_scene, runtime


class InspectionOptionsTests(unittest.TestCase):
    def test_model_patrol_can_resume_an_existing_handoff(self):
        argv = ["node", "picar", "--camera", "camera", "--qwen-port", "8088",
                "--start-paused", "--trajectory-patrol", "--continue-after-handoff"]
        with patch("sys.argv", argv), patch("lab.orchard_node.run") as run:
            main()
        args = run.call_args.args[0]
        self.assertTrue(args.trajectory_patrol and args.start_paused and args.continue_after_handoff)
        self.assertFalse(args.circle_patrol)

    def test_trajectory_options_reject_incompatible_patrols(self):
        for role, flags in (("pidog", ["--trajectory-patrol"]), ("picar", ["--continue-after-handoff"]),
                            ("picar", ["--trajectory-patrol", "--circle-patrol"]),
                            ("picar", ["--trajectory-patrol", "--first-leg-seconds", "1"])):
            argv = ["node", role, "--camera", "camera", "--qwen-port", "8088", *flags]
            with (self.subTest(argv=argv), patch("sys.argv", argv), patch("sys.stderr", new_callable=StringIO),
                  self.assertRaises(SystemExit) as rejected):
                main()
            self.assertEqual(rejected.exception.code, 2)

    def test_circle_patrol_can_start_paused_and_is_opt_in(self):
        common = ["node", "picar", "--camera", "camera", "--qwen-port", "8088", "--start-paused"]
        for flags, circle in [([], False), (["--circle-patrol"], True)]:
            with (self.subTest(flags=flags), patch("sys.argv", common + flags),
                  patch("lab.orchard_node.run") as run):
                main()
                args = run.call_args.args[0]
                self.assertTrue(args.start_paused)
                self.assertEqual(args.circle_patrol, circle)
                self.assertIsNone(args.first_leg_seconds)

    def test_circle_patrol_rejects_pidog_and_the_short_first_leg(self):
        for role, extra in [("pidog", []), ("picar", ["--first-leg-seconds", "1"])]:
            argv = ["node", role, "--camera", "camera", "--qwen-port", "8088",
                    "--start-paused", "--circle-patrol", *extra]
            with (self.subTest(role=role, extra=extra), patch("sys.argv", argv),
                  patch("sys.stderr", new_callable=StringIO), patch("lab.orchard_node.run") as run,
                  self.assertRaises(SystemExit) as rejected):
                main()
            self.assertEqual(rejected.exception.code, 2)
            run.assert_not_called()

    def test_log_tilt_only_requires_the_single_pidog_demo(self):
        common = ["--camera", "camera", "--qwen-port", "8087", "--log-tilt-only"]
        for role, options in (("pidog", []), ("pidog", ["--start-paused"]),
                              ("pidog", ["--test-finish-from-cm", "135"]), ("picar", ["--inspect-once"]),
                              ("picar", ["--inspect-on-handoff-once"]),
                              ("pidog", ["--inspect-on-handoff-once", "--inspect-once"]),
                              ("pidog", ["--inspect-on-handoff-once", "--test-finish-from-cm", "135"])):
            with (self.subTest(role=role, options=options), patch("sys.argv", ["node", role, *common, *options]),
                  patch("sys.stderr", new_callable=StringIO), patch("lab.orchard_node.run") as run,
                  self.assertRaises(SystemExit) as rejected):
                main()
            self.assertEqual(rejected.exception.code, 2)
            run.assert_not_called()
        with (patch("sys.argv", ["node", "pidog", *common, "--inspect-once"]),
              patch("lab.orchard_node.run") as run):
            main()
        args = run.call_args.args[0]
        self.assertTrue(args.inspect_once and args.log_tilt_only)

    def test_handoff_can_be_staged_paused_without_starting_an_inspection(self):
        with (patch("sys.argv", ["node", "pidog", "--camera", "camera", "--qwen-port", "8087",
                                "--inspect-on-handoff-once", "--log-tilt-only", "--start-paused"]),
              patch("lab.orchard_node.run") as run):
            main()
        args = run.call_args.args[0]
        self.assertTrue(args.start_paused and args.inspect_on_handoff_once and args.log_tilt_only)
        self.assertFalse(args.inspect_once)

    def test_only_first_eligible_handoff_uses_override_and_pauses(self):
        board, station = Board("pidog", None), Mock()
        visit = inspection_runner(board, station, SimpleNamespace(
            inspect_on_handoff_once=True, log_tilt_only=True, qwen_port=8087))
        board.paused = True
        self.assertFalse(visit(handoff=True).arrived)
        board.resume()
        board.request_mode("manual")
        self.assertFalse(visit(handoff=True).arrived)
        board.finish_mode_change("manual")
        self.assertFalse(visit(handoff=True).arrived)
        station.inspect.assert_not_called()
        board.request_mode("agent")
        board.finish_mode_change("agent")
        visit()  # Ordinary dashboard request.
        self.assertFalse(station.inspect.call_args.kwargs["log_tilt_only"])
        self.assertFalse(board.paused)
        visit(handoff=True)
        self.assertTrue(station.inspect.call_args.kwargs["log_tilt_only"])
        self.assertTrue(board.paused)
        board.resume()
        self.assertFalse(visit(handoff=True).arrived)
        self.assertEqual(station.inspect.call_count, 2)
        visit()
        self.assertFalse(station.inspect.call_args.kwargs["log_tilt_only"])

    def test_failed_handoff_consumes_arm_and_ordinary_handoffs_remain_repeatable(self):
        board, station = Board("pidog", None), Mock()
        station.inspect.side_effect = RuntimeError("camera disconnected")
        args = SimpleNamespace(inspect_on_handoff_once=True, log_tilt_only=False, qwen_port=8087)
        visit = inspection_runner(board, station, args)
        with self.assertRaisesRegex(RuntimeError, "camera disconnected"):
            visit(handoff=True)
        self.assertTrue(board.paused)
        board.resume()
        self.assertFalse(visit(handoff=True).arrived)
        station.inspect.assert_called_once()
        station.inspect.side_effect = None
        args.inspect_on_handoff_once = False
        ordinary = inspection_runner(board, station, args)
        ordinary(handoff=True)
        ordinary(handoff=True)
        self.assertFalse(station.inspect.call_args.kwargs["log_tilt_only"])
        self.assertEqual(station.inspect.call_count, 3)
        self.assertFalse(board.paused)


class DashboardTunnelTests(unittest.TestCase):
    def test_reconnects_only_the_lost_robot_after_backoff(self):
        car, dog, new_dog = Mock(), Mock(), Mock()
        car.poll.return_value = new_dog.poll.return_value = None
        dog.poll.return_value = None
        with DashboardServer(("127.0.0.1", 0), {"picar":"car", "pidog":"dog"}) as server:
            with (patch("lab.orchard_dashboard.subprocess.Popen", side_effect=[car, dog, new_dog]) as start,
                  patch("lab.orchard_dashboard.time.monotonic", side_effect=[1, 3, 10, 11])):
                server.service_actions()
                dog.poll.return_value = 255
                server.service_actions()
                self.assertEqual(start.call_count, 2)
                server.service_actions()
                server.service_actions()
                self.assertEqual([c.args[0][-1] for c in start.call_args_list], ["car", "dog", "dog"])
        car.terminate.assert_called_once()
        new_dog.terminate.assert_called_once()


class DashboardControlTests(unittest.TestCase):
    def setUp(self):
        self.boards = {}
        ports = {}
        for role in ("picar", "pidog"):
            board = self.boards[role] = Board(role, SimpleNamespace(sequence=0, stamp=0, error=None))
            server = serve_board(board, 0)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            ports[role] = server.server_port
        self.enterContext(patch.dict("lab.orchard_dashboard.PORTS", ports))
        dashboard = self.enterContext(DashboardServer(("127.0.0.1", 0), {}))
        Thread(target=dashboard.serve_forever, daemon=True).start()
        self.addCleanup(dashboard.shutdown)
        self.base = f"http://127.0.0.1:{dashboard.server_port}"

    def request(self, role, route, **payload):
        data = json.dumps(payload).encode() if payload else None
        req = Request(f"{self.base}/api/{role}/{route}", data,
                      {"Origin": self.base, "X-Orchard-Command": "1", "Content-Type": "application/json"})
        with urlopen(req, timeout=3) as response:
            return json.load(response)

    def rejected(self, status, role, route, **payload):
        with self.assertRaises(HTTPError) as caught:
            self.request(role, route, **payload)
        with caught.exception as response:
            self.assertEqual(response.code, status)
            self.assertTrue(json.load(response)["error"])

    def test_full_button_rearms_both_once_per_take_and_rejects_duplicate_clicks(self):
        car, dog = self.boards["picar"], self.boards["pidog"]
        car.demo_stages = ("full", "patrol", "detect", "handoff")
        for board in (car, dog):
            board.paused = True
            board.record("state", "Paused")
        args = SimpleNamespace(inspect_on_handoff_once=True, log_tilt_only=True, qwen_port=8087)
        station = Mock()
        visit = inspection_runner(dog, station, args)
        sent = Event()
        sent.set()  # Start after a previous successful take.

        def simulate_patrol(_args, notify, check, *, handoff_sent, summon_after):
            check()
            self.assertFalse(handoff_sent.is_set())
            self.assertEqual(summon_after, DEMO_SUMMON_SECONDS)
            handoff_sent.set()
            notify()
            self.assertTrue(dog.paused)
            dog.record("state", dog.idle_status())
            return "Patrol finished"

        for _ in range(2):
            self.assertTrue(self.request("pidog", "state")["demo_arm_ready"])
            self.assertTrue(self.request("picar", "demo", stage="full")["accepted"])
            self.rejected(409, "picar", "demo", stage="full")
            self.assertEqual(car.take(), ("demo", "full"))
            self.rejected(409, "picar", "demo", stage="patrol")
            with patch("lab.orchard_circle.run_trajectory", side_effect=simulate_patrol):
                run_demo_stage("full", car, args, None, None, lambda **_: dog.arm_handoff(),
                               lambda: visit(handoff=True), sent)
            car.demo_busy = False
            car.paused = True
            car.record("state", "Paused")
        self.assertEqual(station.inspect.call_count, 2)
        self.assertTrue(station.inspect.call_args.kwargs["log_tilt_only"])
        self.rejected(400, "picar", "demo", stage="howl")
        self.request("picar", "demo", stage="detect")
        self.request("picar", "command", text="pause")
        self.assertEqual(car.take(), ("pause", "pause"))
        self.assertIsNone(car.take())

    def test_isolated_demo_stages_use_the_selected_hardware_path(self):
        car, dog = self.boards["picar"], self.boards["pidog"]
        args = SimpleNamespace(qwen_port=8088, log_tilt_only=True, live_camera=Mock(sequence=8))
        args.live_camera.wait.return_value = (9, b"fresh frame")
        arm, notify, visit, station, sent = Mock(), Mock(), Mock(), Mock(), Event()
        with patch("lab.orchard_circle._find_deer", return_value="left") as detect:
            self.assertIn("left", run_demo_stage("detect", car, args, None, None, arm, notify, sent))
            detect.assert_called_once_with(8088, b"fresh frame", car.check_running)
        with patch("lab.orchard_circle.run_trajectory") as patrol:
            run_demo_stage("patrol", car, args, None, None, arm, notify, sent)
            self.assertTrue(patrol.call_args.kwargs["handoff_sent"].is_set())
            self.assertIsNone(patrol.call_args.kwargs["summon_after"])
        arm.assert_not_called()
        notify.assert_not_called()
        run_demo_stage("handoff", car, args, None, None, arm, notify, sent)
        arm.assert_called_once()
        notify.assert_called_once()
        run_demo_stage("howl", dog, args, station, visit, None, None, sent)
        station.manual.assert_called_once_with("howl", dog.check_running)
        visit.assert_not_called()
        run_demo_stage("inspect", dog, args, station, visit, None, None, sent)
        visit.assert_called_once_with(log_tilt_only=True)

    def test_failed_arm_never_starts_the_patrol(self):
        car = self.boards["picar"]
        with patch("lab.orchard_circle.run_trajectory") as patrol:
            with self.assertRaisesRegex(RuntimeError, "offline"):
                run_demo_stage("full", car, None, None, None, Mock(side_effect=RuntimeError("offline")),
                               Mock(), Event())
            patrol.assert_not_called()

    def test_manual_routes_reach_only_the_selected_actuator_and_bypass_the_model(self):
        args, station = SimpleNamespace(), Mock()
        station.manual.return_value = "Done"
        self.enterContext(patch("lab.orchard_node.control"))
        self.enterContext(patch("lab.orchard_node.chat", side_effect=AssertionError("Unexpected inference")))
        car_action = self.enterContext(patch("lab.orchard_node.orchard_picar.manual_action", return_value="Done"))
        common = ("pan_left", "pan_right", "pan_up", "pan_down", "sweep_horizontal", "sweep_vertical",
                  "center_camera", "left", "right", "forward")
        for role, specific, unsupported in (("picar", ("donut",), ("howl", "push_ups")),
                                            ("pidog", ("howl", "push_ups"), ("donut",))):
            board = self.boards[role]
            body = station if role == "pidog" else None
            self.rejected(409, role, "manual", action="forward")
            self.assertTrue(self.request(role, "mode", mode="manual")["accepted"])
            state = self.request(role, "state")
            self.assertEqual((state["mode"], state["requested_mode"]), ("agent", "manual"))
            self.rejected(409, role, "manual", action="forward")
            self.rejected(409, role, "command", text="patrol")
            handle_control(board, args, body, *board.take())
            state = self.request(role, "state")
            self.assertEqual((state["mode"], state["requested_mode"]), ("manual", "manual"))
            for action in unsupported:
                self.rejected(400, role, "manual", action=action)
            for action in common + specific:
                with self.subTest(role=role, action=action):
                    reply = self.request(role, "manual", action=action)
                    self.assertEqual((reply["accepted"], reply["robot"]), (True, role))
                    entry = board.take()
                    self.assertEqual(entry, ("manual", action))
                    handle_control(board, args, body, *entry)
                    if role == "pidog":
                        station.manual.assert_called_with(action, board.check_running)
                    else:
                        car_action.assert_called_with(args, action, board.check_running)
            self.assertFalse(self.request(role, "state")["manual_busy"])
        self.assertEqual(car_action.call_count, len(common) + 1)
        self.assertEqual(station.manual.call_count, len(common) + 2)

    def test_pause_discards_queued_click_and_interrupts_an_active_click(self):
        car = self.boards["picar"]
        self.request("picar", "mode", mode="manual")
        with patch("lab.orchard_node.control") as motor:
            handle_control(car, None, None, *car.take())
            for active in (False, True):
                with self.subTest(active=active):
                    self.request("picar", "manual", action="donut")
                    if active:
                        self.assertEqual(car.take(), ("manual", "donut"))
                    self.assertTrue(self.request("picar", "state")["manual_busy"])
                    self.rejected(409, "picar", "manual", action="forward")
                    self.request("picar", "command", text="pause")
                    self.rejected(409, "picar", "manual", action="forward")
                    self.request("picar", "command", text="resume")
                    with self.assertRaises(InterruptedError):
                        car.check_running()
                    if active:
                        car.finish_manual()
                    self.assertFalse(self.request("picar", "state")["manual_busy"])
                    self.assertEqual(car.take(), ("pause", "pause"))
                    handle_control(car, None, None, "pause", "pause")
                    motor.assert_called_with(None, "stop")
                    self.assertTrue(car.paused)
                    self.assertEqual(car.take(), ("resume", "resume"))
                    handle_control(car, None, None, "resume", "resume")
                    self.assertFalse(car.paused)
                    self.assertIsNone(car.take())
        self.assertEqual(self.request("pidog", "state")["mode"], "agent")


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.board = Board("pidog", SimpleNamespace(sequence=0, stamp=0, error=None))
        self.station = Mock()

    def test_mode_switch_cancels_old_work_and_preserves_an_operator_pause(self):
        board = self.board
        board.submit("inspect")
        board.request_mode("manual")
        with self.assertRaises(InterruptedError):
            board.take(agent_checkpoint=True)
        handle_control(board, None, self.station, *board.take())
        self.assertIsNone(board.take())
        for active in (False, True):
            with self.subTest(active=active):
                board.submit_manual("howl")
                if active:
                    self.assertEqual(board.take(), ("manual", "howl"))
                board.request_mode("agent")
                with self.assertRaises(InterruptedError):
                    board.check_running()
                if active:
                    board.finish_manual()
                board.submit("pause", pause=True)
                handle_control(board, None, self.station, *board.take())
                self.assertEqual(board.mode, "agent")
                self.assertTrue(board.paused)
                handle_control(board, None, self.station, *board.take())
                self.assertIsNone(board.take())
                board.request_mode("manual")
                handle_control(board, None, self.station, *board.take())
                with self.assertRaises(ControlConflict):
                    board.submit_manual("howl")
                board.submit("resume")
                handle_control(board, None, self.station, *board.take())

    def test_failed_stop_aborts_transition_and_latches_pause(self):
        self.board.request_mode("manual")
        self.station.close.side_effect = OSError("Servo bus unavailable")
        with self.assertRaisesRegex(OSError, "Servo bus"):
            handle_control(self.board, None, self.station, *self.board.take())
        state = self.board.snapshot()
        self.assertEqual((state["mode"], state["requested_mode"], state["paused"]), ("agent", "agent", True))
        self.assertIsNone(self.board.take())
        with self.assertRaises(ControlConflict):
            self.board.submit_manual("forward")

    def test_blocked_inference_cannot_publish_an_observation_after_handoff(self):
        started, release = Event(), Event()

        def delayed_answer(*args, **kwargs):
            started.set()
            release.wait(10)
            return {"content": "An obsolete observation"}

        def observe():
            token = runtime.set(self.board)
            try:
                describe_scene(8085, b"image", time.monotonic() + 20)
            finally:
                runtime.reset(token)

        with patch("lab.orchard_patrol.model_chat", side_effect=delayed_answer), ThreadPoolExecutor(1) as pool:
            inference = pool.submit(observe)
            try:
                self.assertTrue(started.wait(3))
                self.board.request_mode("manual")
                with self.assertRaises(InterruptedError):
                    inference.result(timeout=3)
                handle_control(self.board, None, self.station, *self.board.take())
            finally:
                release.set()
        self.assertEqual(self.board.mode, "manual")
        self.assertFalse(any(e["kind"] == "observation" for e in self.board.snapshot()["events"]))


class OrchardConsoleTests(unittest.TestCase):
    def test_inspection_waits_for_frames_captured_after_the_head_turn(self):
        camera = SimpleNamespace(sequence=12, wait=Mock(side_effect=lambda prev: (prev+1, None)))
        args = SimpleNamespace(live_camera=camera)
        with (patch("lab.orchard_node.time.monotonic", side_effect=[0, 1., 1.6]),
              patch("lab.orchard_node.inspection_photo", return_value=b"settled crop") as capture):
            self.assertEqual(inspection_frame(args), b"settled crop")
        self.assertEqual([call.args[0] for call in camera.wait.call_args_list], [12,13,14,15,16])
        capture.assert_called_once_with(args)

    def setUp(self):
        self.board = Board("picar", SimpleNamespace(sequence=0, stamp=0, error=None))
        self.server = serve_board(self.board, 0)
        self.base = "http://127.0.0.1:" + str(self.server.server_port)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def post(self, words, **headers):
        data = json.dumps({"text": words}).encode()
        with urlopen(Request(self.base+"/command", data, {"X-Orchard-Command":"1", **headers}), timeout=3) as r:
            return json.load(r)

    def test_status_and_observations_are_independent_of_command_queue(self):
        self.board.record("observation", "A model tree is on the right.")
        with urlopen(self.base+"/state", timeout=3) as r:
            current = json.load(r)
        self.assertEqual(current["role"], "picar")
        self.assertFalse(current["camera_ok"])
        self.assertEqual(current["events"][-1]["kind"], "observation")
        self.assertTrue(self.post("Describe the scene")["accepted"])
        self.assertTrue(self.post("What is your status?")["accepted"])
        self.board.check_running()
        self.assertEqual(self.board.take(), ("command", "Describe the scene"))
        self.assertEqual(self.board.take(), ("command", "What is your status?"))

    def test_spoken_pause_supersedes_queued_motion_and_latches(self):
        self.post("Resume patrol")
        self.post("Please stop.")
        with self.assertRaises(InterruptedError):
            self.board.check_running()
        self.assertEqual(self.board.take(), ("pause", "Please stop."))
        self.assertIsNone(self.board.take())
        self.assertTrue(self.board.paused)

    def test_dashboard_intents_are_scoped_to_the_recipient_and_pause_state(self):
        args = SimpleNamespace(qwen_port=8085)
        with patch("lab.orchard_node.chat", return_value={"content":"INSPECT"}) as model:
            self.assertEqual(dispatch(self.board, args, "Inspect the exhibit"), "unknown")
            dog = Board("pidog", self.board.camera)
            self.assertEqual(dispatch(dog, args, "Go look at the exhibit"), "inspect")
            dog.paused = True
            self.assertEqual(dispatch(dog, args, "Inspect the exhibit"), "unknown")
            self.assertNotIn('"INSPECT"', model.call_args.kwargs["grammar"])

    def test_foreign_origin_cannot_send_to_the_board(self):
        with self.assertRaises(HTTPError) as error:
            self.post("Resume", Origin="https://example.org")
        self.assertEqual(error.exception.code, 403)
        self.assertIsNone(self.board.take())
