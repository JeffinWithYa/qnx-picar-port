"""Short feedback-driven examples for the PiCar-X codelab."""

from time import monotonic, sleep


def line_angle(reflectance, cliff):
    """Return a steering angle for one dark line. None means stop."""
    if cliff:
        return None
    dark = [position for position, bright in zip((-20, 0, 20), reflectance) if not bright]
    if not dark or dark == [-20, 20] or len(dark) == 3:
        return None
    return sum(dark) / len(dark)


def run_feedback(car, speed, duration, minimum, *, follow_line):
    tick = monotonic()
    end = tick + duration
    try:
        while monotonic() < end:
            distance = car.get_distance()
            if distance <= minimum:
                print(f"Stopped: {'no echo' if distance < 0 else f'obstacle at {distance:.1f} cm'}",
                      flush=True)
                break
            counts = car.get_grayscale_data()
            cliff = car.get_cliff_status(counts)
            angle = line_angle(car.get_line_status(counts), cliff) if follow_line else (
                None if cliff else 0)
            if angle is None:
                print(f"Stopped: {'cliff threshold' if cliff else 'line lost or ambiguous'} {counts}",
                      flush=True)
                break
            print(f"{distance:.1f} cm  reflectance={counts}  steering={angle:+.0f}", flush=True)
            remaining = end - monotonic()
            if remaining <= 0:
                break
            car.set_dir_servo_angle(angle)
            car.forward(speed)
            tick += 0.1
            sleep(max(0, min(tick, end) - monotonic()))
    finally:
        car.stop()
