"""Start missing services on one staged QNX board. Stream this file to python3 over SSH."""

from dataclasses import dataclass
from http.client import HTTPConnection, RemoteDisconnected
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import time


@dataclass
class Service:
    name: str
    port: int
    path: str
    command: list
    directory: Path
    environment: dict
    files: tuple = ()


def services(role, home, stage):
    car = role == "picar"
    port = 8088 if car else 8087
    models = home / "models" / ("picar-mission" if car else "pidog-agent")
    weights = "Qwen3.5-0.8B-Q4_K_M.gguf"
    projector = "mmproj-F16.gguf" if car else "orchard-mmproj-F16.gguf"
    qwen = ["llama-server", "-m", weights, "--mmproj", projector, "--no-mmproj-offload",
            "--device", "none", "-ngl", "0", "-c", "4096" if car else "2048", "-np", "1",
            "-t", "3", "--jinja", "--reasoning", "off", "--image-min-tokens", "80",
            "--image-max-tokens", "128", "--host", "127.0.0.1", "--port", str(port)]
    result = [Service("Qwen", port, "/health", qwen, models,
                      {"LD_LIBRARY_PATH": "/usr/lib/llama.cpp"}, (weights, projector))]
    if car:
        result.append(Service("Whisper", 8084, "/", ["whisper-server", "-m", "ggml-tiny.en.bin",
                              "-t", "3", "-ac", "300", "-bo", "1", "-bs", "1", "-ng", "-nf",
                              "--host", "127.0.0.1", "--port", "8084"], models,
                              {"GGML_BACKEND_PATH": "/usr/lib/libggml-cpu.so.0"}, ("ggml-tiny.en.bin",)))
    result.append(Service("Orchard", 8766, "/state", ["sh", str(stage / "start-paused.sh")], stage, {}))
    return result


def probe(service, role):
    """Return None when the port is closed, an empty string while loading, or a ready message."""
    http = HTTPConnection("127.0.0.1", service.port, timeout=2)
    try:
        http.request("GET", service.path)
        response = http.getresponse()
        if response.status == 503:
            return ""
        if response.status != 200:
            raise RuntimeError(f"{service.name} on port {service.port} returned HTTP {response.status}")
        if service.name == "Whisper":
            page = response.read(8192).lower()
            if b"whisper" in page or b"/inference" in page:
                return "Whisper ready"
        else:
            state = json.loads(response.read(256000))
            if service.name == "Qwen" and isinstance(state, dict) and state.get("status") == "ok":
                return "Qwen ready"
            if service.name == "Orchard" and isinstance(state, dict) and state.get("role") == role:
                if state.get("camera_ok") and state.get("status") not in (None, "Starting"):
                    return f"Orchard ready ({state['status']})"
                return ""
        raise RuntimeError(f"Unexpected {service.name} response on port {service.port} for {role}")
    except ConnectionRefusedError:
        return None
    except (TimeoutError, ConnectionResetError, RemoteDisconnected):
        return ""
    finally:
        http.close()


def already_starting(service, role):
    # The staged launchers can also be started outside the dashboard. Check for an
    # existing owner even before its HTTP socket has opened.
    result = subprocess.run(["pidin", "ar"], capture_output=True, text=True, check=True, timeout=5)
    for line in result.stdout.splitlines():
        fields = line.split()
        if len(fields) < 2 or not fields[0].isdecimal():
            continue
        args = fields[1:]
        if service.name == "Orchard":
            if "lab.orchard_node" in args and role in args:
                return True
        elif Path(args[0]).name == service.command[0]:
            if any(arg == f"--port={service.port}" for arg in args) or any(
                    a == "--port" and b == str(service.port) for a, b in zip(args, args[1:])):
                return True
    return False


def ensure_ready(service, role, stage, deadline):
    ready = probe(service, role)
    if ready:
        return ready
    child = None
    log = stage / f"connect-{service.name.lower()}.log"
    if ready is None and not already_starting(service, role):
        for name in service.files:
            path = service.directory / name
            if not path.is_file():
                raise FileNotFoundError(f"Missing {service.name} model file: {path}")
        with log.open("ab") as output:
            child = subprocess.Popen(service.command, cwd=service.directory,
                                     env={**os.environ, **service.environment},
                                     stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
                                     start_new_session=True)
    while time.monotonic() < deadline:
        if child is not None and child.poll() is not None:
            raise RuntimeError(f"{service.name} exited with status {child.returncode}. See {log}")
        ready = probe(service, role)
        if ready:
            return ready
        time.sleep(0.5)
    detail = f"See {log}" if child is not None else "Check the existing process and its log"
    raise RuntimeError(f"{service.name} did not become ready on port {service.port}. {detail}")


def connect(role):
    import fcntl  # Available on the QNX target, including the Raspberry Pi Quick Start image.

    stage = Path.home() / "orchard-stage/replay-controls-r1"
    launcher = stage / "start-paused.sh"
    words = shlex.split(launcher.read_text(), comments=True)
    if "--start-paused" not in words or ("lab.orchard_node", role) not in zip(words, words[1:]):
        raise RuntimeError(f"Expected the staged {role} launcher with --start-paused at {launcher}")
    # A kernel record lock is also released if this SSH session ends unexpectedly.
    # It covers command-line invocations and separate dashboard instances on this board.
    with (stage / ".connect.lock").open("a") as lock:
        try:
            fcntl.lockf(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (BlockingIOError, PermissionError):
            raise RuntimeError("Another connection is starting these services. Try again shortly.") from None
        deadline = time.monotonic() + 155
        statuses = [ensure_ready(s, role, stage, deadline) for s in services(role, Path.home(), stage)]
    print(". ".join(statuses) + ".", flush=True)


if __name__ == "__main__":
    if sys.argv[1:] not in (["picar"], ["pidog"]) or os.uname().sysname != "QNX":
        sys.exit("Run on the staged QNX board as python3 - picar or python3 - pidog.")
    try:
        connect(sys.argv[1])
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(f"Connect failed: {exc}")
