# 8. Drive the rear motors on the correct HAT

> **Learning outcomes**
>
> - Identify your Robot HAT revision and check that the rear wheels turn in both directions on the bench.
> - Explain how the code stops the motors before reversing them.

[All PiCar presenter scripts](../picar-presenter-script.md)

**On screen**

Film the HAT marking and both raised wheels. Highlight the revision branch in `Car::drive`, the sign-change check, and `Car::stop`. Keep the selected `--hat` and actual revision visible in the forward and reverse pulse takes. [Lesson 8](../../docs/codelab.md#8-drive-the-rear-motors-on-the-correct-hat) · [Motor code](../../native/control.cpp)

**Say**

> Before I run the motors, I check the version printed on the board. V4 and V5 use different connections for the two rear motors. I match the board with `--hat` and explicitly enable motion with `--arm`. For this test, both rear wheels are off the bench and I can reach the power switch.
>
> The controller receives a signed number. Its sign indicates direction. Its size tells us how much of each electrical cycle to leave power on. That fraction is called the duty cycle. A higher duty cycle means a larger share of each cycle has power. When the car turns, the code reduces the duty cycle of the inside wheel.
>
> Look at the two versions in `drive`. On V4, pins 23 and 24 set direction, and HAT outputs P13 and P12 set the duty cycle. The controller uses a GPIO message for the direction and a separate I²C `devctl` call for the duty cycle. QNX sends those requests to two different driver processes. On V5, each wheel uses a pair of HAT outputs, P12 and P13 for one and P14 and P15 for the other. The code sets one output to zero before applying the duty cycle to the other. Each write is its own I²C request.
>
> When reversing during a run, the program first turns the outputs off and waits 20 milliseconds before applying power again. The stop routine tries every relevant output even if one write fails. If an error cuts the run short, the C++ cleanup code also tries to turn off the motor outputs. If a request times out, I use the bench view to check what the wheels actually did.
>
> Here’s one short forward run and one short reverse run. Watch both tires and the stop between the takes. On Linux the V4 version could use the kernel’s GPIO and I²C interfaces for the same sequence. On QNX I can see the reply from the GPIO manager and the result from the I²C manager as separate steps. That helps me tell how far we got if the sequence fails.

[QNX GPIO message ABI](https://github.com/qnx/Raspberry-Pi-Hardware-Component-Samples/blob/main/common/system/gpio/sys/rpi_gpio.h) · [QNX I²C transaction completion](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.custom_bsp/topic/i2c/i2c_framework_DCMD_I2C_SEND.html)
