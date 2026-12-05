# 14. Coordinate PiCar and PiDog over ROS 2

> **Learning outcomes**
>
> - Trace a shared mission over the network from PiCar’s arrival to PiDog’s acknowledgment.
> - Stop one participant during the exercise and verify how the other responds.

[All PiCar presenter scripts](../picar-presenter-script.md)

**On screen**

Show a two-robot state diagram and the two terminals with the same mission ID. Highlight `MissionStatus.msg`, the Fast DDS UDPv4 profile, and `receive` and `tick` in `mission_peer.cpp`. Record separate takes for the default workers, the two-board model-backed run and peer loss. Label the default model-backed logs **Live inference, simulated motion**. [Lesson 14](../../docs/codelab.md#14-coordinate-picar-and-pidog-over-ros-2) · [Status message](../../ros2/qnx_robot_mission/msg/MissionStatus.msg) · [State machine](../../ros2/qnx_robot_mission/src/mission_peer.cpp)

**Say**

> Now PiCar and PiDog need to tell each other what they’re doing. Robot Operating System 2, or ROS 2, is a set of tools that lets robot programs exchange messages. It runs on top of QNX or Linux. Jazzy is the version we’re using. Each robot writes to a named stream of messages, called a topic. The other robot subscribes to that topic to hear when something changes.
>
> Look at one message. It carries a mission name, a sequence number that goes up with each update, which robot sent it and what state that robot is in. PiCar can say it has reached stand-off. PiDog can say it has finished its survey. Each robot still decides and runs its own motions. The two programs only pass the agreed status fields between them.
>
> There’s software underneath ROS 2 that finds the other robot’s program and delivers the messages. That job uses the Data Distribution Service standard, or DDS. We use an implementation called Fast DDS. `ROS_DOMAIN_ID` puts the two programs in the same group so they can find each other. `RMW_IMPLEMENTATION` picks which message-delivery layer ROS 2 will use. We send individual packets using the User Datagram Protocol, or UDP, over Internet Protocol version 4. The settings file calls that `UDPv4`. The Fast DDS build on this QNX image reported it couldn’t use its shared-memory route, which would let programs on the same board exchange data in memory. Sending packets works across both boards.
>
> Now trace the packet to the other Pi. QNX uses its `io-sock` network service to send and receive network traffic. A typical Linux board handles this in the kernel. Both can send the same Fast DDS messages over UDP. If the robots can’t find each other, `ROS_STATIC_PEERS` can give each one the other’s address to try. I also check which network connection QNX will use with `route -n get`.
>
> Here’s the exchange in the terminals. PiDog says ready. PiCar starts its local job and reports stand-off when it succeeds. PiDog notices that change and starts its own job. It reports surveyed when it finishes. `peer surveyed` on PiCar tells me the return message arrived. I’ll use `ros2 topic echo` to print what each program sent. In the first take we simulate the jobs. In the second, both QNX boards run their own models and still simulate the motion.
>
> The sender posts an update every 200 milliseconds. The delivery rules are called Quality of Service, or QoS. Here reliable delivery lets the system retry, it keeps the newest status and it expects updates within 400 milliseconds. A reader that joins late waits for a fresh update. Separately, the car uses its own clock to check how long it’s been since a valid message arrived. After 800 milliseconds without one, it treats the peer as gone. That waiting period is called a lease. The application’s lease is what makes the car stop the local job when the other robot goes quiet.
>
> To show that, I’ll stop PiDog while PiCar is still working in a simulation. The code starts the local job with `posix_spawnp` and puts it in its own process group. A process group lets the car send a stop signal to the job and other processes in the same group. `waitpid` checks whether the job has exited. The code first asks it to shut down with `SIGTERM`, then uses `SIGKILL` if it hasn’t exited in time. Those are standard process controls shared by QNX and Linux. Watch the car’s terminal for `local working`, the peer-loss warning and `local hold`.
>
> Back at the diagram, I can now point to three different things being sent. The two robots send progress messages over the network. The car and its driver exchange requests and replies on one board. A timer or a camera can send a pulse just to say it’s time to do something. Each message answers a different question about what the car should do next.

[QNX ROS 2 Jazzy port](https://github.com/qnx-ports/build-files/blob/main/ports/ros2/ros2-jazzy/README.md) · [Fast DDS transport profile](https://fast-dds.docs.eprosima.com/en/v2.14.8/fastdds/dds_layer/core/policy/eprosimaExtensions.html) · [QNX io-sock networking architecture](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.io_sock/topic/overview.html) · [QNX posix_spawn and process groups](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/p/posix_spawn.html)
