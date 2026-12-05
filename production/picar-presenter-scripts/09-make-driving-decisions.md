# 9. Turn sensor samples into a driving decision

> **Learning outcomes**
>
> - Explain how a recurring QNX timer notification sets the pace of the driving loop.
> - Predict how the car handles a simulated obstacle, a drop-off, or a missing distance reading.
> - Observe the waiting thread and distinguish a late wake-up from time spent reading sensors and writing motors.

[All PiCar presenter scripts](../picar-presenter-script.md)

**On screen**

Start at `Tick` construction, then highlight `Tick::wait` and `feedback`. Draw a 100 ms timeline with separate marks for scheduled wake-up, actual wake-up, sensor samples, servo write and motor write. Keep the 200 ms receive timeout on a separate row. Run the three fixtures on QNX, then compare the obstacle fixture with the camera stream off and on. If an instrumented target is available, prepare one System Profiler trace with the controller and resource-manager threads highlighted. [Lesson 9](../../docs/codelab.md#9-turn-sensor-samples-into-a-driving-decision) · [Timing loop](../../native/lab.cpp) · [Decision code](../../native/control.cpp)

**Say**

> Now I want the car to repeat the same job ten times a second. Every 100 milliseconds it checks the sensors, decides what to do and updates its outputs if there’s still time. That repeated job is the control loop. Let’s look at how QNX tells the loop when to start.
>
> Earlier we saw how a driver uses a channel to receive messages. Here the car creates a private channel for its own notifications with `ChannelCreate(_NTO_CHF_PRIVATE)`. Private means another process can’t connect to it directly. QNX gives the program a channel number, `chid`. Then `ConnectAttach` connects the program to its own channel and gives me a connection number, `coid`. `_NTO_SIDE_CHANNEL` gives that connection a number outside the file descriptor range. The event uses the connection number to reach the channel. The waiting thread uses the channel number to receive it.
>
> Now look at `SIGEV_PULSE_INIT`. It prepares an event that sends a pulse. The code gives it the connection number, a priority setting, a code to identify the pulse and an optional value, which is zero here. The priority value `-1` means use the process’s initial priority. `timer_create` attaches that event to a timer. `timer_settime` then sets the first pulse and each repeat 100 milliseconds apart. The timer uses the monotonic clock, which measures elapsed time even if the calendar clock changes. The timer call itself is standard POSIX. Sending a pulse to a channel is the QNX part.
>
> In `wait`, the car calls `MsgReceivePulse`. If a pulse is already waiting, it gets it right away. Otherwise the thread sleeps until a pulse arrives or the wait expires. This time `TimerTimeout` watches `_NTO_TIMEOUT_RECEIVE`, the receiving state, for 200 milliseconds. A receive timeout reports `ETIMEDOUT`. The 200 milliseconds limits the wait for a notification. The 100 milliseconds sets how often we intend to drive the loop. Once the program finishes, it deletes the timer, then disconnects and removes the channel it was using.
>
> Follow one pass on the timeline. I mark when I meant to wake up and when I actually did. If I’m already a full cycle late, I stop. Otherwise I read sonar and the three sensors underneath. I check that the readings are fresh, that we got an echo and that nothing is 25 centimeters away or closer. Then I check for missing ground. With line following turned on, the pattern of dark readings tells me how to steer. Left, center and right suggest minus 20, zero and plus 20 degrees. If the pattern is ambiguous, the car stops. After setting the steering, it checks the remaining time again before changing motor power.
>
> Let’s catch the program asleep. I’ll paste the five-second clear-road example from the codelab. The ampersand runs it in the background. `pidin` uses its process number to show us the threads and timers before it exits. Between ticks I expect to see `RECEIVE`. The thread is waiting on its channel and another thread can use the processor. A snapshot can also catch it running. The timer listing lets me check the repeating interval separately. [QNX pidin](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/p/pidin.html)
>
> Now read the obstacle and cliff summaries side by side. The obstacle fixture normally completes three updates. The cliff fixture stops on the first sample. Even with zero updates the thread woke up to make that decision. `worst_wakeup_us` measures how late it resumed, including a wake-up that stopped the run. `worst_sample_to_motor_us` measures from the start of sampling until a motor write returns. On the cliff run it stays zero because there was no motor write. Each number is in millionths of a second. I’ll repeat the same input with the camera streaming and compare each column with its counterpart.
>
> On Linux I could make a timer that acts like a file descriptor with `timerfd_create` and `timerfd_settime`. I’d wait for that descriptor to become ready and call `read` to learn how many times it expired. Here QNX sends a pulse to the channel. On either system, a timer can become ready before the processor is free to run the thread. That’s why we measure. With QNX System Profiler I can see time spent ready to run separately from time spent waiting for a driver’s reply.

[QNX ChannelCreate](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/c/channelcreate.html) · [QNX ConnectAttach](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/c/connectattach.html) · [QNX sigevent and pulse fields](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/s/sigevent.html) · [QNX timer_create](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/t/timer_create.html) · [QNX MsgReceivePulse](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/msgreceivepulse.html) · [QNX System Profiler](https://qnx.com/developers/docs/8.0/com.qnx.doc.ide.userguide/topic/sysprof_editor.html) · [Linux timerfd](https://man7.org/linux/man-pages/man2/timerfd_create.2.html) · [Linux PREEMPT_RT differences](https://docs.kernel.org/core-api/real-time/differences.html)
