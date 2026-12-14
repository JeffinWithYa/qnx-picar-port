# 14. Coordinate PiCar and PiDog over ROS 2

> **Learning outcomes**
>
> - Follow a patrol from PiCar’s request to PiDog’s reply.
> - Calculate how far PiDog should walk using its own sonar reading.
> - Run two C++ nodes over ROS 2 and test what happens when PiDog gets no echo.
> - Use the dashboard to run one supervised patrol on real hardware and verify the handoff.

[All PiCar presenter scripts](../picar-presenter-script.md) · [Lesson 14](../../docs/codelab.md#14-coordinate-picar-and-pidog-over-ros-2)

### [Step 1. Replay the orchard patrol](../../build/codelab/index.html#14-coordinate-picar-and-pidog-over-ros-2-step-1)

**On screen**  Show **Orchard patrol** with **Deer in view** and **Seated echo** at 135 cm. Enable **Howl audio** for this take, click **Play** and let the replay finish. Keep the three readings in frame.

**Say**

> Watch the car as it rounds the orchard. Twenty seconds into the patrol, PiCar asks PiDog to investigate. That’s the same timing we used in the demo. PiCar sends the request even if its own camera hasn’t spotted the wooden reindeer.
>
> Now watch the dog. It checks for the reindeer, measures the distance while seated and works out how far to walk. It sits again, howls once and reports back. Let’s change the range and replay it. Then I’ll choose **No echo**. What does the dog do when it can’t measure the distance?

**On screen**  Show **No echo**, then restore **Deer in view** and 135 cm. Bring up the [C++ simulator](../../ros2/qnx_robot_mission/src/patrol_sim.cpp) beside the replay.

**Say**

> The browser runs this animation locally. Next we’ll run two C++ programs on one QNX board. They’ll exchange real ROS 2 messages while we simulate the cameras, sonar and movement.
>
> PiCar is the client. It calls the service `/qnx_robot_training/sim/inspect_orchard` once. PiDog is the server. The request means “investigate now.” It contains no distance. PiDog takes its own reading and replies with a success flag and a message.

### [Step 2. Build the simulation on QNX](../../build/codelab/index.html#14-coordinate-picar-and-pidog-over-ros-2-step-2)

**On screen**  Open PowerShell or Bash at the root of `qnx-picar-port`. Show the [package build file](../../ros2/qnx_robot_mission/CMakeLists.txt) and the [Fast DDS profile](../../ros2/fastdds-qnx.xml). Label this window **A**.

**Workstation · copy the package to PiCar**

```sh
ssh picar-qnx "mkdir -p orchard-lab"
scp -O -r ros2 picar-qnx:orchard-lab/
ssh picar-qnx
```

**Say**

> The first SSH command makes an `orchard-lab` folder in my home directory on PiCar. The `-p` option lets me reuse that folder. With `scp`, capital O selects the original SCP protocol and `-r` copies the whole `ros2` directory. The final `ssh` opens a shell on the board. That’s where I’ll build the simulator.

**PiCar A · build both roles**

```sh
cd ~/orchard-lab
sudo apk --no-cache add ros2-jazzy=20260128-r1 python3-dev python3-numpy-dev
. /opt/ros/jazzy/setup.sh
colcon build --merge-install --base-paths ros2 --cmake-args -DCMAKE_BUILD_TYPE=Release
```

**Say**

> I enter the lab folder. If the packages are already installed, I skip the `sudo apk` line. Otherwise it installs the version of ROS 2 Jazzy we use here, plus the Python and NumPy development packages. `--no-cache` avoids keeping a local package cache.
>
> The leading dot loads the ROS environment into this shell. `colcon build` looks under `ros2` for packages. `--merge-install` gives them one install directory, and the CMake option selects a Release build. I wait for `1 package finished` and keep terminal A open.

### [Step 3. Start PiDog’s inspection service](../../build/codelab/index.html#14-coordinate-picar-and-pidog-over-ros-2-step-3)

**On screen**  Keep **A** on PiCar. Label it **PiDog server**. Pause after `ros2 interface show` to highlight the empty space above the divider.

**PiCar A · simulated PiDog**

```sh
cd ~/orchard-lab
. /opt/ros/jazzy/setup.sh
. install/setup.sh
export RMW_IMPLEMENTATION=rmw_fastrtps_cpp ROS_DOMAIN_ID=31
export ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET
export FASTRTPS_DEFAULT_PROFILES_FILE="$PWD/ros2/fastdds-qnx.xml"
ros2 interface show std_srvs/srv/Trigger
ros2 run qnx_robot_mission patrol_sim pidog
```

**Say**

> I enter the lab and load Jazzy, then the package we just built. Each terminal needs its own setup. The first export selects Fast DDS and puts both programs in ROS domain 31. If another team is using 31, we’ll pick a different number and use it in both shells.
>
> `SUBNET` lets the nodes discover each other on the local network. The next export uses the current directory, `$PWD`, to point Fast DDS at the UDPv4 settings for QNX.
>
> `ros2 interface show` prints the definition of `Trigger`. Above the three dashes, the request is empty. Below them are `bool success` and `string message`. Those come back to the car. `ros2 run` starts `patrol_sim` from the `qnx_robot_mission` package. The `pidog` argument makes this node the server. I leave it waiting.

### [Step 4. Send one request from PiCar](../../build/codelab/index.html#14-coordinate-picar-and-pidog-over-ros-2-step-4)

**On screen**  Open **B** on the workstation and run `ssh picar-qnx` to sign in to the same board. Put **A · PiDog** and **B · PiCar** side by side. Start recording before the last command.

**PiCar B · simulated PiCar**

```sh
cd ~/orchard-lab
. /opt/ros/jazzy/setup.sh
. install/setup.sh
export RMW_IMPLEMENTATION=rmw_fastrtps_cpp ROS_DOMAIN_ID=31
export ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET
export FASTRTPS_DEFAULT_PROFILES_FILE="$PWD/ros2/fastdds-qnx.xml"
ros2 run qnx_robot_mission patrol_sim picar
```

**Say**

> I enter the same folder and load both setup scripts in B. The exports match A’s middleware, domain, discovery range and UDP profile. This time I give `patrol_sim` the `picar` role. It follows the route at four times normal speed. After about five seconds on screen, look for `t=20s call_pidog()`.
>
> Over in A, `camera=REINDEER` confirms the target. The seated sonar reading is 135 centimeters. How much room should we leave between PiDog and the deer?

**Source · [PiDog’s travel calculation](../../ros2/qnx_robot_mission/src/patrol_sim.cpp)**

```cpp
constexpr int gap_cm = 10;
constexpr int gait_cm = 10;
const int travel_cm = range_cm - gap_cm;
```

**Say**

> We want a ten-centimeter gap. Subtract ten from 135 and we get 125 centimeters of travel. Each full gait cycle covers ten centimeters in this simulation. That gives us twelve full cycles and a final five-centimeter move. The remaining gap is an estimate from those strides. We only took one reading.
>
> Watch for `sit` and `howl=1` in A. The terminal logs the howl. You heard it in the browser replay. Now look for `SUCCESS` in B. That’s how we know PiCar received PiDog’s reply.
>
> In the C++ code, `async_send_request()` sends the signal. On PiDog, `inspect()` handles the request. While that runs, PiCar uses `spin_until_future_complete()` to wait for the result. Our client ends here after one inspection. In the live demo PiCar can keep patrolling.

### [Step 5. Change the range and test a failed inspection](../../build/codelab/index.html#14-coordinate-picar-and-pidog-over-ros-2-step-5)

**On screen**  Leave B open. In A press Ctrl+C to stop the server, then restart with the shorter range. Ask the viewer to predict the distance.

**A · change the seated reading**

```sh
ros2 run qnx_robot_mission patrol_sim pidog --range-cm 85
```

**Say**

> `--range-cm 85` gives the dog an 85-centimeter echo. We still want ten centimeters of clearance, so I expect 75 centimeters of travel.

**B · run the same patrol**

```sh
ros2 run qnx_robot_mission patrol_sim picar
```

**Say**

> The client exits after receiving its reply. I start it again to send one new request. Look for seven full cycles, five more centimeters and one howl. Now I’ll stop the server in A with Ctrl+C and take away the echo.

**A · simulate a missing echo**

```sh
ros2 run qnx_robot_mission patrol_sim pidog --no-echo
```

**On screen**  Repeat the PiCar command in B. Highlight `HOLD: no sonar echo` and the absence of gait and howl events.

**Say**

> With `--no-echo`, the camera still sees the deer. The dog can’t calculate a distance, so it stays seated and skips the howl. PiCar reports the hold and exits with a nonzero status. We can also restart A with `--no-deer` to see the check that happens before ranging.
>
> Try a seated reading of twelve centimeters. That’s within two centimeters of our target gap, so the dog can howl right where it is. The simulator accepts ranges from ten through 300 centimeters.

### [Step 6. Run the same mission across two boards](../../build/codelab/index.html#14-coordinate-picar-and-pidog-over-ros-2-step-6)

**On screen**  Press Ctrl+C in A to end the one-board run. For the optional two-board take, repeat step 2 for PiDog, replacing `picar-qnx` with `pidog-qnx`. Label one SSH session **PiDog** and the other **PiCar**.

**Both boards · run in each SSH session**

```sh
cd ~/orchard-lab
. /opt/ros/jazzy/setup.sh
. install/setup.sh
export RMW_IMPLEMENTATION=rmw_fastrtps_cpp ROS_DOMAIN_ID=31
export ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET
export FASTRTPS_DEFAULT_PROFILES_FILE="$PWD/ros2/fastdds-qnx.xml"
```

**Say**

> Each board now has the same package in its own lab folder. I load Jazzy and that board’s installation in both shells. We keep the same Fast DDS middleware, domain and subnet discovery. Each profile path points to the file on that board. We’re still simulating the sensors and motion.

**On screen**  Replace both example addresses with the other board’s address. Start the dog first.

**PiDog · point to PiCar**

```sh
export ROS_STATIC_PEERS=192.168.2.35
ros2 run qnx_robot_mission patrol_sim pidog
```

**Say**

> On PiDog, `ROS_STATIC_PEERS` tells discovery where to look for PiCar. I launch the dog role with its default 135-centimeter reading and wait for the service to be ready.

**PiCar · point to PiDog**

```sh
export ROS_STATIC_PEERS=192.168.2.40
ros2 run qnx_robot_mission patrol_sim picar
```

**Say**

> On PiCar, I set the peer to PiDog’s address and start the patrol. The request now crosses the network. I expect the same 125-centimeter walk, one howl and a success reply back on the car.
>
> If the service is unavailable, I check the addresses, the domain number and whether the dog’s server is running. If the car sent a request but the reply timed out, the outcome is unknown. PiCar won’t automatically send another request that could repeat the walk. I finish by pressing Ctrl+C on PiDog.

### [Step 7. Connect both robots to the live dashboard](../../build/codelab/index.html#14-coordinate-picar-and-pidog-over-ros-2-step-7)

**On screen**  Stop both simulation roles. In `qnx-picar-port` on the workstation, launch the dashboard once or reuse the open tab. Keep the hardware paused. Record only the setup for this pair of boards.

**Workstation · Windows**

```bat
python -m lab.orchard_dashboard --picar picar-qnx --pidog pidog-qnx --port 8767
```

**Workstation · Linux**

```sh
python3 -m lab.orchard_dashboard --picar picar-qnx --pidog pidog-qnx --port 8767
```

**Say**

> From here on, the dashboard controls two real robots. Python’s `-m` runs the shared dashboard. The two aliases tell SSH where to find each board. I open [port 8767](http://127.0.0.1:8767/) and keep this terminal open for the camera feeds and controls. The robots exchange their own messages over ROS 2.
>
> I pause both robots and check that they’ve stopped. In each SSH session, `pidin ar | grep '[l]ab.orchard_node'` shows me the arguments of a running agent. I only want one per board. I’ll stop any conflicting launch before I continue.

**On screen**  Original demo boards only. In `ssh pidog-qnx`, check `curl -fsS http://127.0.0.1:8087/health`. Skip startup if the server reports ready, and allow time for a loading server. Keep PiDog’s original launcher off.

**Original demo · PiDog vision if stopped**

```sh
cd ~/models/pidog-agent
LD_LIBRARY_PATH=/usr/lib/llama.cpp llama-server -m Qwen3.5-0.8B-Q4_K_M.gguf \
  --mmproj orchard-mmproj-F16.gguf --no-mmproj-offload --device none -ngl 0 \
  -c 2048 -np 1 -t 3 --jinja --reasoning off --image-min-tokens 80 --image-max-tokens 128 \
  --host 127.0.0.1 --port 8087
```

**Say**

> The health request checks the vision server on PiDog. If it’s off, I enter the model folder and point the loader at the QNX llama.cpp libraries. I select Qwen3.5 0.8B and its vision projector. The offload settings keep inference on the CPU. I give it one slot, three threads and a 2,048-token context. The chat template and image limits match the demo. The server listens on PiDog’s own loopback address at port 8087.

**Original demo · PiDog in a second SSH window**

```sh
cd ~/orchard-stage/replay-controls-r1
export COLCON_CURRENT_PREFIX=/opt/ros/jazzy
. /opt/ros/jazzy/setup.sh
export RMW_IMPLEMENTATION=rmw_fastrtps_cpp ROS_DOMAIN_ID=29 ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET
export ROS_STATIC_PEERS=192.168.2.35
export FASTRTPS_DEFAULT_PROFILES_FILE="$HOME/orchard-stage/fastdds-qnx.xml"
python3 -u -m lab.orchard_node pidog --start-paused --inspect-on-handoff-once \
  --qwen-port 8087 --pidog-root "$PWD/pidog-qnx" --camera "$HOME/pidog-camera-check/picar-snapshot" --unit 4
```

**Say**

> The original launcher logs tilt without stopping the walk. I’m leaving that launcher alone and starting PiDog here with the normal tilt checks. I load Jazzy from its install prefix, select Fast DDS on the demo’s domain 29 and set PiCar’s IP as the peer. The XML file selects the UDP transport.
>
> The last command starts the PiDog agent with immediate log output. I give it the model port, the dog’s code folder and the live camera helper. It starts paused and can accept one inspection per arm. On the original PiCar, I check its settings and use **Connect to PiCar** to start missing services. I leave **Connect to PiDog** alone.

**On screen**  Alternative for course installations only. Use the camera bundles and Qwen vision servers on PiDog port 8087 and PiCar port 8085. Open one fresh SSH terminal per robot. Check the actual peer IPs, HAT version, camera units and measured floor settings.

**Course setup · PiDog**

```sh
cd ~/picar-qnx
. /opt/ros/jazzy/setup.sh
export RMW_IMPLEMENTATION=rmw_fastrtps_cpp ROS_DOMAIN_ID=24 ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET
export ROS_STATIC_PEERS=192.168.2.35
export FASTRTPS_DEFAULT_PROFILES_FILE="$PWD/ros2/fastdds-qnx.xml"
python3 -u -m lab.orchard_node pidog --start-paused --inspect-on-handoff-once \
  --qwen-port 8087 --pidog-root "$HOME/pidog-lab/pidog-qnx" --camera "$HOME/pidog-lab/pidog-snapshot" --unit 4
```

**Course setup · PiCar**

```sh
cd ~/picar-qnx
. /opt/ros/jazzy/setup.sh
export RMW_IMPLEMENTATION=rmw_fastrtps_cpp ROS_DOMAIN_ID=24 ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET
export ROS_STATIC_PEERS=192.168.2.40
export FASTRTPS_DEFAULT_PROFILES_FILE="$PWD/ros2/fastdds-qnx.xml"
python3 -u -m lab.orchard_node picar --start-paused --trajectory-patrol \
  --qwen-port 8085 --hat v4 --config "$HOME/floor.conf" --controller ./picar-native --camera ./picar-snapshot --unit 4
```

**Say**

> In this setup both agents run from the PiCar package. I load ROS in each shell, choose domain 24 for this pair and point each board to the other. Both use the UDP profile from the package.
>
> On PiDog, the one-shot option lets the car arm a single inspection. On PiCar, the trajectory option lets the model choose turns during patrol. I point the car at its native controller and measured floor configuration. Unit four is the physical camera on these boards. A test pattern won’t work for this mission.

**On screen**  Show both cards in **Agent** mode, **Paused**, with **Live camera**. Verify that the two pictures are current.

**Say**

> The pictures tell me the dashboard can see both robots. I’ll look for the incoming request on PiDog to verify the ROS connection.

### [Step 8. Run the patrol on real hardware](../../build/codelab/index.html#14-coordinate-picar-and-pidog-over-ros-2-step-8)

**On screen**  Show separate, clear routes on level floor, the stationary reindeer facing the seated camera and the stop control. Assign one person per robot with access to its power switch. Check alignment and the floor settings first.

**Say**

> This take moves the robots. If either strays from its lane, we’ll press **Pause both robots**. If it doesn’t stop, we’ll switch it off. PiCar can keep driving after the dog finishes.

**On screen**  Use **Detect deer** while parked. Wait for the result. Keep this tab unmuted. In **Reindeer demo**, click **Start full demo** once. Capture both activity logs and the physical robots.

**Say**

> First the car asks the dog to accept one inspection. About twenty seconds into its patrol PiCar sends the request even if its camera missed the deer. There’s `call_pidog()`. I’ll check the other card for the received inspection.
>
> PiDog checks its own view and seated range. At 135 centimeters, I’d expect `travel_forward` to request 125. I’ll compare the actual numbers. We have one starting reading, so the final gap is an estimate. Watch the dog sit and perform the howl. The sound comes from this tab. I look for the result on PiCar too.

**On screen**  At completion or a hold, click **Pause both robots** immediately. Verify both cards and both robots before resetting. Leave the stop control visible throughout.

**Say**

> If either robot reports a hold, we’ll read the reason before another attempt. A timeout leaves the outcome unknown. For a separate take, **Send ROS handoff** skips the car’s patrol. It can still make the dog walk and howl, so the same clear lane and stop procedure apply.
>
> Once both are parked, I stop the agents I started in their SSH sessions, then the workstation dashboard. Closing the tab or ending the tunnels doesn’t stop the robots. Services launched by **Connect** keep running.
