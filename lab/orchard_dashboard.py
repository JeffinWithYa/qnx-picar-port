"""Serve the two QNX agents to a laptop browser through local SSH forwards."""

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import subprocess
from threading import Lock
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import wave

from lab.stage_voice import recognize

ASSETS = Path(__file__).with_name("orchard_web")
RUNBOOK = ASSETS / "demo-runbook.md"
DEFAULT_HOWL = ASSETS.parents[2] / "pi_dog/pidog/sounds/howling.mp3"
PORTS = {"picar": 18735, "pidog": 18740}
CONNECT_SCRIPT = Path(__file__).with_name("orchard_connect.py")
SSH_OPTIONS = ("-o", "BatchMode=yes", "-o", "ConnectTimeout=4", "-o", "MACs=hmac-sha2-256",
               "-o", "ServerAliveInterval=10", "-o", "ServerAliveCountMax=3")
FORMATS = {"index.html": "text/html", "style.css": "text/css", "app.js": "text/javascript",
           "microphone.js": "text/javascript"}


class Dashboard(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def valid_host(self):
        return self.headers.get("Host") in {f"127.0.0.1:{self.server.server_port}",
                                            f"localhost:{self.server.server_port}"}

    def reply(self, content, media="application/json", status=200):
        self.send_response(status)
        self.send_header("Content-Type", media)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(content)

    def endpoint(self):
        parts = self.path.strip("/").split("/")
        if len(parts) == 3 and parts[0] == "api" and parts[1] in PORTS:
            return parts[1], parts[2]
        return None, None

    def do_GET(self):
        if not self.valid_host():
            self.send_error(403)
            return
        name = self.path.lstrip("/") or "index.html"
        if name == "demo-runbook.md":
            self.reply(RUNBOOK.read_bytes(), "text/markdown; charset=utf-8")
            return
        if name == "howl.mp3":
            try:
                content = self.server.howl_file.read_bytes()
            except OSError:
                self.send_error(404, "Start the dashboard with --howl-file pointing to howling.mp3")
                return
            self.reply(content, "audio/mpeg")
            return
        if name in FORMATS:
            self.reply((ASSETS/name).read_bytes(), FORMATS[name]+"; charset=utf-8")
            return
        robot, route = self.endpoint()
        if route not in {"state", "stream.mjpg"}:
            self.send_error(404)
            return
        try:
            response = urlopen(f"http://127.0.0.1:{PORTS[robot]}/{route}", timeout=6)
        except OSError:
            self.reply(b'{"error":"Robot disconnected"}', status=503)
            return
        try:
            with response:
                if route == "state":
                    self.reply(response.read(200000))
                    return
                self.send_response(200)
                self.send_header("Content-Type", response.headers["Content-Type"])
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                while chunk := response.read1(65536):
                    self.wfile.write(chunk)
        except OSError:
            self.close_connection = True

    def do_POST(self):
        origin = self.headers.get("Origin")
        if (not self.valid_host() or self.headers.get("X-Orchard-Command") != "1"
                or (origin and origin != "http://"+self.headers["Host"])):
            self.send_error(403)
            return
        robot, route = self.endpoint()
        if route not in {"voice", "command", "mode", "manual", "demo", "connect"}:
            self.send_error(404)
            return
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 1 <= size <= (650000 if route == "voice" else 2048):
                raise ValueError("Command too large or empty")
            data = self.rfile.read(size)
            if route == "connect":
                if json.loads(data) != {}:
                    raise ValueError("Connect expects an empty JSON object")
                status, message = self.server.connect_robot(robot)
                result = {"robot": robot, "accepted": status == 200}
                result["message" if status == 200 else "error"] = message
                self.reply(json.dumps(result).encode(), status=status)
                return
            if route == "voice":
                with wave.open(io.BytesIO(data)) as wav:
                    if (wav.getparams()[:3] != (1, 2, 16000) or not 2400 <= wav.getnframes() <= 320000
                            or len(wav.readframes(wav.getnframes())) != wav.getnframes()*2):
                        raise ValueError("Expected up to 20 seconds of mono 16 kHz PCM")
                words = " ".join(recognize(data, 18784).split())
                if words.casefold().strip(" .[]()") in {"blank_audio", "silence", "music"}:
                    raise ValueError("No speech heard")
            elif route == "command":
                words = json.loads(data)["text"].strip()
            if route in {"voice", "command"}:
                if not words or len(words) > 320 or not words.isprintable():
                    raise ValueError("No usable command")
                route = "command"
                data = json.dumps({"text": words}).encode()
            req = Request(f"http://127.0.0.1:{PORTS[robot]}/{route}", data,
                          {"Content-Type":"application/json", "X-Orchard-Command":"1"})
            with urlopen(req, timeout=4) as reply:
                result = json.load(reply)
            if not result.get("accepted"):
                self.reply(json.dumps({"error": result.get("error") or "Command rejected"}).encode(), status=409)
                return
            result["robot"] = robot
            if route == "command":
                result["text"] = words
            self.reply(json.dumps(result).encode())
        except (ValueError, KeyError, TypeError, AttributeError, EOFError, wave.Error) as exc:
            self.reply(json.dumps({"error":str(exc)}).encode(), status=400)
        except HTTPError as exc:
            with exc:
                message = "Robot rejected the request"
                if exc.headers.get_content_type() == "application/json":
                    try:
                        message = json.loads(exc.read(4096))["error"]
                    except (ValueError, KeyError, TypeError):
                        pass
            self.reply(json.dumps({"error": message}).encode(), status=exc.code)
        except OSError as exc:
            self.reply(json.dumps({"error":str(exc)}).encode(), status=503)


class DashboardServer(ThreadingHTTPServer):
    def __init__(self, address, hosts, howl_file=DEFAULT_HOWL):
        self.hosts = hosts
        self.howl_file = howl_file
        self.tunnels = {}
        self.retry_after = {}
        self.connect_locks = {robot: Lock() for robot in hosts}
        super().__init__(address, Dashboard)

    def connect_robot(self, robot):
        if robot not in PORTS or robot not in self.hosts:
            return 503, "No SSH destination configured for this robot"
        lock = self.connect_locks[robot]
        if not lock.acquire(blocking=False):
            return 409, "A connection attempt is already running for this robot"
        try:
            cmd = ["ssh", "-T", *SSH_OPTIONS, "-o", "ClearAllForwardings=yes", "--",
                   self.hosts[robot], "python3", "-", robot]
            result = subprocess.run(cmd, input=CONNECT_SCRIPT.read_bytes(), capture_output=True,
                                    timeout=180, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if result.returncode:
                details = (result.stderr.strip() or result.stdout.strip()).decode("utf-8", "replace")
                return 503, details[-1000:] or f"Robot launcher exited with status {result.returncode}"
            return 200, result.stdout.decode("utf-8", "replace").strip()[-1000:] or "Robot services ready"
        except subprocess.TimeoutExpired:
            return 504, "Robot startup did not confirm readiness within 180 seconds"
        except OSError as exc:
            return 503, str(exc)
        finally:
            lock.release()

    def service_actions(self):
        # serve_forever calls this between requests even when no browser is open.
        # Each board can reboot or disappear independently.
        now = time.monotonic()
        for robot, host in self.hosts.items():
            tunnel = self.tunnels.get(robot)
            if tunnel is not None and tunnel.poll() is None:
                continue
            if now < self.retry_after.get(robot, 0):
                continue
            self.retry_after[robot] = now + 8
            cmd = ["ssh","-NT", *SSH_OPTIONS, "-o","ExitOnForwardFailure=yes",
                   "-L",f"127.0.0.1:{PORTS[robot]}:127.0.0.1:8766"]
            if robot == "picar":
                cmd += ["-L","127.0.0.1:18784:127.0.0.1:8084"]
            try:
                self.tunnels[robot] = subprocess.Popen(cmd+["--",host], stdin=subprocess.DEVNULL,
                                                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except OSError:
                # Keep the dashboard available. A Connect request reports the SSH error.
                continue

    def server_close(self):
        for tunnel in self.tunnels.values():
            if tunnel.poll() is None:
                tunnel.terminate()
            tunnel.wait()
        super().server_close()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--picar", default="qnxuser@192.168.2.35")
    p.add_argument("--pidog", default="qnxuser@192.168.2.40")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--howl-file", type=Path, default=DEFAULT_HOWL, help="original PiDog howl MP3 for laptop playback")
    args = p.parse_args()
    with DashboardServer(("127.0.0.1", args.port), {"picar": args.picar, "pidog": args.pidog}, args.howl_file) as server:
        server.service_actions()
        print(f"PiDog + PiCar Patrol: http://127.0.0.1:{args.port}/", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
