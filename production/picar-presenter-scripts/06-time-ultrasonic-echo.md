# 6. Time an ultrasonic echo with QNX GPIO

> **Learning outcomes**
>
> - Use the time between a sound pulse and its echo to measure the distance to a target.
> - Check how the program handles a missing echo.
> - Explain why repeated readings can differ with the target held still.

[All PiCar presenter scripts](../picar-presenter-script.md)

**On screen**

Show the front transducers, a flat card and two tape-measure marks. Animate `trigger → rising echo edge → falling echo edge` and mark the echo high time. Highlight `range_cm`, `wait_level` and `gpio`, then run the live and `no-echo` fixture commands. [Lesson 6](../../docs/codelab.md#6-time-an-ultrasonic-echo-with-qnx-gpio) · [QNX GPIO and echo code](../../native/qnx_io.cpp)

**Say**

> This sensor estimates distance using sound, so I’ll call it sonar. I briefly turn on the trigger pin. The sensor sends a sound burst and gives us a signal called echo. On the PiCar, the trigger is D2, pin 27 in the Pi’s GPIO numbering. The echo is D3, pin 22. The echo signal rises from low to high and later falls back to low. The time spent high tells us how far the sound traveled.
>
> Sound had to travel to the target and back. At about 343 meters per second, a high time of two milliseconds is about 69 centimeters total, so the target is about 34 centimeters away. The code works in centimeters and includes that division by two in its multiplier. I’ll move the card between two marks and compare the readings to a ruler.
>
> Let’s trace one pin read. The descriptor from `/dev/gpio/msg` gives me the connection to the QNX GPIO server. `MsgSend` sends a message and waits for that server’s reply. The message starts with `_IO_MSG`, which tells the server to expect a device-specific request. The rest of the message tells the driver which manager it’s for, whether to read or write, which pin to use and what value to set. The operation can also set up a pin as an input or an output.
>
> Now look at what `MsgSend` takes after the connection number. I give it the memory holding my request and its length. I also give it memory for the reply and the maximum length, if I expect reply data. For a read, this code reuses the same block of memory and gets the pin level from `value`. For a write, I don’t need data back, but I still wait for the server’s result. If the kernel or server reports an error, `MsgSend` returns minus one and sets `errno`. That’s a different convention from the I²C `devctl` call.
>
> The loop checks the pin repeatedly until the level changes or its search window runs out. Repeatedly asking for a reading is called polling. Each request has its own QNX send-and-reply timeout. The loop has a separate 20-millisecond window to find the level. It records the time when it sees the driver’s reply. The trigger also holds the thread in a short, ten-microsecond software wait between two requests. I can use a logic analyzer, a tool that records electrical highs and lows over time, to see when the pins actually changed.
>
> I’ll keep the card still for three readings. Suppose the pin falls just after the driver sampled it high. The sensor’s pulse has ended, but our program learns that on a later reply. The gap can change from one reading to the next. In the course’s interrupt exercise the hardware wakes a driver thread in `InterruptWait`. Here we own an open connection to a driver. Our stopwatch follows the replies we receive from it. That’s why I’m taking several readings at the same mark. [QNX InterruptWait](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/i/interruptwait.html)
>
> On Linux I could open `/dev/gpiochipN`, ask for one pin with `GPIO_V2_GET_LINE_IOCTL` and, if the driver supports it, read an event when the pin changes. The event comes with its own timestamp. In our QNX lab the application infers the time from repeated reads. If it sees no echo, the driving program holds. If the message call itself fails, the error tells me to check the connection or driver.

[QNX Pi GPIO message ABI](https://github.com/qnx/Raspberry-Pi-Hardware-Component-Samples/blob/main/common/system/gpio/sys/rpi_gpio.h) · [QNX resource-manager custom messages](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.resmgr/topic/messages_HANDLING_io_msg.html) · [QNX MsgSend](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/msgsend.html) · [Linux GPIO line requests and edge events](https://docs.kernel.org/userspace-api/gpio/chardev.html)
