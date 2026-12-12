import json
import subprocess
from threading import Event, Thread
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from lab import orchard_dashboard as dashboard


class DashboardConnectTests(unittest.TestCase):
    def setUp(self):
        self.hosts = {"picar": "operator@car", "pidog": "operator@dog"}
        self.server = self.enterContext(dashboard.DashboardServer(("127.0.0.1", 0), self.hosts))
        self.enterContext(patch.object(self.server, "service_actions"))
        self.launch = self.enterContext(patch.object(dashboard.subprocess, "run"))
        self.launch.return_value = subprocess.CompletedProcess([], 0, b"Services ready\n", b"")
        thread = Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def post(self, robot, data=b"{}", *, origin=None, command="1"):
        req = Request(f"{self.base}/api/{robot}/connect", data=data,
                      headers={"Origin": origin or self.base, "X-Orchard-Command": command,
                               "Content-Type": "application/json"})
        try:
            with urlopen(req, timeout=5) as reply:
                return reply.status, json.load(reply)
        except HTTPError as exc:
            with exc:
                return exc.code, (json.load(exc) if exc.headers.get_content_type() == "application/json"
                                  else {})

    def test_uses_only_the_selected_host_and_fixed_launcher(self):
        for robot in self.hosts:
            with self.subTest(robot=robot):
                status, result = self.post(robot)
                self.assertEqual(status, 200)
                self.assertEqual(result, {"robot": robot, "accepted": True, "message": "Services ready"})
                cmd, = self.launch.call_args.args
                self.assertEqual(cmd[cmd.index("--") + 1:], [self.hosts[robot], "python3", "-", robot])
                self.assertIn("BatchMode=yes", cmd)
                self.assertIn("ClearAllForwardings=yes", cmd)
                self.assertEqual(self.launch.call_args.kwargs["input"], dashboard.CONNECT_SCRIPT.read_bytes())
                self.assertEqual(self.launch.call_args.kwargs["timeout"], 180)

    def test_rejects_foreign_origin_missing_command_header_unknown_robot_and_arguments(self):
        self.assertEqual(self.post("picar", b"", origin="http://elsewhere.invalid")[0], 403)
        self.assertEqual(self.post("picar", b"", command="")[0], 403)
        self.assertEqual(self.post("unknown", b"")[0], 404)
        self.assertEqual(self.post("pidog", b'{"host":"another-board"}')[0], 400)
        self.launch.assert_not_called()

    def test_ssh_failure_and_timeout_allow_a_later_retry(self):
        self.launch.side_effect = [
            subprocess.CompletedProcess([], 1, b"", b"Model file missing\n"),
            subprocess.TimeoutExpired(["ssh"], 180),
            self.launch.return_value,
        ]
        status, failed = self.post("pidog")
        self.assertEqual((status, failed["error"], failed["robot"]), (503, "Model file missing", "pidog"))
        self.assertEqual(self.post("pidog")[0], 504)
        self.assertEqual(self.post("pidog")[0], 200)

    def test_missing_ssh_keeps_dashboard_available_to_explain_the_error(self):
        with patch.object(dashboard.subprocess, "Popen", side_effect=FileNotFoundError("ssh unavailable")):
            dashboard.DashboardServer.service_actions(self.server)
        self.launch.side_effect = FileNotFoundError("ssh unavailable")
        status, result = self.post("picar")
        self.assertEqual((status, result["error"]), (503, "ssh unavailable"))

    def test_simultaneous_connects_do_not_duplicate_a_start_or_block_the_other_board(self):
        entered, release = Event(), Event()

        def run(cmd, **_kwargs):
            if cmd[-1] == "picar":
                entered.set()
                if not release.wait(5):
                    raise AssertionError("test did not release the first launch")
            return subprocess.CompletedProcess(cmd, 0, b"Services ready", b"")

        self.launch.side_effect = run
        results = []
        thread = Thread(target=lambda: results.append(self.post("picar")))
        thread.start()
        try:
            self.assertTrue(entered.wait(3))
            self.assertEqual(self.post("picar")[0], 409)
            self.assertEqual(self.post("pidog")[0], 200)
        finally:
            release.set()
            thread.join(5)
        self.assertEqual(results[0][0], 200)
        self.assertEqual(self.launch.call_count, 2)


if __name__ == "__main__":
    unittest.main()
