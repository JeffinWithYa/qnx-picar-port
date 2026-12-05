# PiDog on QNX presenter script

Read the **Say** passages aloud. **On screen** gives you the page, code and demo to prepare. Start each module facing the camera, then switch to screen capture or a bench close-up at the first cue. Narrate the readings from your take and leave a beat for viewers to predict each exercise. Allow roughly 40–50 minutes for narration plus time for demos. The linked codelab sections contain the full commands. [PiDog codelab](../../qnx-pidog-port/docs/codelab.md) · [Shot list](codelab-shot-list.md)

## Overview

**On screen**

Open the three-layer diagram on the codelab overview. Cut to a front and side view of PiDog. Point at the head pads, front sonar, chest LEDs, legs, tail and camera. Use a short clip of the C++ capstone as the preview and return to the diagram.

**Say**

> This is a PiDog V2 running QNX on a Raspberry Pi 5. In a few modules I’ll put a finger on one of the head pads and have the dog do a push-up, walk a short distance and look around. Before we do that, I want to trace what the program receives from each sensor and what it sends when it asks a servo to move.
>
> The diagram has three layers. My C++ controller samples inputs and chooses a small set of actions. QNX resource managers provide the GPIO, I²C and SPI interfaces. The physical parts at the bottom are the sensors, the HAT and the mechanisms. The calibrated motion runtime is a separate part of the application path. It knows how to turn an action like forward into the sequence of angles used by this dog.
>
> The QNX part is easiest to understand by following one request. In the I²C example, the application opens a path and sends a device-control request to a service process. The microkernel supplies the IPC and schedules the threads. That architecture makes the boundary between my application and the bus manager explicit. The code still uses familiar C++, file descriptors and processes, which gives us points of comparison to Linux or Windows.
>
> I’ll start with an assembled, calibrated dog and keep it stationary for the sensor exercises. We’ll use fixtures to see what the code does with known inputs, then compare with the hardware. By the end I’ll have built a new QNX device service for the IMU, run a model locally and traced a mission handoff from PiCar to PiDog over ROS 2.

[QNX System Architecture and IPC](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.sys_arch/topic/ipc.html)

## 1. Flash the QNX image and boot the Pi

**On screen**

