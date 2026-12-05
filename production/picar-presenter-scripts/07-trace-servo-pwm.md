# 7. Trace steering, pan and tilt to servo PWM

> **Learning outcomes**
>
> - Move the steering and camera servos and explain how a requested angle becomes an electrical pulse.
> - Use the slider to predict the bytes in a steering command.

[All PiCar presenter scripts](../picar-presenter-script.md)

**On screen**

Use the codelab’s PWM slider before opening `Car::servo`, `servo_ticks`, `timer` and `duty`. Show steering at 0° and +30° in the slider. Then film the actual +10° steering and tilt commands, the returns to center and the `look` sweep. Keep the chassis fixed and leave room for linkage and gimbal motion. [Lesson 7](../../docs/codelab.md#7-trace-steering-pan-and-tilt-to-servo-pwm) · [Servo code](../../native/control.cpp)

**Say**

> Now let’s make the steering move. A servo is a small motor assembly that moves to a requested position. It gets that request as a repeating electrical signal. The signal goes high for part of each cycle, and the length of that high part tells the servo where to move. Changing the width of the high pulse is called pulse-width modulation, or PWM.
>
> The slider shows how we get from an angle to a signal. At 50 hertz, meaning 50 cycles each second, one cycle is 20 milliseconds. For zero degrees the high part lasts 1,500 microseconds, or 1.5 milliseconds. The HAT’s timer counts in steps called ticks. The code multiplies the high part’s fraction of the cycle by 4095 and rounds down to 307 ticks.
>
> Now match the number to the bytes on screen. Steering is connected to output P2, so the width register is `0x20` plus two, or `0x22`. The count 307 is `0x0133`, sent with the more significant byte first. The full request is `22 01 33`. If I move the slider to plus 30 degrees, the pulse gets wider and the request becomes `22 01 77`. The first byte stays the same because we’re still controlling steering.
>
> On the real car, pan means turn the camera left or right, and tilt means tip it up or down. Pan is P0, tilt is P1 and steering is P2. `Car::servo` keeps each motion within its limits and applies a saved correction for how that particular part was installed. That correction is a calibration offset. The same commanded angle can produce slightly different bytes on the actual car than on the example slider.
>
> Follow the first write. `timer()` sets up the timer shared by these outputs. It sets the cycle length and a divider, called a prescaler, that slows the board’s clock to the right rate. `duty()` sets how long a particular output stays high. Each `word()` call sends the register number and its value to the board with `devctl` and `DCMD_I2C_SEND`. Once that succeeds, the QNX manager has completed the transfer. To see how the servo actually responded, I look at the car.
>
> The timer on the HAT keeps making those electrical pulses even while the QNX program is waiting. A Linux program sending the same bytes would use the same HAT timer. The QNX operating system timer we’ll use later has a different job. It tells the control program when to check the sensors.

[QNX I²C send command](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.custom_bsp/topic/i2c/i2c_framework_DCMD_I2C_SEND.html) · [Robot HAT MCU register map](https://docs.sunfounder.com/projects/robot-hat-v4/en/stable/onboard_mcu.html)
