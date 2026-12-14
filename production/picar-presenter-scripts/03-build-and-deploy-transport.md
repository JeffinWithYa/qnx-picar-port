# 3. Deploy and verify with the simulator

> **Learning outcomes**
>
> - Deploy the PiCar QNX port and compare simulated and live sensor readings with the car stationary.
> - Identify the QNX services that connect the program to the Robot HAT and the Pi’s pins.
> - Use the SEND and REPLY thread states to tell which part of a request is still waiting.

[All PiCar presenter scripts](../picar-presenter-script.md)

**On screen**

Show the build and deployment. Run `./picar-native doctor`, then `./picar-native --hardware doctor`. Keep both `transport` lines visible. Show `id`, the device paths and `pidin ar`. In `File`, `QnxIo` and `transport.c`, follow the descriptor from `open()` through `devctl()`. Use separate arrows for the initial pathname lookup, `_IO_CONNECT`, `_IO_DEVCTL` and the reply. Mark `SEND`, `REPLY` and the point where the bus moves. [Lesson 3](../../docs/codelab.md#3-deploy-and-verify-with-the-simulator) · [Simulator](../../native/sim_io.cpp) · [QNX backend](../../native/qnx_io.cpp) · [C transport](../../native/transport.c)

**Say**

> I build the car program and its supporting library on the workstation, then copy the bundle to PiCar. In the SSH session, `tar -xf picar-qnx.tar` extracts the bundle and `cd picar-qnx` takes me into its directory.
>
> I run `./picar-native doctor` first. See `transport=simulated`? The C++ simulator is built into this executable. It supplies fixed inputs for the battery, three downward-facing sensors and sonar. I expect 7.74 volts and 85 centimetres every time.
>
> I run the same command again with `--hardware`. Now the first line says `transport=qnx`. The program reads the actual sensors through QNX while the motors stay idle. I compare the two runs and point out which readings changed.
>
> Before opening the devices, I can see who I’m logged in as with `id`, check the paths and permissions with `ls -l`, and use QNX’s `pidin ar` to see the running programs and how they were launched. Now the code opens `/dev/i2c1` and `/dev/gpio/msg` with `O_RDWR`, meaning it requests read and write access. If `open` succeeds, it hands back a small number called a file descriptor. I keep that number so I can use the open connection again.
>
> Here’s how QNX finds the driver. The resource manager can register a name using `resmgr_attach`. When I call `open`, the C library asks `procnto` which server handles that name. The library then sends the server an open request called `_IO_CONNECT`. If the server accepts, that file descriptor also serves as a connection number for sending messages to the server’s channel. A channel is where a QNX program receives its messages. I use the name to find the server once, then the connection to make requests.
>
> To ask a driver to perform a specific operation, this code calls `devctl`, the device-control function. That’s an example of an application programming interface, or API, a set of calls other code can use. Before we send any data, `DCMD_I2C_SET_BUS_SPEED` asks the manager to set this connection’s bus clock to 100 kilohertz. That’s 100,000 cycles per second on the I²C clock line.
>
> Put a finger on the driver side of the drawing. A resource manager registers functions called handlers. An open request goes to its open handler. After that succeeds, a device-control message goes to its device-control handler. If the path is missing, I check whether the manager started and registered it. If the path opened but the battery read failed, I trace the transfer and its result. A successful open tells me how far the program got. [QNX resource-manager client path](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.resmgr/topic/skeleton_ClientSide.html)
>
> Now point to the five arguments when we send bytes. The file descriptor says which open device connection to use. `DCMD_I2C_SEND` says what the driver should do. Next is the address in memory where I put the request, then its length. The last argument is empty because we aren’t asking for extra status information there. The library sends this as an `_IO_DEVCTL` message. The first part of the data, called the header, describes the transfer. The rest, called the payload, is what the driver sends on the bus. Zero, named `EOK` here, means success. `devctl` gives me the error number directly when the operation fails.
>
> Watch the two kinds of waiting in the diagram. If the driver hasn’t received my message, the caller can be SEND-blocked. Once the driver receives it, the caller is REPLY-blocked until there’s an answer. QNX can also lend the caller’s priority to the serving thread on channels that support it. Think of an urgent car measurement waiting on a driver while less urgent work is running. Lending the priority lets the driver handle that measurement sooner. The name for this is message-driven priority inheritance. This lab uses the priorities it was launched with.
>
> What if the answer takes too long? In `bound_message`, I use QNX’s `TimerTimeout` to set a 20-millisecond time limit for the next call’s send and reply wait. The flags `_NTO_TIMEOUT_SEND` and `_NTO_TIMEOUT_REPLY` say which kinds of waiting to watch. `CLOCK_MONOTONIC` measures time steadily even if someone changes the date and time. With a null event pointer, QNX uses its default unblock action, `SIGEV_UNBLOCK`.
>
> There’s one detail that matters when debugging a slow driver. If the server has already received the request and its channel uses `_NTO_CHF_UNBLOCK`, the timer sends it a pulse asking it to finish the wait. The server still has to reply or return an error. So I can point to when the time limit expired and separately check when the caller actually got back control.
>
> For the same job on Linux I’d open `/dev/i2c-N` and call `ioctl`, Linux’s usual way to ask that driver to do a specific operation. It normally returns minus one on error and uses `errno` for the details. Linux’s `poll` can wait for a file descriptor to become ready, where supported. A later `ioctl` follows that driver’s timing rules. The QNX code here sets a timeout on the send and reply waits for the upcoming call. When `doctor` fails, I check whether it failed to open the device or opened it and then got an input or output error, such as `EIO`.

[QNX resource-manager open path](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.resmgr/topic/skeleton_ClientSide.html) · [QNX pidin](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/p/pidin.html) · [QNX devctl](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/d/devctl.html) · [QNX I²C speed command](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.custom_bsp/topic/i2c/i2c_framework_DCMD_I2C_SET_BUS_SPEED.html) · [QNX MsgSend states](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/msgsend.html) · [QNX message-driven priority inheritance](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.sys_arch/topic/ipc_Priority_inheritance_messages.html) · [QNX TimerTimeout and server unblock behavior](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/t/timertimeout.html) · [Linux I²C userspace interface](https://docs.kernel.org/i2c/dev-interface.html) · [Linux poll](https://man7.org/linux/man-pages/man2/poll.2.html)
