# 4. Read the Robot HAT battery ADC

> **Learning outcomes**
>
> - Explain how the car turns a raw sensor reading into battery voltage.
> - Check the calculation using a simulated reading.
> - Measure the live voltage on QNX and compare it with the Robot HAT V4’s battery lights.

[All PiCar presenter scripts](../picar-presenter-script.md)

## Start with what we want to measure

**On screen**

Start on camera with the stationary PiCar. Point out the battery and the Robot HAT, the board mounted on top of the Raspberry Pi. In the PiCar terminal, run `./picar-native battery` from the deployed directory and highlight `battery_v=7.74`. Then run `./picar-native --hardware battery` and show the actual reading. Cut to the two battery lights on the V4 board and show the voltage bands from the lesson. [Lesson 4](../../docs/codelab.md#4-read-the-robot-hat-battery-adc) · [SunFounder V4 battery indicators](https://docs.sunfounder.com/projects/robot-hat-v4/en/stable/hardware_introduction.html#battery-level-indicator) · [PiCar-X power and battery guidance](https://docs.sunfounder.com/projects/picar-x-v20/en/latest/_shared/pi_start/power_supply_robot_hat.html#power-on)

**Say**

> Before I ask this car to move, I want to know if the board is telling me to recharge. I can look at the two battery lights here on the Robot HAT. I can also ask our QNX program for the voltage behind that indication. By the end of this lesson, you’ll be able to take that reading, explain where it came from, and compare it with what the lights show.
>
> Let’s use the simulator first so we have an answer we can check by hand. I run the battery command in the PiCar terminal, and it prints 7.74 volts. In this run, the program used a built-in test number. Now I add the hardware flag and repeat the command. The program gets its input from the board this time, and I’ll record the value we see here.
>
> SunFounder gives us three bands for this V4 board. Above 7.6 volts, both battery lights come on. From 7.15 through 7.6, one lights up. Below 7.15, both turn off. That puts our simulated 7.74 in the two-light band. For the live reading, compare the number with the lights on the car here. If both lights are off while the board is powered, SunFounder’s PiCar-X guide says it’s time to charge.

## Explain how a voltage becomes a number

**On screen**

Reveal the measurement in four steps. Start with the battery, then the smaller voltage at A4, then the converter’s count, then the displayed battery voltage. Show the calculation beside `Car::battery()`. [Voltage conversion code](../../native/control.cpp#L149) · [SunFounder battery input](https://docs.sunfounder.com/projects/robot-hat-v4/en/stable/hardware_introduction.html)

**Say**

> The battery gives us a voltage. The program needs a number. The circuit that turns a voltage into a number is called an analog-to-digital converter, or ADC. On the Robot HAT, the battery measurement comes from an input labeled A4. A small circuit called a voltage divider feeds that input one third of the battery voltage so it fits the converter’s measuring range.
>
> The converter’s number is called a count. It has twelve binary digits, or bits, which gives us a scale from zero to 4,095. Our simulated count is 3,200. Divide 3,200 by 4,095 to find how far up the scale we are. Multiply by 3.3 volts, the top of the scale at A4. That’s about 2.58 volts at the input. Then multiply by three to undo the divider. Round at the end and you get the 7.74 volts we saw in the terminal.
>
> Here’s the same math in C++. The call to read input four gives us the count. In the formula, 9.9 is 3.3 times three, so the code can do that conversion in one line. Now let’s see where the count comes from when we use the real board.

## Show how QNX asks the board for the reading

**On screen**

Draw PiCar program → QNX I²C service → Robot HAT. Point out `0x14` over the link to the HAT and A4 inside the HAT. Show three transactions as separate rows. Label the first “select A4” and the next two “read high byte” and “read low byte.” Reveal the QNX request fields after showing what the board needs. [ADC code](../../native/control.cpp#L121) · [QNX transport](../../native/transport.c#L15) · [SunFounder channel table](https://docs.sunfounder.com/projects/robot-hat-v4/en/stable/onboard_mcu.html)

**Say**

> The Raspberry Pi and the Robot HAT share a connection called I-squared-C, short for Inter-Integrated Circuit. It uses two wires to let chips talk. You can think of the HAT’s address as the number that tells the Pi which chip it’s talking to. The default is written as zero-x-one-four. Zero-x marks a number written in hexadecimal, or base sixteen. Once we’ve addressed the HAT, we need to tell it which input to measure. The board’s manual gives us three bytes for input A4. They’re one-three, zero-zero, zero-zero, all in hexadecimal.
>
> In the C++ code, the HAT’s input codes count down from zero-x-one-seven for input A0. For A4, the code subtracts four to get zero-x-one-three. The helper named word sends that byte and the two zeros from the manual. Then the program asks for the first byte of the result and asks again for the second byte. We need two because each byte holds eight bits and the measurement has twelve. I’ll write those three steps on screen in order so we can keep track of what each QNX call does.
>
> On QNX, the program opens a device file for the I-squared-C connection, usually slash-dev-slash-i-two-c-one on this setup. It uses a function called dev-control, spelled `devctl`, to ask the service that owns that file to perform a transfer. QNX calls that service a resource manager. It runs as a separate process. Our program waits for the service to perform the transfer and reply.
>
> Zoom in on the first request. The header is the part that tells the service what to do. The field named slave is the driver’s name for the address of the chip we’re talking to. Len says we’re sending three bytes. The stop flag tells the service to end this transfer so the connection is available again. After those instructions come the three bytes that actually travel to the HAT to select A4. The two receive requests each give the address again and ask the service for one byte back. The transport copies the returned byte into the caller’s variable after the request succeeds.
>
> On a typical Linux setup, a program can select the I-squared-C device address with an input-output control call called `ioctl`, then use `write` and `read` through the kernel’s I-squared-C interface. The HAT still sees an input selection and two reads. In the QNX code we’re looking at, the address travels in every request to the separate service.
>
> Since the HAT remembers the last input it was asked for, the order matters. Imagine I’ve selected the battery and read the first byte. If a second program selects a floor sensor before I read the second byte, I can end up putting two unrelated pieces together. For the bench demo, I give this program the HAT to itself.

[QNX I²C send layout](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.custom_bsp/topic/i2c/i2c_framework_DCMD_I2C_SEND.html) · [QNX I²C receive layout](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.custom_bsp/topic/i2c/i2c_framework_DCMD_I2C_RECV.html) · [Linux I2C_SLAVE, read and write](https://docs.kernel.org/i2c/dev-interface.html)

## Put the bytes together and check your reading

**On screen**

Show `0C 80` as the two bytes for the simulated count. Underneath, reveal `12 × 256 + 128 = 3200` as you highlight `(high << 8) | low`. Return to the terminal output from the opening. Label the actual value from the take “Live battery voltage.”

**Say**

> Here’s what putting two bytes together means. It’s like getting the two parts of a number separately. The first part tells us how many groups of 256 we have. The second tells us how much is left over. In our test example, the first byte is twelve and the second is one hundred twenty-eight. Twelve groups of 256 plus 128 makes 3,200. In the code, shifting the first byte by eight positions makes room for the second byte, and the vertical bar combines them. From that point, the program uses the same conversion to volts that we checked earlier.
>
> Let’s go back to the live number we recorded at the start. If you’re following along, try explaining how the two example bytes became 7.74 volts, then match your own reading to the V4 battery lights. The HAT measured the electrical signal. QNX got the bytes back to the program. Our code turned those bytes into the voltage on screen.
