"""Command-line diagnostics, teaching probes and bounded motion for QNX PiCar-X."""

import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import platform
import shutil
import signal
import subprocess
import tempfile
from time import sleep

from .bus import QnxBus
from .car import Picarx
from .media import Music, record_usb_mic, record_wav, snapshot, sound_file, tone
from .navigation import run_feedback
from .sim import SimBus
from .stream import serve

SERVO_METHOD = {"steering": "set_dir_servo_angle", "pan": "set_cam_pan_angle",
                "tilt": "set_cam_tilt_angle"}
CALIBRATE_METHOD = {"steering": "dir_servo_calibrate", "pan": "cam_pan_servo_calibrate",
                    "tilt": "cam_tilt_servo_calibrate"}


def diagnostic(car):
    report = {"platform": platform.system(), "release": platform.release(),
              "simulated": car.bus.simulated, "motor_profile": car.revision}
    for label, operation in (
        ("hat_address", lambda: f"{car.hat.address:#04x}"),
        ("battery_volts", lambda: round(car.get_battery_voltage(), 3)),
        ("grayscale", car.get_grayscale_data),
        ("echo_cm", lambda: round(car.get_distance(), 2)),
    ):
        try:
            report[label] = operation()
        except (OSError, RuntimeError, ValueError) as exc:
            report[label] = {"error": str(exc)}
    report["media_tools"] = {name: shutil.which(name) for name in ("mmrplay", "arecord",
                                                                  "camera_example2_events")}
    print(json.dumps(report, indent=2))
    return int(any(isinstance(value, dict) and "error" in value for value in report.values()))


def sensors(car, args):
    for _ in range(args.samples):
        counts = car.get_grayscale_data()
        print(json.dumps({"adc": counts, "line": car.get_line_status(counts),
                          "cliff": car.get_cliff_status(counts),
                          "distance_cm": round(car.get_distance(), 2)}), flush=True)
        sleep(0.2)


def servo(car, args):
    getattr(car, SERVO_METHOD[args.axis])(args.angle)
    print(f"{args.axis}: {args.angle:+g}° requested")


def calibrate(car, args):
    getattr(car, CALIBRATE_METHOD[args.axis])(args.offset)
    print(f"{args.axis} offset saved to {car.settings.path}")


def preview(car, args):
    servo(car, args)
    for action, address, data in car.bus.trace:
        if action == "send":
            print(f"{address:#04x}  {data.hex(' ')}")


def drive(car, args):
    car.set_dir_servo_angle(args.steer)
    try:
        car.drive(args.speed)
        applied = car.motors.commanded
        sleep(args.seconds)
    finally:
        car.stop()
    print(f"Requested {args.speed:+g}% for {args.seconds:g} s, "
          f"applied left={applied[0]:+g}% right={applied[1]:+g}%, motors stopped")


def play(car, args):
    music = Music(car.bus)
    try:
        if args.name:
            music.sound_play(sound_file(args.name))
        else:
            with tempfile.TemporaryDirectory(prefix="picar-tone-") as directory:
                path = Path(directory) / "tone.wav"
                tone(path)
                music.sound_play(path)
    finally:
        music.close()


