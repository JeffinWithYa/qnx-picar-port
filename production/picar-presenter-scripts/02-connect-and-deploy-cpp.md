# 2. Connect and deploy a first C++ executable

> **Learning outcomes**
>
> - Build a C++ program on your workstation for the Raspberry Pi.
> - Copy the program to the Pi, run it, and verify from its output that it ran on QNX.

[All PiCar presenter scripts](../picar-presenter-script.md)

**On screen**

Split the workstation terminal and target terminal. Show the SSH alias with example values. Highlight the target selector in `q++`, then `scp`, `chmod u+x` and the output. Open `lab/hello_qnx.cpp` at `uname(&target)`. [Lesson 2](../../docs/codelab.md#2-connect-and-deploy-a-first-c-executable) · [Hello source](../../lab/hello_qnx.cpp)

**Say**

> Here are two terminals. The workstation on the left builds the program. The PiCar on the right runs it. Secure Shell, or SSH, gives me an encrypted terminal session on the Pi from here. I use `picar-qnx` as a short name that points to the board’s network address. I’ve changed the initial password and set up key access. If you see `MACs` in the SSH settings, that means message authentication codes, the checks SSH uses to detect changes to its messages.
>
> The first program is small on purpose. I ask the build tools to turn my C++ source into instructions for the Pi. Since I’m building on one computer for another, this is called cross-compiling. `q++` is the QNX command that drives the compiler. `-Vgcc_ntoaarch64le` picks the QNX target for the Pi’s 64-bit Arm processor, also called AArch64. Little-endian means the least significant byte of a multi-byte value comes first in memory.
>
> Now look at the language options. `-std=c++17` selects standard C++17. In that strict mode, some QNX and operating system functions are hidden from the source. `-D_QNX_SOURCE` makes those declarations visible. Some of those functions come from the Portable Operating System Interface, or POSIX, a set of common interfaces shared by systems like QNX and Linux.
>
> A Linux build for the same Pi can use the same processor instructions. It still expects Linux’s rules for how a compiled program loads, calls functions and works with libraries. That agreement is the application binary interface, or ABI. Rebuilding the same source with the QNX tools gives the binary the agreement it needs on this target.
>
> `uname(&target)` is a good first POSIX call to show. I hand it a structure, which is a group of named fields, to fill in. On success it returns zero and gives me system information. On failure it returns minus one and sets `errno`, where I can find the error number. I print the operating system name, version and hardware name.
>
> Now I copy the executable over the secure connection with `scp`. I give it permission to run with `chmod u+x` and start it on the Pi. The bench output was `QNX 8.0.0 RaspberryPi5`. If I get an executable-format error, I go back to the target option on the build command. If the program can’t be executed because of its permissions, I check the access bits. Once it prints those three fields, I know my workstation built a program that runs on the robot.

> If you remember the QNX target connection in the development tools, look at what we used here. The compiler ran on the workstation, `scp` copied a file, and SSH started it on the Pi. I can do all three in this terminal. The course’s Momentics debugger uses a target service called `qconn` to inspect a running program. That’s a separate connection we might use later. [QNX target agent](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/q/qconn.html)

[QNX compiler driver and target variants](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/q/qcc.html) · [QNX uname](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/u/uname.html)
