"""Exercise actual ROS 2 discovery, mission handoff and peer loss without actuators."""

import argparse
from contextlib import ExitStack, contextmanager
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time


@contextmanager
def peer(executable, directory, role, mission, *command):
    log_path = directory / f"{mission}-{role}.log"
    with log_path.open("wb") as log:
        with subprocess.Popen([str(executable), role, mission, *command], stdout=log,
                              stderr=subprocess.STDOUT) as process:
            try:
                yield process, log_path
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()


def await_log(peer_process, text, seconds=12):
    process, path = peer_process
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        transcript = path.read_text(errors="replace")
        if text in transcript:
            return transcript
        if process.poll() is not None:
            break
        time.sleep(0.05)
    raise RuntimeError(f"could not find {text!r} in {path.name}\n{path.read_text(errors='replace')}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--domain", default="57")
    args = parser.parse_args()
    os.environ.setdefault("ROS_AUTOMATIC_DISCOVERY_RANGE", "LOCALHOST")
    os.environ.update(ROS_DOMAIN_ID=args.domain, RMW_IMPLEMENTATION="rmw_fastrtps_cpp",
                      RCUTILS_LOGGING_BUFFERED_STREAM="0", RCUTILS_COLORIZED_OUTPUT="0")
    binary = args.binary.resolve()
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory)
        with ExitStack() as stack:
            dog = stack.enter_context(peer(binary, path, "pidog", "training-handoff"))
            car = stack.enter_context(peer(binary, path, "picar", "training-handoff"))
            await_log(car, "peer surveyed")
            print(dog[1].read_text(errors="replace"), end="")
            print(car[1].read_text(errors="replace"), end="")
        with ExitStack() as stack:
            dog = stack.enter_context(peer(binary, path, "pidog", "training-dropout"))
            car = stack.enter_context(peer(binary, path, "picar", "training-dropout", sys.executable,
                                           "-c", "import time; time.sleep(60)"))
            await_log(car, "local working")
            dog[0].terminate()
            dog[0].wait(timeout=5)
            await_log(car, "local hold", seconds=4)
            print(car[1].read_text(errors="replace"), end="")
    print("ROS 2 handoff and peer-loss scenarios passed.")


if __name__ == "__main__":
    main()