def number(low, high, numeric=float):
    def parse(text):
        value = numeric(text)
        if not low <= value <= high:
            raise argparse.ArgumentTypeError(f"expected a value from {low} to {high}")
        return value
    return parse


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hardware", action="store_true", help="operate the attached PiCar-X")
    parser.add_argument("--hat", choices=("v4", "v5"), help="Robot HAT motor wiring")
    parser.add_argument("--config", type=Path, help="calibration file")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor", help="read hardware without commanding motion").set_defaults(
        handler=lambda car, args: diagnostic(car))
    sensor = commands.add_parser("sensors", help="sample grayscale and distance with motion idle")
    sensor.add_argument("--samples", type=number(1, 1000, int), default=10)
    sensor.set_defaults(handler=sensors)
    for name, handler in (("servo", servo), ("pwm-preview", preview)):
        command = commands.add_parser(name, help=f"{'preview' if name == 'pwm-preview' else 'move'} one servo")
        command.add_argument("axis", choices=SERVO_METHOD)
        command.add_argument("angle", type=number(-90, 90))
        command.set_defaults(handler=handler)
    centering = commands.add_parser("calibrate", help="set and save a servo's neutral angle")
    centering.add_argument("axis", choices=CALIBRATE_METHOD)
    centering.add_argument("offset", type=number(-90, 90))
    centering.set_defaults(handler=calibrate)
    thresholds = commands.add_parser("thresholds", help="save grayscale thresholds")
    thresholds.add_argument("kind", choices=("line", "cliff"))
    thresholds.add_argument("counts", type=number(0, 4095, int), nargs=3)
    thresholds.set_defaults(handler=lambda car, args: getattr(car, f"set_{args.kind}_reference")(args.counts))
    direction = commands.add_parser("motor-direction", help="persist the wiring polarity of one motor")
    direction.add_argument("motor", type=int, choices=(1, 2))
    direction.add_argument("polarity", type=int, choices=(-1, 1))
    direction.set_defaults(handler=lambda car, args: car.motor_direction_calibrate(args.motor, args.polarity))
    pulse = commands.add_parser("drive", help="command a short forward or reverse pulse")
    pulse.add_argument("--speed", type=number(-100, 100), default=20)
    pulse.add_argument("--seconds", type=number(0.05, 5), default=0.4)
    pulse.add_argument("--steer", type=number(-30, 30), default=0)
    pulse.set_defaults(handler=drive, motors=True)
    commands.add_parser("stop", help="zero each motor output").set_defaults(
        handler=lambda car, args: car.stop(force=True), motors=True)
    for name in ("follow-line", "approach"):
        feedback = commands.add_parser(name, help="run a bounded, sensor-guarded motion exercise")
        feedback.add_argument("--speed", type=number(1, 40), default=20)
        feedback.add_argument("--seconds", type=number(0.1, 10), default=2)
        feedback.add_argument("--stop-cm", type=number(10, 300), default=25)
        feedback.set_defaults(handler=lambda car, args: run_feedback(
            car, args.speed, args.seconds, args.stop_cm, follow_line=args.command == "follow-line"),
            motors=True)
    audio = commands.add_parser("play", help="play a generated tone or a supplied WAV")
    audio.add_argument("name", nargs="?")
    audio.set_defaults(handler=play)
    wav = commands.add_parser("record", help="capture a WAV from a QNX audio input")
    wav.add_argument("path", type=Path)
    wav.add_argument("--seconds", type=number(1, 300, int), default=3)
    wav.add_argument("--usb-mic", action="store_true", help="use direct USB capture for 08bb:2902")
    wav.set_defaults(handler=lambda car, args: print(
        (record_usb_mic if args.usb_mic else record_wav)(args.path, args.seconds)),
                     media_hardware=True)
    photo = commands.add_parser("snapshot", help="save a PPM from a configured QNX camera unit")
    photo.add_argument("path", type=Path)
    photo.add_argument("--unit", type=number(1, 64, int), help="camera unit (default: detected CSI camera)")
    photo.set_defaults(handler=lambda car, args: print(snapshot(args.path, args.unit)),
                       media_hardware=True)
    stream = commands.add_parser("stream", help="serve an MJPEG view of a QNX camera unit")
    stream.add_argument("--unit", type=number(1, 64, int), help="camera unit (default: detected CSI camera)")
    stream.add_argument("--bind", default="127.0.0.1", help="IPv4 address to listen on")
    stream.add_argument("--port", type=number(1, 65535, int), default=8080)
    stream.set_defaults(handler=lambda car, args: serve(args.unit, args.bind, args.port),
                        media_hardware=True)
    args = parser.parse_args(argv)
    if args.hardware and platform.system() != "QNX":
        parser.error("--hardware requires QNX")
    if args.hardware and args.command == "pwm-preview":
        parser.error("pwm-preview operates only in simulation")
    if not args.hardware and getattr(args, "media_hardware", False):
        parser.error("capture requires --hardware")
    bus = None

    def interrupt(_signum, _frame):
        raise KeyboardInterrupt

    previous = signal.signal(signal.SIGTERM, interrupt)
    try:
        if args.command in ("snapshot", "stream"):
            return args.handler(None, args) or 0
        bus = QnxBus() if args.hardware else SimBus()
        isolated = (tempfile.TemporaryDirectory(prefix="picar-sim-")
                    if not args.hardware and args.config is None else nullcontext())
        with isolated as directory:
            config = Path(directory) / "picar-x.conf" if directory else args.config
            with Picarx(bus=bus, revision=args.hat, config=config) as car:
                if getattr(args, "motors", False) and car.revision is None:
                    parser.error("specify --hat v4 or --hat v5 after checking the Robot HAT PCB")
                return args.handler(car, args) or 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"PiCar-X: {exc}\n")
    except KeyboardInterrupt:
        return 130
    finally:
        signal.signal(signal.SIGTERM, previous)
        if bus is not None:
            bus.close()


if __name__ == "__main__":
    raise SystemExit(main())
