# 5. Interpret three reflectance channels

> **Learning outcomes**
>
> - Measure how the three downward-facing sensors respond to a bright surface, a dark line, and a drop-off.
> - Use your readings to set thresholds the driving code can use to tell them apart.

[All PiCar presenter scripts](../picar-presenter-script.md)

**On screen**

Use the low close-up of the three sensors and an overlay labeled left, center, right. Record a fresh `grayscale` command for the bright surface, each dark-strip position and the raised car. Show `Car::grayscale`, the `course.conf` example and its validation. [Lesson 5](../../docs/codelab.md#5-interpret-three-reflectance-channels) · [Calibration and ADC code](../../native/control.cpp) · [I/O interface](../../native/control.hpp)

**Say**

> These three sensors look down at the track and measure how much light comes back. That’s what reflectance means. Light and dark surfaces usually give different readings. The program reads the left, middle and right sensors on A0, A1 and A2, using the same converter we just used for the battery.
>
> I’ll put a bright surface under all three first, then slide a dark strip under the left sensor. Let’s see which of the three numbers changes. I’ll do the same in the middle and on the right. The order I see here is the order the driving code will use when it has to decide which way to turn.
>
> Now raise the sensor board a little. With the ground farther away, the light coming back can drop below what we saw over a dark line. I pick two cutoff values, called thresholds. One helps me decide whether I’m over the line. The lower one tells the car the ground might be missing. We call that the cliff threshold. I save those measured values in `course.conf`. The terminal numbers explain why we set them on the actual car and surface.
>
> Follow `grayscale()` in the code. Each of the three inputs takes one selection and two byte reads, so we make nine separate requests to the QNX I²C server. Each one has its own timeout. I also care about the total time to read all three, and they’re read one after another. If the strip moves while we measure it, those three values may describe slightly different moments.
>
> Compare the live result with a fixture, a known set of test readings. The same C++ rule can process either result. A different driver on Linux could provide these values too. That lets me test the decision separately from whether my QNX device connection and sensors are working.
