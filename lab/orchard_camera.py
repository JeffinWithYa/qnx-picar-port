"""Move a single camera axis to the start of a sweep and across its travel."""

import math
import time


def sweep_axis(current, first, last, move_to, check_running):
    for target in (first, last):
        start = current
        distance = target - start
        frames = math.ceil(abs(distance) / 2.5)
        for frame in range(1, frames + 1):
            check_running()
            began = time.monotonic()
            t = frame / frames
            # Ease into and out of each leg, including the change of direction.
            angle = round(start + distance * t * t * (3 - 2 * t))
            if angle != current:
                move_to(angle)
                current = angle
            # Slow writes stretch the sweep instead of bunching up later steps.
            delay = .04 - (time.monotonic() - began)
            if delay > 0:
                time.sleep(delay)
    check_running()
