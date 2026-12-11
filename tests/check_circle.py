"""Exercise continuous native drives with simulated sensors and real supervisor pipes."""

from contextlib import contextmanager
import re
import select
import signal
import subprocess
import sys
import time


@contextmanager
def drive(controller, scenario="clear", *seconds, command="circle"):
    with subprocess.Popen([controller, "--scenario", scenario, command, "55", *seconds],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True) as process:
        try:
            yield process
        finally:
            if process.poll() is None:
                process.kill()
            process.wait(timeout=5)


def beat(process):
    process.stdin.write("beat\n")
    process.stdin.flush()


def stopped(process, reason, *, moved, exit_code=0, expect_cm=None):
    assert process.wait(timeout=6) == exit_code
    report = process.stdout.read()
    count = re.search(rf"stop={re.escape(reason)} updates=(\d+) ", report)
    assert count and bool(int(count.group(1))) == moved, report
    if expect_cm is not None:
        assert f" end_cm={expect_cm} min_cm={expect_cm}\n" in report, report
    return int(count.group(1))


def check_trajectory(controller):
    def send(process, text):
        process.stdin.write(text)
        process.stdin.flush()

    def applied(process, heading):
        assert select.select([process.stderr], [], [], 3)[0], f"No motor event for {heading}"
        event = process.stderr.readline().strip()
        match = re.fullmatch(rf"event=trajectory_applied heading={heading} updates=(\d+) "
                             r"left_pct=([\d.]+) right_pct=([\d.]+)", event)
        assert match, event
        left, right = map(float, match.group(2, 3))
        assert left > 0 and right > 0, event
        assert (left < right if heading == "left" else left > right if heading == "right" else left == right), event
        return int(match[1])

    with drive(controller, command="trajectory") as process:
        send(process, "le")
        assert not select.select([process.stderr], [], [], .35)[0], "partial line started the motors"
        send(process, "ft\n")
        assert applied(process, "left") == 1
        for _ in range(5):
            send(process, "left\n")
            time.sleep(.7)
        send(process, "straight\n")
        ticks = applied(process, "straight")
        assert ticks > 20, "lease renewals did not keep the wheels powered"
        send(process, "right\n")
        assert applied(process, "right") > ticks
        process.stdin.close()
        assert process.wait(timeout=3) == 0
        status = process.stdout.read()
        assert "stop=supervisor closed" in status, status
        for field in ("left_ticks", "straight_ticks", "right_ticks"):
            assert int(re.search(rf"{field}=(\d+)", status)[1]) > 0, status

    with drive(controller, command="trajectory") as process:
        send(process, "beat\n")
        stopped(process, "supervisor protocol error", moved=False)
    with drive(controller, command="trajectory") as process:
        send(process, "right\n")
        stopped(process, "supervisor timeout", moved=True)
    for scenario, reason, updates, cm in (("approaching", "obstacle", 3, "20.00"),
                                           ("cliff", "cliff threshold", 0, "85.00"),
                                           ("no-echo", "no echo", 0, "unavailable")):
        with drive(controller, scenario, command="trajectory") as process:
            send(process, "straight\n")
            assert stopped(process, reason, moved=bool(updates), expect_cm=cm) == updates
    with drive(controller, "floor-dip", command="trajectory") as process:
        send(process, "left\n")
        assert applied(process, "left") == 1
        assert "event=floor_hold grayscale=[51, 191, 429]" in process.stderr.readline()
        # Two low samples and two clear samples keep the motors parked.
        assert process.stderr.readline().strip() == "event=floor_clear held_ticks=4"
        process.stdin.close()
        assert stopped(process, "supervisor closed", moved=True) >= 4
        assert "event=trajectory_applied heading=left updates=4 " in process.stderr.read()
    with drive(controller, "floor-drop", command="trajectory") as process:
        send(process, "straight\n")
        assert process.wait(timeout=5) == 0
        report = process.stdout.read()
        assert "stop=cliff threshold updates=3 " in report and "grayscale=[2550, 780, 38]" in report, report
        assert process.stderr.read().count("event=trajectory_applied") == 1
    print("Live left/straight/right steering, wheel duty, 20 cm guard and supervisor stops passed.")


def main(controller):
    with drive(controller) as process:
        stopped(process, "supervisor timeout", moved=False, expect_cm="unavailable")
    with drive(controller) as process:
        beat(process)
        stopped(process, "supervisor timeout", moved=True)
    with drive(controller) as process:
        # Keep one motor process alive for longer than its original lease.
        for _ in range(4):
            beat(process)
            time.sleep(1)
        process.stdin.close()
        stopped(process, "supervisor closed", moved=True)
    with drive(controller) as process:
        process.stdin.write("beatX")
        process.stdin.flush()
        stopped(process, "supervisor protocol error", moved=False)
    with drive(controller) as process:
        beat(process)
        time.sleep(.6)
        process.send_signal(signal.SIGTERM)
        stopped(process, "interrupted", moved=True, exit_code=130)
    for scenario, reason, count, cm in (("obstacle", "obstacle", 3, "20.00"),
                                        ("cliff", "cliff threshold", 0, "85.00"),
                                        ("no-echo", "no echo", 0, "unavailable")):
        with drive(controller, scenario) as process:
            beat(process)
            assert stopped(process, reason, moved=bool(count), expect_cm=cm) == count
    with drive(controller, "clear", "1") as process:
        stopped(process, "time budget", moved=True)
    print("Circle deadline, renewal, supervisor loss, signal and sensor stops passed.")
    check_trajectory(controller)


if __name__ == "__main__":
    main(sys.argv[1])