Reuse the PiCar Imager capture with a PiDog card and console close-up. Display the Software Center package names, the boot partition filenames and a boot diagram. Show Ethernet first. Use a prepared side-by-side `ifconfig` take for the two-board Wi-Fi check. [Lesson 1](../../qnx-pidog-port/docs/codelab.md#1-flash-the-qnx-image-and-boot-the-pi)

**Say**

> I install two things through QNX Software Center after deploying the QNX Everywhere license. The SDP is the workstation development kit. The Pi 5 Quick Start Target Image becomes the contents of the microSD card. If the download comes in parts, I use the package’s README and unpack script to assemble the image. I check the completed file and choose it under Use custom in Raspberry Pi Imager. I confirm the card’s name and capacity, decline the Imager customization prompt, then wait for write and verification to finish.
>
> On the board, I insert the card while power is off, connect Ethernet and boot. Follow this little boot diagram. The FAT partition carries the files the Pi firmware can read and some configuration. The OS image filesystem loads early in boot. The user’s home directory is on the writable data partition, which is where I’ll test and replace the app. That separation is useful during development. I only need to rebuild and copy the binary for most of the changes we’ll make.
>
> If I use Wi-Fi, the image expects its own boot configuration. I use `wpa_supplicant.conf` for Wi-Fi and the `network` file for the hostname as documented for this image. There’s also a two-board wrinkle on some Quick Start releases. If PiCar and PiDog share the same Wi-Fi MAC, different IP addresses won’t keep the access point from confusing the two. I show the `ether` field on both consoles with `ifconfig bcm0`. If it matches, I follow the lesson’s backup and locally administered address procedure over a console or Ethernet. After the reboot I recheck both MACs and addresses and ping each board while both are connected.
>
> My checkpoint is the welcome screen or a board I can actually reach on the network. The QNX image determines which resource managers and drivers are present. It’s similar to deploying a configured Linux board image in that I need to know which image I booted. In the next step I’ll verify that from a program running on the dog itself.

## 2. Connect over SSH and deploy a first C++ program

**On screen**

Label the workstation and PiDog terminals. Use example values in the SSH config and show the `pidog-qnx` alias. Open `lab/hello_qnx.cpp` at the `uname` call, then show the executed native binary, companion Python script and `id` on the target. [Lesson 2](../../qnx-pidog-port/docs/codelab.md#2-connect-over-ssh-and-deploy-a-first-c-program) · [Hello C++](../../qnx-pidog-port/lab/hello_qnx.cpp) · [Companion script](../../qnx-pidog-port/lab/hello_qnx.py)

**Say**

> The window on the left is where I compile. The window on the right runs on PiDog. I’ve changed the initial console password and set up the `pidog-qnx` alias to point to the board’s numeric address. I can use that name for both SSH and file transfer. The codelab has the OpenSSH options that worked with this image if the Windows client hits a matching problem.
>
> I activate the SDP, choose `-Vgcc_ntoaarch64le` and build `hello-pidog` with C++17. The target selector chooses QNX headers and the little-endian ARM64 ABI the executable will use. The C++17 option selects language rules. ARM64 Linux and ARM64 QNX use the same processor family and different OS ABIs. Even when two programs contain compatible machine instructions, their loader and runtime assumptions can differ. If I get an executable-format error I go back to this compiler command. If the file exists but the shell says permission denied, I check the execute bit and the directory access.
>
> Look at the code before I run it. `uname` fills the structure with values from the running system. It’s a familiar POSIX call and gives me a very direct checkpoint. I copy the executable and the companion script, switch to the target shell and run them. The bench binary printed `QNX 8.0.0 RaspberryPi5`. The Python script establishes the target interpreter we’ll use later for the motion adapter. I use `id` to capture the groups. On the bench, the account had `gpio`, `spi`, `i2c` and `sensor`. I check the actual group list on my board before opening the device paths.
>
> I know where the build ran, where the executable ran and which account ran it. That last one becomes important as soon as I start opening device interfaces.

## 3. Find the drivers that own the devices

**On screen**

Put the device-node listing next to `id` and filtered `pidin ar`. Fill a small table for GPIO, I²C, SPI and Sensor Framework with pathname, group and server observed on this image. Use arrows from `open()` to the server and from `devctl()` to the operation. [Lesson 3](../../qnx-pidog-port/docs/codelab.md#3-find-the-drivers-that-own-the-devices)

**Say**

> I’m making a map of what the target exposes. Each row gets a pathname, a permission check and the process that serves it. `ls -ld` shows the path and its mode and group. `id` tells me whether the current account belongs to that group. `pidin ar` shows processes and arguments, so I can look for the resource manager started by this image. I’ll fill in the SPI row now because we’ll follow this same controller-zero, chip-select-zero path when we test sound direction.
>
> Here’s how the pieces fit. With QNX, a resource manager can register part of the pathname space. When I open `/dev/i2c1`, the connection leads to the I²C manager. I use the returned descriptor for subsequent requests. An I²C `devctl` carries the operation, slave address, byte count and data. The server owns access to the controller and replies with a status. The QNX kernel handles delivery and blocking between the application and service. A file-like interface gives us a common way to enter the service even though the operations are device-specific.
>
> Linux can expose a node such as `/dev/i2c-1` and handle an `ioctl` through the kernel I²C device interface. Windows has kernel-mode and user-mode driver frameworks. A Windows application can use `DeviceIoControl`, and in a UMDF path a kernel reflector routes the request to the driver host. Those are useful comparisons because all three can expose operations to an application. The path I’ll trace here is a POSIX-style QNX pathname and a separate QNX resource-manager process receiving the request.
>
> Let’s apply this distinction to debugging. A missing path sends me to the image and process list. An `EACCES` on open sends me to the account and mode bits. An I²C failure after a successful open sends me to the address, power and wiring. And if the IMU replies with a different ID, I have evidence that a transaction completed and a reason to check which chip and register I’m talking to. Each check moves me farther along the request path.

[QNX resource manager attachment](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/r/resmgr_attach.html) · [Linux I²C userspace interface](https://docs.kernel.org/i2c/dev-interface.html) · [Windows UMDF architecture](https://learn.microsoft.com/en-us/windows-hardware/drivers/wdf/detailed-view-of-the-umdf-architecture)

## 4. Cross-compile and transfer the port

**On screen**

Show the two build artifacts, the preparation script and the extracted `pidog-qnx` folder. Open the `Board` interface and point at backend selection in `main`. Run the two battery commands with labels **Fixture** and **Hardware**, and show the host alternative if you have a prepared host build. [Lesson 4](../../qnx-pidog-port/docs/codelab.md#4-cross-compile-and-transfer-the-port) · [Board interface](../../qnx-pidog-port/native/dog_lab.hpp) · [Backend selection](../../qnx-pidog-port/native/dog_lab.cpp) · [Bundle script](../../qnx-pidog-port/scripts/prepare.py)

**Say**

> We’ve built one C++ file. Now the Makefile builds the native controller and the shared compatibility library against the same QNX AArch64 ABI. The preparation script stages a pinned version of the upstream PiDog kit code alongside the adapters and includes its license. The bundle gives the native controller access to a calibrated motion runtime later on. I transfer the archive to `pidog-lab`, extract it in the target user’s home and keep the native binary beside the unpacked Python package.
>
> Open `dog_lab.hpp`. `Board` is the boundary the controller relies on. It can ask for touch states, range or a battery count and it can request a fixed action. In `main`, the hardware flag selects the QNX implementation on the target. The default implementation uses memory and repeatable responses. That lets me run the exact same C++ decisions in a host build or on a QNX board with fixtures before opening the physical devices.
>
> I’ll run `battery` twice. With no hardware flag, the count is 3200 and the conversion is about 7.736 volts. With the flag, I’m reading the HAT on this dog. I’ll save both values. If the fixture works and the hardware returns an error, that narrows the problem to the backend, the resource-manager interface or the physical path. I can use the device map from the previous lesson before touching the code that does the conversion.
>
> If you’re on Linux, macOS or WSL without a dog connected, the host-native build and tests are a good place to follow along. The policy and parsing can run there. The QNX-target run is where I verify the OS-specific transport, device access and the final hardware behavior.

## 5.1 Head touch pads through GPIO

**On screen**

Show the parent low-speed peripherals introduction, then a close-up of the pads and GPIO read code. Overlay a high idle trace and a low pressed trace. Record the four fixture lines, then the rear pad press and release beside the live output. Keep one hardware client on the device while probing. [Lesson 5.1](../../qnx-pidog-port/docs/codelab.md#51-head-touch-pads-through-gpio) · [QNX GPIO code](../../qnx-pidog-port/native/dog_qnx.cpp) · [Gesture probe](../../qnx-pidog-port/qnx_pidog/lab.py)

**Say**

> For this group of lessons I’ll start with a simulated input and then change one physical input at a time. The touch probe is a good example. On the fixture you’ll see neither, rear, front and neither. Let’s look at how the physical implementation produces those same booleans.
>
> These head pads use BCM 27 and 22. The input pull-up makes the idle level high. When I press a pad, its controller pulls the line low. That’s why the two GPIO reads have a logical negation in front of them. A zero at the pin becomes true in the C++ object. I’ll read the actual `rear` and `front` values while the close-up shows what my finger did.
>
> At the QNX boundary, this `gpio()` helper fills an `_IO_MSG` header with the GPIO manager ID, the operation and the pin. It sends the message on the connection opened as `/dev/gpio/msg`. For a read it receives a reply containing the level. My thread can block during send or reply, and the code prepares a timeout for those states. On Linux the comparable pin request generally uses a GPIO character-device interface. The active-low meaning comes from the hardware on both systems. The request shape and the provider are specific to this QNX image.
>
> The native probe reads four times at roughly quarter-second intervals. I’ll hold the rear pad as I start it, then release it while recording. Next I’ll try a very quick tap. Four idle samples establish four observations. A short press between them can pass unseen. The slide probe uses more samples and reports the kit’s `L`, `R`, `LS` and `RS` events so I can compare physical pad states with the higher-level gesture. Remember that difference when we later require a fresh touch to start motion.

[Linux GPIO character-device API](https://docs.kernel.org/userspace-api/gpio/chardev.html) · [QNX kernel timeouts](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/t/timertimeout.html)

## 5.2 Ultrasonic ranging through GPIO

**On screen**

Frame the transducers, ruler and card at 30 cm and 60 cm. Draw the trigger and echo waveform with rising and falling timestamps. Highlight `wait_echo()` and the return of `std::nullopt`. Show the fixture and log five readings at each physical mark, then sample in open space. [Lesson 5.2](../../qnx-pidog-port/docs/codelab.md#52-ultrasonic-ranging-through-gpio) · [QNX range code](../../qnx-pidog-port/native/dog_qnx.cpp)

**Say**

> I’ll stand a flat card in front of the dog. BCM 4 sends the trigger and BCM 17 receives the echo. In code I wait for the line to be idle, hold the trigger high for at least about ten microseconds from the application’s timing, then lower it and look for rising and falling echo edges. `wait_echo` bounds the search for each level with a 17-millisecond monotonic deadline. The code also spaces successive pings.
>
> The width of the high echo pulse stands for the time out to the object and back. Take a two-millisecond pulse, multiply by the speed of sound and divide by two. That’s about 34.3 centimeters. The coefficient 17,150 performs the unit conversion and division when the time is in seconds. I’ll read several samples at 30 and 60 centimeters so we can see both the direction of the change and the spread. When I turn it toward open space, I’ll report whether it actually found an echo or timed out.
>
> The timing here is measured after GPIO server replies. The short trigger busy wait avoids asking a normal sleep to wake us in ten microseconds, and scheduling and IPC still affect the practical output. A logic analyzer lets me compare the electrical pulse with the timestamps on screen. A tighter design might acquire timestamps closer to the device or use the optional I²C ranger, which measures the echo internally. The codelab includes a fixture for that adapter at `0x57`.
>
> One code distinction matters for motion. When no edge arrives, the probe can return an empty optional. A transport error is handled through the failing GPIO call and its error status. The first means I lack a distance reading. The second tells me the transaction itself failed. Our later gait guard treats absent range as a reason to hold.

## 5.3 Battery ADC through I²C

**On screen**

Reuse the simulated and hardware battery output, with the HAT connection close-up. Open `battery_adc()`, `bound_transfer()` and the conversion function. Highlight the register in the payload, the seven-bit address in the request and each separate byte read. [Lesson 5.3](../../qnx-pidog-port/docs/codelab.md#53-battery-adc-through-i²c) · [QNX battery backend](../../qnx-pidog-port/native/dog_qnx.cpp) · [Conversion](../../qnx-pidog-port/native/dog_lab.cpp)

**Say**

> We printed the battery voltage in Lesson 4. Now I’m going to earn that number from the bytes. The HAT microcontroller selects battery ADC channel A4 when it receives the command `13 00 00`. On the bench the HAT answered at seven-bit address `0x15`. The native backend opens `/dev/i2c1`, requests 100 kilohertz and puts the selected address in the QNX request. The channel selector goes in the HAT payload.
>
> The code prepares a monotonic timeout for the next send and reply wait, writes the command and then does two distinct one-byte reads. The first is the high byte and the second is the low byte. The I²C wrapper returns the status of `devctl` directly. Each result has to succeed before I combine the bytes. For our fixture `0c 80`, shifting `0c` and OR-ing `80` produces 3200. The C++ conversion checks the count is at most 4095, then multiplies by 9.9 volts and divides by 4095. That gives about 7.736 volts. I compare that with whatever the real battery reports today.
>
> Pause here and predict what happens if I swap the bytes. `80 0c` becomes `0x800c`, which is 32,780. It fails the 12-bit range check. That’s a useful diagnostic because a mistaken byte order can yield a number even when communication worked perfectly.
>
> A lock inside this one program can serialize its own callers. It can’t coordinate with another process that selects a different HAT ADC channel between these requests. Even with a resource manager arbitrating the bus, I need a single owner or coordination for the full application-level operation. That device-state issue applies on another operating system too.

## 5.4 SH3001 accelerometer and gyroscope through I²C

**On screen**

Show the supported dog level and tilted. Open `imu_id()`, `imu_sample()` and `signed_axis()`. Use a twelve-byte strip with six little-endian pairs. Run the native fixture, the hardware probe and the independent ID command as in the lesson. [Lesson 5.4](../../qnx-pidog-port/docs/codelab.md#54-sh3001-accelerometer-and-gyroscope-through-i²c) · [Register access](../../qnx-pidog-port/native/dog_qnx.cpp) · [Axis decoding](../../qnx-pidog-port/native/dog_lab.cpp)

**Say**

> The SH3001 provides three acceleration and three angular-rate readings. First I check it’s the chip I think it is. The sensor address is `0x36`. Register `0x0f` should contain `0x61`. Notice how those numbers have different roles. The address selects a device on the bus. The register selects a value inside it. The returned byte identifies the chip. I’ll cross-check that last step with the image’s `isendrecv` utility.
>
> Once the ID matches, we request twelve bytes starting at register `0x00`. The code calls `DCMD_I2C_SENDRECV` to send the register selector and receive data as one combined bus request. That keeps the register select and readback together. This is a useful contrast with the HAT ADC’s separate operations. The chip’s protocol determines the transaction we ask the QNX bus manager to perform.
>
> The bytes arrive in low-high pairs. For the fixture the first pair is `00 c0`. I put the high byte on the left to get `0xc000`. As an unsigned number that is 49,152. The high bit is set, so I subtract 65,536 to interpret it as signed and get minus 16,384. I do that for all six axes. These are raw counts. A physical-unit conversion depends on the configured full-scale range, and the upstream adapter supplies initialization and calibration.
>
> Here’s a live check with the servos idle. I read the dog supported level, then support it at a different angle. See which acceleration axes change as gravity projects onto them differently. If I want to show gyro response I capture a reading during the turn. A stationary tilt shows orientation in the acceleration readings, while the gyro responds to turning. Later I’ll put the same sensor protocol behind a new QNX pathname so another process can get all six values through one request.

## 5.5 Eleven RGB chest LEDs through I²C

**On screen**

Open the `lights()` preview and the HAT’s block-write adapter. Show a three-row R/G/B diagram with two unused columns and eleven outputs. Play a close-up of the cyan fade, then pose the magenta exercise before revealing the changed bytes. [Lesson 5.5](../../qnx-pidog-port/docs/codelab.md#55-eleven-rgb-chest-leds-through-i²c) · [Native payload preview](../../qnx-pidog-port/native/dog_lab.cpp) · [HAT adapter](../../qnx-pidog-port/qnx_pidog/hat.py)

**Say**

> The same bus that brings sensor readings back also sends commands out. Here I use it to drive the eleven LEDs on the chest. I’ll start from the C++ preview of a single dim cyan frame, with red zero, green 32 and blue 32.
>
> Read the rows in the diagram. Each row is a color plane. It starts with a register byte at `0x20`, `0x30` or `0x40`, then two zeros for the unused matrix columns, then the eleven component values. The program prints in hex, so decimal 32 appears as `20`. In the red row the eleven values are zero. In green and blue they’re `20`. The preview lets me check the layout before commanding a live board.
>
> The actual animation comes from the kit renderer inside the unpacked bundle. I follow `display()` to `write_i2c_block_data()`. The adapter prefixes the register and sends the brightness bytes to address `0x74` through the QNX I²C path. The renderer steps between frames and clears the display on exit. When the close-up shows all eleven lights fade together, we’ve exercised the animation, the bus and the physical board. The preview alone exercises byte construction.
>
> Here is the prediction. For dim magenta I change red to 32, green to zero and leave blue at 32. That turns the `0x20` plane on, turns the `0x30` plane off and leaves the `0x40` plane the same. I’ll show the preview after rebuilding and then run the physical magenta command. Another OS can send the same LED register bytes. This adapter changes how the buffer reaches the bus while keeping the kit’s device behavior.

## 5.6 Sound direction through GPIO and SPI

**On screen**

Show the SPI path from Lesson 3 and a two-arrow diagram, `GPIO ready` and `SPI six-byte exchange`. Highlight the `ears()` backend and bearing formula. Keep both the stationary dog and the clap position visible in two takes, then show the two measured bearings. [Lesson 5.6](../../qnx-pidog-port/docs/codelab.md#56-sound-direction-through-gpio-and-spi) · [SPI and GPIO backend](../../qnx-pidog-port/native/dog_qnx.cpp) · [Bearing conversion](../../qnx-pidog-port/native/dog_lab.cpp)

**Say**

> The sound-direction board gives me a bearing. I’ll run the fixture first, then clap on either side of the dog during the hardware probe’s two-second listening window. Watch this active-low ready line on BCM 6. The C++ backend waits for the board to indicate that an event is ready, then exchanges six bytes on SPI. If the window closes without an event, the probe reports `no sound event` and I investigate the ready line before changing any bearing calculation.
>
> The device path is `/dev/io-spi/spi0/dev0`, controller zero and chip select zero. The backend configures 8-bit words, most significant bit first at 10 megahertz. The QNX `DCMD_SPI_DATA_XCHNG` call carries the byte count and the buffer for the full-duplex transfer. The code re-arms the ready detection after reading. A Linux `spidev` path also offers an `ioctl` for full-duplex transactions. I’m using the QNX SPI manager’s device command here, with a separate GPIO message path for ready.
>
> Look at the last two bytes of the fixture `00 00 00 00 96 00`. The module places the low byte of the angle first. That is a rule about the order of bytes in a field. MSB-first describes the order of bits within each byte on the bus. `96 00` decodes to hexadecimal `0x0096`, or 150 degrees. The controller validates it’s below 360 and maps it into the dog’s body frame using `(520 - raw) % 360`. That yields 10 degrees for this input. On the two claps I’ll report the measured bearings and compare them with the positions on camera.
>
> Keep those results in mind for multimedia. We received an angle from a device that processed the sound. To record speech we’ll look for a PCM endpoint and inspect its samples.

[Linux SPI userspace API](https://docs.kernel.org/spi/spidev.html)

## 6. Follow a servo command from angle to pulse

**On screen**

Show the PWM slider, then `pidog-native pwm`, the channel table and `servo_write_all()` and `servo_move()` in the HAT adapter. Alternate the slider with a close-up from the capstone’s head and tail motion. [Lesson 6](../../qnx-pidog-port/docs/codelab.md#6-follow-a-servo-command-from-angle-to-pulse) · [Native PWM preview](../../qnx-pidog-port/native/dog_lab.cpp) · [Calibrated servo adapter](../../qnx-pidog-port/qnx_pidog/hat.py)

**Say**

> Let’s trace one angle all the way to a pulse. The tail is P9. At zero degrees the pulse is 1,500 microseconds. A 50-hertz signal has a period of 20,000 microseconds. I multiply that fraction of the period by 4095 and truncate, which gives 307 ticks. That’s hexadecimal `0x0133`. The channel selector is `0x20` plus nine, so the whole width write for the tail is `29 01 33`. The width is high byte first, a convention you can compare with the low-byte-first IMU sample.
>
> I’ll move the slider to plus 45 degrees. Try the arithmetic before I reveal the result. It gives a width of 2,000 microseconds, 409 ticks and `29 01 99`. If the same calibrated angle went to head yaw on P4, the width would stay the same and the register would be `0x24`. Now look at the channel table. The legs use eight channels, two angles per leg. The head adds yaw, roll and pitch, and the tail uses one channel. P9 shares timer group 2 with P8, P10 and P11. If I reprogram that group’s prescaler, I affect multiple outputs.
>
> The native preview computes the bytes without exercising a servo. In the motion runtime, `servo_write_all()` adds the saved offset for each actuator and `servo_move()` accounts for movement from the last frame. That delay is there to let the mechanism travel before continuing. The electrical period comes from the HAT’s timer and is a different quantity. Code can acknowledge a requested movement after its software settling time. To establish the physical position I need independent evidence, such as the camera shot or a position sensor.
>
> If I drove this HAT from Linux or Windows, I’d still use the board timer to generate the waveform. The QNX-specific part is the request path into the I²C manager. The calibration stays with this robot, regardless of which OS I use to construct the command.

## 7.1 Speaker and microphone

**On screen**

Start with the parent multimedia introduction and show the three sources, SPI bearing, PCM audio and camera frames. Build the chime, highlight `write_chime()`, and show `wc -c cue.wav`, the endpoint listings and the renderer. Prepare a short playback take or the bench result, clearly labeled, and a quiet-versus-speech waveform if a PCM input works. [Lesson 7.1](../../qnx-pidog-port/docs/codelab.md#71-speaker-and-microphone) · [Chime generator](../../qnx-pidog-port/lab/pidog_chime.cpp) · [Media adapter](../../qnx-pidog-port/qnx_pidog/media.py)

**Say**

> The clap test gave us an angle. For audio I want an actual sequence of samples. I’ll start by making a known audio file in C++, then test whether QNX has a route that can play or record it. This lets me verify file generation even on the bench image where the hardware endpoint lists were empty.
>
> In `write_chime`, the sample index becomes time when I divide it by the 16,000-hertz sample rate. The sine wave gives a 660-hertz tone. A second sine term tapers the beginning and end, and a scale factor of 6,000 gives a peak well within the signed 16-bit range. The helper writes the RIFF and WAVE fields in their required byte order. There are 3,200 frames in two tenths of a second, one channel and two bytes per frame. That gives 6,400 sample bytes plus the 44-byte header, or 6,444 bytes. I’ll compare that with `wc -c` on the target.
>
> Next I check `aplay -l` and `arecord -l` and inspect `io-snd` and the multimedia renderer. Generating the file uses ordinary file I/O. For actual playback, `mmrplay` submits it to the renderer, which needs a configured output. If I have a working USB output I’ll name that device in the video. If I have no endpoint I’ll copy the chime to the workstation and say explicitly where the playback is happening. A desktop audio stack also has separate file decoding, routing and hardware. The QNX tools show me which of those layers I’ve exercised on this image.
>
> If the capture route is available, I record three seconds of quiet and three seconds of speech using the PCM device from the inventory and a supported format. I’ll play the voice file back through the confirmed output and show the signed sample peaks. A changing waveform and intelligible playback are stronger evidence about the acoustic path than a file that simply opens. The port’s `record_wav()` also puts a timeout around the recording process. I’ll label the actual result, including file generation verified if that’s the stage we reached on this dog.

## 7.2 Camera, buffers and QNX pulses

**On screen**

Show `/dev/sensor`, the unit list, the OS event sample and `pattern.ppm`. Label unit 1 **Generated pattern** and unit 2 **Playback** for the bench image. Draw a small pulse arrow and a separate frame-buffer arrow from the service to the client. Highlight `ChannelCreate`, `ConnectAttach`, `TimerTimeout`, buffer retrieval and return, then verify the file size. [Lesson 7.2](../../qnx-pidog-port/docs/codelab.md#72-camera-buffers-and-qnx-pulses) · [Snapshot client](../../qnx-pidog-port/native/snapshot.c)

**Say**

> I’m starting with a frame source that behaves the same each time. In the unit inventory on this PiDog, unit 1 generates a pattern and unit 2 replays data. I can exercise Sensor Framework without a physical camera. If I want a real frame, I first confirm the sensor, connector and driver registration, then choose a unit from the configuration on my image. The companion PiCar lab covers an OV5647 driver and an NV12-capable client.
>
> I’ll start with the system event example. When I see a viewfinder event, I’ve exercised that much of the service. With the Camera API SDK packages installed on the workstation, I build and deploy `pidog-snapshot`. The program uses the QNX C ABI and requests RGB8888. Look at the arrows on this diagram. `ChannelCreate` makes the receive channel and `ConnectAttach` gives the event a destination. The camera service uses a registered event to send a pulse through that connection. When `MsgReceivePulse` returns, the pulse tells the client it can ask for a frame. The pixels are in the separately managed buffer.
>
> The QNX kernel timeout limits the receive wait to five seconds in this example. When a frame is ready, the program uses the event key to get the viewfinder buffer. The source has four bytes per pixel and may have row padding, so the converter steps by the source stride and emits three RGB bytes per pixel for the PPM. Whether saving succeeds or fails, the borrowed buffer goes back. Then the client stops the viewfinder, disables the event and tears down its connection and channel. On Linux, a V4L2 streaming client has the comparable obligation to queue a finished buffer back. Here the QNX interface gives me the pulse and separate Camera API ownership calls.
>
> Now do the size check with me. The P6 header on the bench was `1280 720` with a maximum component value of 255. Multiply 1280 by 720 by three, then add the 16-byte header. That gives 2,764,816 bytes. I’ll check it on the target and open the copied image. For a separately configured physical camera, cover and uncover the lens between frames and label the unit and format. The generated image establishes that the service and client path works. A physical frame that changes with the scene establishes the sensor path too.

[QNX pulse receive](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/msgreceivepulse.html) · [Linux V4L2 memory-mapped streaming](https://docs.kernel.org/userspace-api/media/v4l/mmap.html)

## 7.3 Write a QNX resource manager for the SH3001 IMU

**On screen**

Use the lesson’s three-process table and diagram `imu-client → /dev/pidog-imu → imu-service → /dev/i2c1 → I²C manager → SH3001`. Show the starter host test and completed decoder. Run the fixture and live service in separate takes with two terminals. Use the built-in **Which layer answered?** trace examples before revealing each answer. [Lesson 7.3](../../qnx-pidog-port/docs/codelab-driver.md#73-write-a-qnx-resource-manager-for-the-sh3001-imu) · [Starter decoder](../../qnx-pidog-port/lab/driver/starter/decode.hpp) · [Sensor protocol](../../qnx-pidog-port/lab/driver/sh3001.hpp) · [Service](../../qnx-pidog-port/lab/driver/imu_service.cpp) · [Client](../../qnx-pidog-port/lab/driver/imu_client.cpp)

**Say**

> So far we’ve used device interfaces that the QNX image already provides. I’m going to add one of our own. The client will open `/dev/pidog-imu` and request a complete sample. The service owns the SH3001 register protocol and the public result format. When the service accesses hardware, it becomes a client of the existing BSP I²C resource manager. The bus manager still owns bus arbitration and the controller. There are two separate request and reply boundaries in this diagram.
>
> First I implement `signed_le16` on the workstation. The starter fails on `00 80`, which should be minus 32,768. Combine the first byte with the second shifted by eight. If bit 15 is set, subtract 65,536 before returning the signed result. I’ll stop here so you can try `01 00`, `ff 7f` and `00 ff`. The answers are one, 32,767 and minus 256. The host tests also verify the wrong-chip case, transfer errors at either read and that a failed read leaves the output untouched.
>
> Inside `read_sample` I read `0x0f`, expect `0x61`, then read twelve bytes at `0x00`. Each register read uses a combined select-and-read operation. The ID read and the block read are two different requests. The service assembles a fixed-width 14-byte result on this target, two bytes of chip ID plus six signed 16-bit axes. The `__DIOF` command in the shared header encodes its direction and type size. I keep this public reply format separate from the raw sensor layout.
>
> Here’s the QNX plumbing. `iofunc_func_init` installs default handlers for opening and inspecting the node. I replace the device-control entry with `sample_devctl`, set read-only device attributes and call `resmgr_attach` with the pathname and handler tables. `dispatch_block` waits for work and `dispatch_handler` routes it. This service handles one request at a time. A slow transfer occupies that thread and can delay another client. Linux can also expose a device through a driver and an `ioctl`, or define its own userspace service. What we’re doing here is registering a QNX pathname directly from a service process and using the QNX dispatch library for the file-like IPC.
>
> Zoom into the handler. It lets the default helper handle standard commands first. An unknown command falls through to `ENOTTY`. For our custom command I inspect the open control block for read access and return `EBADF` if it’s missing. I validate both the size the client declared and the destination capacity reported by the kernel before invoking the backend. On success I write the reply header and `ImuSample`, then use `_RESMGR_PTR` to tell the library which bytes to return. The client gets any error directly as the `devctl` status.
>
> Now I’ll cross-build the service and client and deploy them to QNX. The fixture runs behind the very same pathname and dispatch code. The service uses `sudo` on the development image to register the node. The client opens it read-only. Watch a valid sample, then a short request, then another valid sample. The 13-byte request yields `EMSGSIZE`, with zero reads of the sensor protocol. With a chip ID of `0x60` there was one successful register read and the service returns `ENODEV`. With `EIO` on the twelve-byte read, two reads were attempted and the bus error reaches the client. I’ll pause at each built-in trace and ask which layer generated the result.
>
> Finally I stop the service and show that the client can’t open the path. I initialize the physical sensor once with the kit adapter, restart the service with its hardware backend and repeat the client with the supported dog at two angles. The live path branches from the fixture at the call into `pidog_i2c_read_register`. Host tests checked decoding and error propagation. The target fixture checked the pathname, dispatch and reply. The live tilt checks that the data travels all the way from the SH3001 through both QNX resource managers to the application.

[QNX resource-manager attachment](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/r/resmgr_attach.html) · [QNX device-control handler example](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.getting_started/topic/s1_resmgr_devctl_simple.html)

## 8. Combine input, motion and timing

**On screen**

Draw `release → press → push-up → range → gait cycle → range → gait cycle → look → settle` and a branch from each range check to hold and settle. Run the clear and blocked fixtures, then play an uncut native hardware take. Follow `capstone()` to `MotionWorker` and `qnx_pidog.codelab_motion`. Keep the kit showcase label on any separately filmed kit demo. [Lesson 8](../../qnx-pidog-port/docs/codelab.md#8-combine-input-motion-and-timing) · [Controller](../../qnx-pidog-port/native/dog_lab.cpp) · [Native worker](../../qnx-pidog-port/native/dog_qnx.cpp) · [Calibrated motion helper](../../qnx-pidog-port/qnx_pidog/codelab_motion.py)

**Say**

> Now let’s make the dog do one bounded task. I want a fresh touch, a push-up, up to two forward gait cycles, then a look and a settle. Starting with the fixtures means I can check how the controller reacts without any leg movement.
>
> In `await_touch`, the dog has up to 20 seconds to see both pads released and then either pad pressed. A pad that is held down at startup doesn’t count as a fresh touch. The loop samples, pauses briefly and checks elapsed monotonic time. After a valid touch, `step()` sends one fixed action and logs completion after the backend returns. Before each forward cycle I call the sonar. A number below 30 centimeters, a nonfinite result or missing range sends me to hold and settle. Exactly 30 centimeters passes the comparison in the code.
>
> Watch the clear trace first. It completes the push-up, checks range, finishes two forward cycles and then looks and settles. In the blocked fixture, 42 centimeters lets the first cycle finish and the second reading of 12 centimeters stops the next cycle from starting. It settles from there. What do you think happens if I change that second reading to exactly 30? I’ll show the branch and the updated host trace, then restore the fixture and rerun the test. A range sample authorizes the next cycle. A newly appearing obstacle mid-cycle would require another design and measurement to bound stopping distance.
>
> Let’s follow an action across the processes. On QNX, `MotionWorker` creates a local socket pair and uses `posix_spawnp` to start the calibrated Python helper. See the single action byte sent over the socket. The native process waits for the matching acknowledgment after the helper finishes that phase. The upstream runtime turns a gait into calibrated joint frames. The HAT keeps generating PWM between updates. The helper leaves the trigger and echo pins to the native controller for this session. The socket pair and process spawning are familiar POSIX mechanisms I could use on Linux too. The board-specific I/O requests go through the QNX resource-manager paths we traced earlier. This dog capstone advances by phase acknowledgments. The companion PiCar uses a periodic QNX pulse to pace its drive loop.
>
> For the physical take I’m on a clear, level floor with a calibrated dog and the power switch reachable. You’ll see my hands clear until the prompt. Then I touch once. Watch all four feet as the dog walks and watch the head during the look phase. This is the native capstone. The longer kit showcase has its own interface and gait sequence. When the dog settles, I have the action log, the range checks and the visible movement from the same run.

## 9. Give PiDog a local survey mission

**On screen**

Draw `instruction → loopback model service → LOOK or HOLD → C++ survey worker → calibrated adapter → HAT`, with the yaw and `+` acknowledgment arrows between worker and adapter. Show the host worker, `LOOK` and `HOLD` replays, invalid and valid receipts, model-backed simulation, the model-off take, and an optional physical head-only survey. [Lesson 9](../../qnx-pidog-port/docs/codelab-missions.md#9-give-pidog-a-local-survey-mission) · [C++ survey](../../qnx-pidog-port/lab/missions/survey.cpp) · [Agent and head adapter](../../qnx-pidog-port/lab/missions/agent.py)

**Say**

> I want PiDog to look around in place. I’ll first run the same C++ survey skill on my workstation. It prints three positions, minus 15 degrees, plus 15 degrees and back to zero. The replay adapter takes those positions through a simulated HAT, and `HOLD` exits with status two before it opens a head adapter. A survey in this module is those yaw movements. Taking a photo is the separate camera operation we already covered.
>
> Watch how a single pose crosses the process boundary. In `--frames` mode the worker writes a yaw to its output pipe and flushes it. Then it waits on the input pipe for exactly one plus sign. `poll` lets the thread sleep while the adapter works. Each frame has a 1.5-second steady-clock deadline. If a wait gets interrupted, the code recomputes the remaining time, so repeated interruptions can’t keep extending the budget. I’ll feed the exercise an exclamation point first. The worker prints the first yaw, reports an unacknowledged frame and exits. With three plus signs it can progress through all three frames.
>
> In the real adapter path, the three head channels are P4, P6 and P5. Yaw comes from the worker, roll stays at zero and pitch is held at its configured survey value. The adapter validates the yaw, applies a calibrated move and sends the receipt after the software settling step. That receipt tells me the adapter completed its command path. Actual position needs independent observation. On a physical take, the camera can show that the head moves left, right and center while the feet stay still. The adapter requests center during cleanup.
>
> Now I cross-build the worker with the QNX SDP and copy the model to the board. The lesson uses the pinned QNX AArch64 llama.cpp build and Qwen2.5 GGUF. `llama-server` loads it on the Pi 5 and listens on loopback. A Python client sends the instruction to that local service. The grammar accepts digit two or three. I validate the result again and map it to `LOOK` or `HOLD`. The only movement implementation supplied to this worker is the head sweep. A plausible-sounding model response can’t create a new skill or servo angle.
>
> I’ll show the survey prompt, then “Walk to the door.” I expect `LOOK` for the survey and `HOLD` for the walking request. I’ll report the choices the model actually made. With the local model server stopped, I repeat the request and check that there’s no yaw output. I restart the server for the handoff. For an optional physical survey I use the verified head calibration and local hardware and arm options. The adapter checks offsets and travel before opening the HAT. The default model run is live inference with simulated head motion.
>
> The pipes, `poll` and loopback HTTP are technologies you’ll also see on Linux. The QNX build puts them alongside the QNX I²C path on one board. Keeping model inference outside the bounded worker lets each piece operate on its own timing and makes it possible to demonstrate the worker without loading a model.

## 10. Hand a mission from PiCar to PiDog over ROS 2

**On screen**

Start with three terminals on PiDog for the simulated car, the dog and `ros2 topic echo`. Show `ros2 interface show`, `MissionStatus.msg` and the Fast DDS profile. Then cut to the paired model session logs from the two-board run. Record the slow-worker peer-loss exercise with both terminals visible and a timing overlay starting at the last accepted heartbeat. [Lesson 10](../../qnx-pidog-port/docs/codelab-missions.md#10-hand-a-mission-from-picar-to-pidog-over-ros-2) · [Status message](../../qnx-pidog-port/lab/missions/ros2/qnx_robot_mission/msg/MissionStatus.msg) · [Mission peer](../../qnx-pidog-port/lab/missions/ros2/qnx_robot_mission/src/mission_peer.cpp)

**Say**

> PiDog’s job starts only when PiCar reaches stand-off. I’ll test the message flow in two shells on one PiDog first. The car role has a simulated worker and the dog’s head adapter uses an in-memory HAT. I build the pinned ROS 2 package on the target, source the ROS and local workspace setups in each shell, then use the common ROS domain and the Fast DDS UDPv4 profile. A third shell shows me the actual status message while both roles run.
>
> There are four fields in the message, the mission ID, the sequence, the robot role and the state. Calibration, servo values and executable paths stay with the board that owns the local worker. Here is the sequence in the logs. PiCar sees `peer ready`, completes its simulated worker and publishes `local stand-off`. PiDog receives `peer stand-off`, starts work, prints the three yaw values and publishes `local surveyed`. PiCar sees `peer surveyed`. The return message confirms that completion went across the same interface. I can point to the mission ID and sequence in `ros2 topic echo` without guessing from which terminal printed first.
>
> For the second take, I move the car role to the PiCar board and run one local model server on each target. Both shells use the agreed middleware and domain. Each knows the other board’s address through `ROS_STATIC_PEERS`. If discovery fails I verify the chosen network interface and both boards’ connectivity. In this two-board take I’ll look for `APPROACH_AND_LOOK` and stand-off on PiCar, then `LOOK`, three poses and `local surveyed` on PiDog. The bench commands use live inference with simulated motion, including PiCar’s generated marker frame. I’ll label that while the robot footage and logs appear.
>
> Let me zoom in on `receive`. It validates the sender role, mission ID, increasing sequence and the state before it renews the peer lease. The node publishes each 200 milliseconds. Reliable delivery allows retry, last-one history retains the newest status, and volatile durability makes a late joiner wait for a future publication. The 400-millisecond DDS deadline is the expected update interval. Lifespan limits old samples in the middleware. The independent 800-millisecond lease is measured by each app using its local steady clock and drives its worker cancellation. I can change the wall clocks without changing which elapsed-time clock is used for this check.
>
> For the final exercise, I start a deliberately slow local worker using a fresh mission ID. After PiDog prints `local working`, I stop the simulated car. I want you to see `peer lease expired or peer is holding` followed by `local hold`. The node spawns its worker in its own process group. The cancellation path signals that group and waits for it, with escalation if needed. The lease duration gives me the application’s freshness limit. The actual time to print `hold` also depends on timer cadence, scheduling and cleanup. I’ll measure from the last accepted status. With different mission IDs, the dog should stay ready. I’ll then use a fresh matching ID to show recovery.
>
> We used two kinds of communication throughout the course. Between the boards, ROS 2 and the Fast DDS wire protocol give us discovery and typed progress reports. Within the dog, GPIO and camera use QNX messages and pulses. QNX POSIX Publish Subscribe is another option for sharing local state. The same ROS concepts apply on Linux, while our drivers, scheduler and operating-system interfaces underneath are specific to this QNX target. I can now trace a touch, a gait and a mission handoff at the boundaries where I can actually observe them.

[ROS 2 deadline and lifespan design](https://design.ros2.org/articles/qos_deadline_liveliness_lifespan.html)
