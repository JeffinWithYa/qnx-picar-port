# 12. Trace a complete drive

> **Learning outcomes**
>
> - Run a short, supervised line-following drive.
> - Use the printed stop reason and timing measurements to explain how a sensor reading changed the car’s behavior.

[All PiCar presenter scripts](../picar-presenter-script.md)

**On screen**

Show the overhead course photo, then the low wide correction shot and separate obstacle-stop shot. Keep both stop lines readable. Bring up `feedback`, the reflectance/sonar checks, and `Car::drive` with a highlighting pass over the four stages `echo → ADC → decision → HAT`. [Lesson 12](../../docs/codelab.md#12-trace-a-complete-drive) · [Loop](../../native/lab.cpp) · [Decision and motor writes](../../native/control.cpp)

**Say**

> Now let’s put it all together. I’ve checked that the wheels turn in the right direction and measured the light and dark values on this course. I’ll start slightly off center and run the line follower with the board version and sensor settings we’ve already set up.
>
> Let’s freeze the picture when the car starts to correct. The QNX timer wakes the loop with a pulse. The loop asks the GPIO driver for the sonar signal and asks the I²C driver for the three light readings. The C++ code decides which way to steer. The Robot HAT receives the new settings and keeps repeating the electrical signals between updates.
>
> For the second run I place a flat card in front of the sonar. The starting distance decides whether the car holds right away or approaches briefly. Once the distance is at or inside the car’s cutoff, I expect the terminal to show `stop=obstacle`. In the earlier missing-ground test it showed `stop=cliff threshold`. I’ll match the stop on screen with the reason the program printed.
>
> If the screen says `stop=control deadline`, pause on the timing line. The loop checks how late it woke, how much time remains after steering, and when the motor write finished. If the first tick wakes a whole 100 milliseconds late but still inside the overall run time, it can show zero motor updates and a wake-up delay of at least 100,000 microseconds. That pair of numbers tells me where to start looking. For a pass that did reach the motors, the sample-to-motor column includes time waiting for device services. I’ll use the actual stop reason from this take and point to its check in the code. [Drive loop](../../native/lab.cpp)
>
> Here’s another thing to watch for. The car can make a normal decision to stop because it sees an obstacle. A driver request can also fail and stop the run early. In that case the program’s cleanup tries to turn off the motor outputs. The terminal tells me which of those paths the code took. The view of the wheels tells me what the car actually did.
