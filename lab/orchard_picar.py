"""Operate PiCar with the orchard node's calibrated native controller."""

import re

from lab.agent_mission import control
from lab.orchard_camera import sweep_axis
from qnx_picar.car import Picarx
from qnx_picar.sim import SimBus


# At the board's 50% speed setting the previous two-second run covered about 90°.
DEFAULT_DONUT_SECONDS = 8.0
CAMERA_STEPS = {
    "pan_left": ("pan", -15), "pan_right": ("pan", 15),
    "pan_up": ("tilt", 15), "pan_down": ("tilt", -15),
}
CAMERA_LIMITS = {
    "pan": (Picarx.CAM_PAN_MIN, Picarx.CAM_PAN_MAX),
    "tilt": (Picarx.CAM_TILT_MIN, Picarx.CAM_TILT_MAX),
}


def center_camera(args, check_running=None):
    if not hasattr(args, "manual_angles"):
        args.manual_angles = {"pan": 0, "tilt": 0}
    for axis in CAMERA_LIMITS:
        if check_running:
            check_running()
        # Each native servo write finishes before cancellation can start the
        # next axis. Keep the last confirmed position if the handoff intervenes.
        control(args, "servo", axis, 0)
        args.manual_angles[axis] = 0
    return "Camera centered."


def sweep_camera(args, action, check_running):
    horizontal = action == "sweep_horizontal"
    axis = "pan" if horizontal else "tilt"
    low, high = CAMERA_LIMITS[axis]
    first, last = (high, low) if horizontal else (low, high)
    # Keep one calibrated servo connection open for all the animation frames.
    bus = None if args.hardware else SimBus()
    with Picarx(config=args.config, revision=args.hat, bus=bus) as car:
        position = car.set_cam_pan_angle if horizontal else car.set_cam_tilt_angle

        def move_to(angle):
            position(angle)
            args.manual_angles[axis] = angle

        sweep_axis(args.manual_angles[axis], first, last, move_to, check_running)
    return "Camera swept right to left." if horizontal else "Camera swept bottom to top."


def manual_action(args, action, check_running):
    check_running()
    if action == "center_camera":
        return center_camera(args, check_running)
    if action in CAMERA_STEPS or action in {"sweep_horizontal", "sweep_vertical"}:
        if not hasattr(args, "manual_angles"):
            args.manual_angles = {"pan": 0, "tilt": 0}
        if action.startswith("sweep_"):
            return sweep_camera(args, action, check_running)
        axis, step = CAMERA_STEPS[action]
        low, high = CAMERA_LIMITS[axis]
        angle = max(low, min(high, args.manual_angles[axis] + step))
        control(args, "servo", axis, angle, check_running=check_running)
        args.manual_angles[axis] = angle
        return f"Camera {axis} set to {angle}°."

    if action not in {"donut", "left", "right", "forward"}:
        raise ValueError("Unknown PiCar manual action")

    try:
        if action == "donut":
            seconds = getattr(args, "donut_seconds", DEFAULT_DONUT_SECONDS)
            status = control(args, "donut", 100, seconds, check_running=check_running, timeout=seconds + 3)
        else:
            status = control(args, "jog", action, check_running=check_running)
    except BaseException:
        # A forcibly terminated controller might not have cleared motor PWM.
        control(args, "stop")
        raise
    motion = re.fullmatch(r"stop=(.+?) updates=\d+\b.* left_pct=(\d+\.\d+) right_pct=(\d+\.\d+)", status)
    if not motion:
        raise ValueError(f"Unexpected PiCar motion result: {status}")
    reason = motion[1]
    left, right = float(motion[2]), float(motion[3])
    duty = f"Wheel duty was {left:g}% left and {right:g}% right."
    if reason != "time budget":
        return f"PiCar stopped the {action} maneuver ({reason}). {duty}"
    if left == right == 0:
        return f"PiCar stayed parked. {duty}"
    if action == "donut":
        return f"Finished the {seconds:g}-second donut. {duty}"
    return f"{action.capitalize()} maneuver finished. {duty}"
