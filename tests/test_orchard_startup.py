import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from lab import orchard_connect as startup


class StartupTests(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(TemporaryDirectory()))
        self.stage = self.home / "orchard-stage/replay-controls-r1"
        self.stage.mkdir(parents=True)
        self.car = startup.services("picar", self.home, self.stage)
        self.dog = startup.services("pidog", self.home, self.stage)

    def test_role_plans_select_the_board_models_and_parked_launcher(self):
        self.assertEqual([(s.name, s.port) for s in self.car],
                         [("Qwen", 8088), ("Whisper", 8084), ("Orchard", 8766)])
        self.assertEqual([(s.name, s.port) for s in self.dog], [("Qwen", 8087), ("Orchard", 8766)])
        for plan, folder, projector in ((self.car, "picar-mission", "mmproj-F16.gguf"),
                                        (self.dog, "pidog-agent", "orchard-mmproj-F16.gguf")):
            with self.subTest(folder=folder):
                self.assertEqual(plan[0].directory, self.home / "models" / folder)
                self.assertIn(projector, plan[0].files)
                self.assertEqual(plan[0].command[plan[0].command.index("--mmproj") + 1], projector)
                self.assertEqual(plan[-1].command, ["sh", str(self.stage / "start-paused.sh")])
                for service in plan[:-1]:
                    self.assertIn("127.0.0.1", service.command)

    def test_probe_verifies_service_identity_role_camera_and_loading(self):
        cases = [
            (self.dog[0], 503, b"loading", ""),
            (self.dog[0], 200, b'{"status":"ok"}', "Qwen ready"),
            (self.car[1], 200, b'<form action="/inference">', "Whisper ready"),
            (self.dog[1], 200, {"role":"pidog", "camera_ok":False, "status":"Paused"}, ""),
            (self.dog[1], 200, {"role":"pidog", "camera_ok":True, "status":"Starting"}, ""),
            (self.dog[1], 200, {"role":"pidog", "camera_ok":True, "status":"Paused"}, "Orchard ready (Paused)"),
            (self.dog[1], 200, {"role":"picar", "camera_ok":True, "status":"Paused"}, None),
            (self.car[1], 200, b"<html>another service</html>", None),
            (self.dog[0], 404, b"missing", None),
        ]
        for service, status, body, expected in cases:
            with self.subTest(service=service.name, body=body), patch.object(startup, "HTTPConnection") as http:
                response = http.return_value.getresponse.return_value
                response.status = status
                response.read.return_value = json.dumps(body).encode() if isinstance(body, dict) else body
                if expected is None:
                    with self.assertRaises(RuntimeError):
                        startup.probe(service, "pidog")
                else:
                    self.assertEqual(startup.probe(service, "pidog"), expected)
                http.assert_called_once_with("127.0.0.1", service.port, timeout=2)
                http.return_value.request.assert_called_once_with("GET", service.path)
                http.return_value.close.assert_called_once()

    def test_socket_refused_can_launch_but_socket_timeout_keeps_waiting(self):
        for error, expected in ((ConnectionRefusedError(), None), (TimeoutError(), "")):
            with self.subTest(error=error), patch.object(startup, "HTTPConnection") as http:
                http.return_value.request.side_effect = error
                self.assertEqual(startup.probe(self.car[0], "picar"), expected)
                http.return_value.close.assert_called_once()

    def test_matches_existing_model_port_and_agent_role(self):
        rows = (" 123 /usr/bin/llama-server -m car --port 8088\n"
                " 125 /usr/bin/whisper-server --port=8084\n"
                " 126 /usr/bin/python3 -m lab.orchard_node pidog --start-paused\n")
        with patch.object(startup.subprocess, "run", return_value=Mock(stdout=rows)):
            self.assertTrue(startup.already_starting(self.car[0], "picar"))
            self.assertTrue(startup.already_starting(self.car[1], "picar"))
            self.assertFalse(startup.already_starting(self.dog[0], "pidog"))
            self.assertFalse(startup.already_starting(self.car[-1], "picar"))
            self.assertTrue(startup.already_starting(self.dog[-1], "pidog"))

    def test_ready_loading_and_existing_owner_do_not_spawn_twice(self):
        for replies, owned in ((["ready"], False), (["", "ready"], False), ([None, "ready"], True)):
            with (self.subTest(replies=replies), patch.object(startup, "probe", side_effect=replies),
                  patch.object(startup, "already_starting", return_value=owned) as owners,
                  patch.object(startup.subprocess, "Popen") as spawn):
                self.assertEqual(startup.ensure_ready(self.car[0], "picar", self.stage, float("inf")), "ready")
                self.assertEqual(owners.call_count, int(replies[0] is None))
                spawn.assert_not_called()

    def test_new_process_is_detached_and_waits_until_ready(self):
        qwen = self.dog[0]
        qwen.directory.mkdir(parents=True)
        for name in qwen.files:
            (qwen.directory / name).touch()
        with (patch.object(startup, "probe", side_effect=[None, "", "Qwen ready"]),
              patch.object(startup, "already_starting", return_value=False),
              patch.object(startup.time, "sleep") as sleep,
              patch.object(startup.subprocess, "Popen") as spawn):
            spawn.return_value.poll.return_value = None
            self.assertEqual(startup.ensure_ready(qwen, "pidog", self.stage, float("inf")), "Qwen ready")
            self.assertEqual(spawn.call_args.args, (qwen.command,))
            options = spawn.call_args.kwargs
            self.assertTrue(options["start_new_session"])
            self.assertEqual(options["cwd"], qwen.directory)
            self.assertEqual(options["env"]["LD_LIBRARY_PATH"], qwen.environment["LD_LIBRARY_PATH"])
            self.assertEqual(options["stdin"], subprocess.DEVNULL)
            self.assertEqual(options["stderr"], subprocess.STDOUT)
            self.assertEqual(Path(options["stdout"].name), self.stage / "connect-qwen.log")
            sleep.assert_called_once()

    def test_missing_artifact_early_exit_and_existing_process_timeout(self):
        with (patch.object(startup, "probe", return_value=None),
              patch.object(startup, "already_starting", return_value=False),
              patch.object(startup.subprocess, "Popen") as spawn):
            with self.assertRaisesRegex(FileNotFoundError, "Missing Qwen model file"):
                startup.ensure_ready(self.car[0], "picar", self.stage, float("inf"))
            spawn.assert_not_called()
            spawn.return_value.poll.return_value = spawn.return_value.returncode = 7
            with self.assertRaisesRegex(RuntimeError, "Orchard exited with status 7.*connect-orchard.log"):
                startup.ensure_ready(self.car[-1], "picar", self.stage, float("inf"))
        with patch.object(startup, "probe", return_value=""), patch.object(startup.subprocess, "Popen") as spawn:
            with self.assertRaisesRegex(RuntimeError, "Whisper did not become ready on port 8084"):
                startup.ensure_ready(self.car[1], "picar", self.stage, deadline=0)
            spawn.assert_not_called()

    def test_wrong_or_unparked_launcher_and_concurrent_connect_do_not_start_services(self):
        launcher = self.stage / "start-paused.sh"
        locking = Mock(LOCK_EX=2, LOCK_NB=4)
        with (patch.dict(sys.modules, {"fcntl": locking}), patch.object(Path, "home", return_value=self.home),
              patch.object(startup, "ensure_ready") as ensure):
            for args in ("pidog", "picar --start-paused"):
                launcher.write_text("exec python3 -m lab.orchard_node " + args)
                with self.assertRaisesRegex(RuntimeError, "Expected the staged pidog launcher"):
                    startup.connect("pidog")
            locking.lockf.assert_not_called()
            launcher.write_text("exec python3 -m lab.orchard_node pidog --start-paused")
            locking.lockf.side_effect = BlockingIOError()
            with self.assertRaisesRegex(RuntimeError, "Another connection"):
                startup.connect("pidog")
            ensure.assert_not_called()
