# Overview

> **Learning outcomes**
>
> - Deploy a C++ program to PiCar-X.
> - Explain how QNX connects the program to the robot’s sensors and motors.
> - Verify that PiCar and PiDog complete a shared mission.
> - Deliver a motor configuration update to PiCar and verify rollback.

[All PiCar presenter scripts](../picar-presenter-script.md)

**On screen**

Open on the car and point to the Pi, the board attached on top and the sensor at the front. Show the I²C comparison after introducing the two wires and the driver. Switch to the request-and-reply diagram after you describe what a pulse does. [QNX and Linux I²C paths](../diagrams/picar-i2c-qnx-linux.png) · [QNX request and reply vs. a pulse](../diagrams/picar-qnx-ipc-request-pulse.png)

For the steering example, show `set_dir_servo_angle` in SunFounder’s `picarx/picarx.py`, then point to the `Servo` import from `robot_hat` at the top of that file. Switch to the same method in our QNX port, then to `Car::servo` in the C++ controller used in the codelab. [Steering example in C++](../../native/control.cpp)

- [PiCar-X on QNX](https://github.com/JeffinWithYa/qnx-picar-port) **(full codelab source)**
- [QNX Python port](../../qnx_picar/car.py)
- [Original SunFounder PiCar-X library](https://github.com/sunfounder/picar-x)
- [Original SunFounder Robot HAT library](https://github.com/sunfounder/robot-hat)

**Say**

> I’ll start with the car. The Raspberry Pi 5 is the computer, and QNX is the operating system, or OS, running on it. My C++ program decides what the car should do. The board plugged in on top of the Pi is the Robot HAT. HAT stands for Hardware Attached on Top. This board connects the Pi to the motors and the sensors underneath.
>
> We started with SunFounder’s original PiCar-X kit. On Raspberry Pi OS, its Python library lets me ask for ten degrees of steering in one line. Underneath, it calls a second SunFounder library, Robot HAT, to control the servo that turns the front wheels. We ported those driving and sensor controls to QNX. I can still use that same steering call in Python. In this codelab I’ll open our C++ controller so we can follow what happens between asking for ten degrees and seeing the wheels turn.
>
> The Pi and the HAT exchange numbers over two signal wires. One carries data and the other carries a clock so both sides know when to read it. We call that shared connection a bus. This one is called Inter-Integrated Circuit, or I²C. I’ll say “I squared C.” For simpler signals the Pi can read or set a pin at one of two voltage levels, called high and low. Those are general-purpose input and output pins, or GPIO. We’ll use those for the distance sensor at the front.
>
> To explain how the program reaches those wires, start with a driver. A driver is software that knows how to operate a piece of hardware. On our QNX image, the I²C driver runs as a separate program called a resource manager. The car program and the driver each run in their own memory. This part of the system, where programs run outside the core of the operating system, is called user space.
>
> Now point to the middle of the diagram. The core of QNX is called the microkernel. It decides when each thread, a path of work inside a running program, gets time on the processor. It also passes messages between running programs. The car sends a request to the driver and waits for a reply. That exchange is interprocess communication, or IPC. The device path `/dev/i2c1` is the name QNX publishes so the car program can find the driver.
>
> On Linux, a common route is to open `/dev/i2c-N`. Here `N` stands for the bus number. The application asks the Linux kernel to perform a device operation. The kernel’s `i2c-dev` interface forwards that request to an I²C adapter driver, which also runs in the kernel. Both systems can send the same bytes to the Robot HAT. On QNX, the car is waiting for a separate driver process, so we can look at what both threads are doing.
>
> QNX also has a one-way way to wake a waiting thread. It’s called a pulse. Here a timer can send one to tell the car it’s time to check the sensors. The camera can send one to tell the program an image is ready. When I show the next diagram, follow the return arrow for a device request and the single arrow for a pulse.
>
> We’ll start with our wheels off the ground and a few simple measurements. Then we’ll put the car on a line-following course, let a model running on the Pi choose an action and have the two robots exchange progress updates.

[Raspberry Pi HATs and GPIO](https://www.raspberrypi.com/news/introducing-raspberry-pi-hats/) · [QNX System Architecture and IPC](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.sys_arch/topic/ipc.html) · [Linux I²C userspace interface](https://docs.kernel.org/i2c/dev-interface.html)
