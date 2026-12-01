"""Run the PiDog agent's local head survey without scheduling a gait."""

import argparse
from pathlib import Path
import platform
import signal
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pidog-root", type=Path, required=True)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--model-port", type=int, metavar="PORT")
    parser.add_argument("--hardware", action="store_true")
    parser.add_argument("--arm", action="store_true")
    args = parser.parse_args()
    if args.model_port is not None and not 1 <= args.model_port <= 65535:
        parser.error("model port must be 1 to 65535")
    if args.hardware and (platform.system() != "QNX" or not args.arm
                          or args.config is None or not args.config.is_file()):
        parser.error("physical head motion requires QNX, local --arm, and a calibration file")
    sys.path.insert(0, str(args.pidog_root.resolve()))
    from qnx_pidog.hat import Robot, configure
    from qnx_pidog.sim import SimTransport
    from qnx_pidog.transport import QnxTransport

    def interrupt(_signal, _frame):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupt)
    if args.model_port is not None:
        from agent_mission import choose_intent

        try:
            intent = choose_intent(args.model_port, "Look left and right in place.",
                                   {"visible": False})
        except (OSError, ValueError, AttributeError) as error:
            print(f"PiDog agent hold: {error}", file=sys.stderr, flush=True)
            return 2
        print(f"PiDog agent intent={intent}", flush=True)
        if intent != "LOOK":
            return 2
    bus = QnxTransport() if args.hardware else SimTransport()
    configure(bus)
    head = None
    try:
        # PiDog's servo group uses P4 yaw, P6 roll and P5 pitch with a 45° pitch offset.
        head = Robot([4, 6, 5], "head", [0, 0, 45], args.config or "/dev/null")
        for yaw in (-15, 15, 0):
            head.servo_move([yaw, 0, 45], speed=70)
            print(f"PiDog agent survey yaw={yaw}", flush=True)
        return 0
    except KeyboardInterrupt:
        return 2
    finally:
        try:
            if head is not None:
                head.servo_write_all([0, 0, 45])
        finally:
            bus.close()


if __name__ == "__main__":
    raise SystemExit(main())
