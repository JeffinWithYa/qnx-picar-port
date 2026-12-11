# Run spoken PiCar missions with an optional PiDog station

PiCar takes a spoken task and a camera image. Whisper transcribes the speech. Qwen examines the pixels and chooses functions for the task. The coordinator returns the outcome of each call to Qwen and keeps listening for new missions between runs. [Start the models and try a solo preview in chapter 13](codelab.md#13-give-the-picar-a-local-llm-mission) · [PiCar agent](../lab/vision_agent.py)

### Start the automatic two-camera demo

For the staged reindeer demo, use **Start full demo** in the dashboard. The same panel can replay individual stages and download the recording instructions. [Reindeer demo runbook](../lab/orchard_web/demo-runbook.md)

The laptop shows both live cameras, each robot’s observations, Qwen’s tool calls, and the result of each action. The PiCar command below starts paused. Use **Resume** on its dashboard card to begin the patrol. The standing objectives live in the [agent system prompts](../lab/orchard_patrol.py).

Start the local Qwen vision servers and Whisper as described below. Use the ROS settings under **Connect the station** on both boards. Run the following commands in the deployed PiCar demo package on the corresponding robot. Use one orchard agent per board so one process owns the camera and the motors.

**PiDog** [Board runtime](../lab/orchard_node.py) · [Exhibit inspection](../lab/orchard_station.py)

```sh
python3 -u -m lab.orchard_node pidog --qwen-port 8087 \
  --pidog-root "$HOME/pidog-agent/pidog-qnx" --camera "$HOME/pidog-camera-check/picar-snapshot"
```

For the PiDog-only take, place the wooden deer broadside, straight ahead of the seated PiDog, with a clear, level lane and 10–300 cm between the sonar and the prop. Add `--inspect-once` to the PiDog command above. PiDog inspects once and pauses. With the station already running, use its dashboard card in **Agent** mode, resume if paused, and send **Inspect the wooden deer**. Both routes use the same camera, Qwen tool and walking routine.

For a supervised one-shot take with IMU telemetry only, add `--inspect-once --log-tilt-only`. The station logs sampled pitch and roll, including excursions above the usual 25° stop limit, and continues the planned walk. **Pause** and the touch pads can still stop the walk. The setting expires when that startup inspection ends.

For a take triggered by PiCar, start PiDog with `--inspect-on-handoff-once --log-tilt-only`. Start PiCar with `--start-paused --first-leg-seconds 1`. Once PiDog is on station, resume PiCar. When forward clearance permits, PiCar drives a one-second opening leg, then checks its camera for the prop. A confirmed sighting triggers a ROS call to PiDog. If the opening view is inconclusive, PiCar continues its usual sweep and patrol. PiDog approaches and howls on the first accepted handoff, then pauses.

For a continuously varying route, use the PiCar command below on open, level floor. Resume PiCar in the dashboard. Its onboard Qwen chooses left, right, and straight headings while the native controller keeps both wheels driving forward. PiCar also looks for the deer and can send one confirmed sighting to PiDog. If restarting PiCar after PiDog already completed the same take, add `--continue-after-handoff`. Omit that flag for a fresh two-robot take.

In this mode, a forward sonar reading of 20 cm or less or a missing echo parks the wheels. PiCar checks the sonar while stationary and resumes after consecutive valid readings of at least 25 cm. If any floor sensor reaches its calibrated cliff cutoff, PiCar immediately brakes and keeps sampling every 100 ms. Three consecutive clear readings let it resume. A low reading after a full second of braking ends the drive and reports all three floor readings and cutoffs. **Pause**, a control deadline, or a lost controller heartbeat also ends the drive. The separate `--circle-patrol` mode follows a fixed right-hand lap with a 35 cm obstacle stop and a 50 cm restart threshold.

**PiCar** [Board runtime](../lab/orchard_node.py) · [Patrol loop](../lab/orchard_patrol.py)

```sh
python3 -u -m lab.orchard_node picar --qwen-port 8088 --hat v4 \
  --config "$HOME/orchard-stage/vision-floor.conf" --controller "$HOME/picar-qnx/picar-native" \
  --camera "$HOME/picar-qnx/picar-snapshot" --start-paused --trajectory-patrol
```

**Laptop** From the repository root, start the dashboard and open the printed loopback address. It uses the workstation’s SSH login for each board. Both camera streams and command channels use these connections. [Dashboard server](../lab/orchard_dashboard.py)

```sh
python -m lab.orchard_dashboard --picar qnxuser@192.168.2.35 --pidog qnxuser@192.168.2.40
```

Use **Record command** on the intended robot’s card, speak, then choose **Finish and send**. The browser sends the recording through PiCar’s local Whisper service and delivers the transcript to the selected agent. Try “Describe what you see,” “What is your status?” or “Pause.” To start another patrol after a stop, tell PiCar “Resume patrol.” **Pause both robots** sends a stop request to both boards. Each checks it before issuing another motion. **Read observations aloud** uses the laptop browser’s speech voice.

Choose **Manual** on either card to take control of that robot. Pan or tilt in 15° steps, or choose **Sweep horizontal** for a smooth pass from right to left and **Sweep vertical** for a pass from bottom to top. Each sweep holds its final angle and keeps the other axis steady. **Center camera** returns both pan and tilt to the calibrated forward view. Both cameras keep streaming.

**Forward**, **Turn left** and **Turn right** move PiDog one gait or drive PiCar for up to 1.4 seconds. PiDog can also **Howl** or perform two **Push-ups**. PiCar requests 85% motor duty for manual driving and 100% for its **High-speed donut**. The board’s speed setting scales these requests, and the inside wheel runs slower during a turn. The activity feed shows the applied duty for each wheel and the reason PiCar stopped. Manual driving checks the floor sensors and forward sonar throughout the maneuver.

One donut runs for up to **8 seconds**, based on a two-second quarter turn at the board’s 50% speed setting. The angle depends on speed and floor grip. To calibrate a full circle on a different surface, set `--donut-seconds` when starting the PiCar node. It accepts durations from 1 to 12 seconds. For a timed run that finishes without a sensor stop, multiply the current duration by 360 divided by the observed turn in degrees.

**Pause** interrupts the selected robot. In Manual mode, **Resume** enables the buttons again. Switching modes preserves a pause. Returning an unpaused PiCar to **Agent** enables its automatic patrol. To restart a board console in a parked state, add `--start-paused` to its launch command. Deploy the updated orchard runtime on both boards and select the matching rebuilt `picar-native` with PiCar’s `--controller` option.

The checkpoint patrol, selected by omitting the continuous patrol flags, drives for up to four seconds per leg. On open floor a left or right command steers through a moving arc, then straightens the wheels. With 35–45 cm ahead, the car can pivot toward the chosen side for up to two seconds. Once two consecutive sonar readings reach 50 cm, it rolls straight into the opening for the rest of the leg. If the pivot finds no opening, it parks. The controller samples sonar and the floor sensors every 100 ms and stops at 35 cm, a missing echo, or a cliff. **Pause** also interrupts an active leg. [Exploration controller](../native/control.cpp) · [QNX motor loop](../native/lab.cpp)

Between legs, PiCar photographs the floor to its left, ahead and right. Qwen can choose a passage, stay parked, or request a closer look at a possible wooden deer. PiCar must confirm the sighting before calling the station. PiDog's feed shows its own camera detection, starting sonar range, requested travel and walking result. The PiCar feed reports forward motor time and the sonar reading at each end of the leg.

For a recording, start with both camera feeds visible. **Qwen** entries are generated descriptions and can contain recognition errors. **Tool call** shows the function the agent selected. **Result** shows what the controller or station returned, including a decision to stay parked. Each camera keeps streaming while Qwen works on a snapshot.

### Connect the station

On each QNX board, open a terminal with ROS 2 Jazzy installed. Set the same domain number on both boards. Replace `OTHER_BOARD_IP` with the address of the opposite board, and point the profile at the copy in your deployment. [Wi-Fi transport profile](../ros2/fastdds-qnx.xml) · [ROS 2 setup and discovery in chapter 14](codelab.md#14-coordinate-picar-and-pidog-over-ros-2)

```sh
. /opt/ros/jazzy/setup.sh
export ROS_DOMAIN_ID=28 ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET
export RMW_IMPLEMENTATION=rmw_fastrtps_cpp ROS_STATIC_PEERS=OTHER_BOARD_IP
export FASTRTPS_DEFAULT_PROFILES_FILE="$HOME/picar-qnx/ros2/fastdds-qnx.xml"
cd ~/picar-qnx
```

On PiDog run the preview station. On PiCar run the preview agent in the other configured terminal. Both robots stay parked. [Station implementation](../lab/stage_peer.py) · [PiCar entry point](../lab/vision_agent.py)

```sh
# PiDog
python3 -u -m lab.stage_peer
```

```sh
# PiCar
python3 -u -m lab.vision_agent --pidog
```

For a physical run, start the dog station with `--hardware --pidog-root "$HOME/pidog-qnx"` and supply `--config PATH` if you use a saved head trim. The survey turns the head at the station and returns an acknowledgment. A timed-out request ends the task. The service has separate names for live and preview requests. [PiDog station service](../lab/stage_peer.py)

On PiCar, start the hardware agent with your calibrated floor configuration. Leave both model servers, the agent and the station running between tasks. This example uses a cue file so a presenter can open the microphone from a second terminal. [Voice cue and tool dispatcher](../lab/vision_agent.py)

```sh
cd ~/picar-qnx
python3 -u -m lab.vision_agent --pidog --hardware --hat v4 --config "$HOME/floor.conf" \
  --cue "$HOME/vision.listen"
```

### Run the two acts

Say the task in your own words. The implementation gives Qwen examples of the plan format and passes it the full transcript on every run. Read **Qwen interpreted** to see which actions run immediately and which share the camera condition. In preview, change who should be notified or ask for a report when the subject is absent. Compare the plans before cueing a physical run. Each mission supports one visual subject and one shared condition. [Interpreter and condition checks](../lab/vision_agent.py)

1. Place PiCar on the marked path with its middle sensor over the tape. Use curves that the car can physically steer through. In a second PiCar terminal run `touch "$HOME/vision.listen"`. At **Speak now**, say **“Patrol the forest. If you see a deer, report it and call PiDog.”** Watch the actual camera label, tool names, steering ticks and station acknowledgment.
2. After the agent prints **Standby**, move the deer aside and present the dragon figure. Cue the same microphone again and say **“Watch for a dragon. If you see one, alert me and call PiDog.”** The car can stay parked for this task. When a camera check is inconclusive, a later observation can give the model another view.
3. For a negative control, remove the figure and repeat the watching task. Compare the observation and the tools that become available. The coordinator returns to standby as soon as the requested actions complete. Qwen can also finish early, and the time and call budgets bound each run. A new spoken mission starts with fresh alert and station-call state.

On the rehearsal board the installed cue is `~/orchard-stage/vision.listen` and the calibrated configuration is `~/orchard-stage/vision-floor.conf`. The two board-specific paths above are examples for other installations. [On-board measurements and known recognition misses](compatibility.md)

### Patrol open floor and call PiDog

Place the wooden deer broadside on a level floor where both robots can see it during a sweep. Leave room between the robots and the exhibit. This version uses each robot’s own camera. A sighting on PiCar triggers a ROS service call. PiDog must independently recognize the exhibit before taking a step.

Use the same ROS domain on both boards and the peer settings above. Start Qwen with the Q4_K_M model and its matching F16 vision projector on both robots. The rehearsal uses PiCar port 8088 and PiDog port 8087, three CPU threads, reasoning off, and `--image-min-tokens 80 --image-max-tokens 128`. Keep Whisper running on PiCar port 8084.

In the PiDog terminal, start the inspection station from the directory containing the PiCar demo's `lab` and `qnx_picar` Python packages. Supply the installed PiDog package and its camera capture executable. [PiDog inspection service](../lab/orchard_station.py)

```sh
python3 -u -m lab.orchard_station --hardware --qwen-port 8087 \
  --pidog-root "$HOME/pidog-agent/pidog-qnx" --camera "$HOME/pidog-camera-check/picar-snapshot"
```

On PiCar, start the listener. The microphone executable must support streaming WAV audio to standard output when given `-` as its output path. The streaming helper on the rehearsal board is named `picar-stage-mic`. [Voice listener](../lab/vision_agent.py) · [Patrol tool calls](../lab/orchard_patrol.py)

```sh
python3 -u -m lab.vision_agent --hardware --roam --pidog --hat v4 --qwen-port 8088 \
  --config "$HOME/orchard-stage/vision-floor.conf" --controller "$HOME/picar-qnx/picar-native" \
  --camera "$HOME/picar-qnx/picar-snapshot" --mic "$HOME/picar-qnx/picar-stage-mic" \
  --max-segments 4 --budget 300 --cue "$HOME/orchard-stage/camera-patrol-r1/patrol.listen"
```

Open the microphone from a second PiCar terminal with `touch ~/orchard-stage/camera-patrol-r1/patrol.listen`. At **Speak now**, say **“Patrol the orchard. If you see a deer, call PiDog.”** PiCar drives one guarded segment, parks for a camera sweep, then asks Qwen to choose its next direction. A confirmed sighting enables `call_pidog()`. Read the station’s reply for the outcome.

PiDog sits facing the deer, centers its head, and captures a fresh image and one ultrasonic reading. Qwen identifies the ornament in the center of that image. If it identifies the reindeer and the seated range is 10–300 cm, it can call the travel tool. A flat backing directly behind the deer can help the prop return an echo.

With a seated echo of 135 cm, Qwen calls `travel_forward(distance_cm=125)` once. The tool stands PiDog up, runs the planned forward gait, seats PiDog, and performs the howl gesture once. The gait uses speed 97 and the PiDog library's 20 mm foot lift. Rehearsal on this floor gave an estimated 10 cm per full gait cycle. Foot slip and heading drift affect the actual distance. The dashboard reports the requested travel and completion of the gait plan. [Travel tool](../lab/finish_test.py) · [Station process](../lab/orchard_node.py)

Touch and **Pause** interrupt the walk. The standard tilt limit also interrupts it unless the operator has enabled the one-shot IMU telemetry mode described above. For sound from PiDog itself, configure a QNX playback device and install a playable howl file.

To use the original sound on a board without an MP3 decoder, convert the upstream `sounds/howling.mp3` on the laptop and place the result at `sounds/howling.wav` in the installed PiDog package. The port looks for WAV first. Check playback on the board with `mmrplay sounds/howling.wav` before filming. [SunFounder’s original sound](https://github.com/sunfounder/pidog/blob/cee4bff0874641143c1dad101a40ba88897a4c20/sounds/howling.mp3) · [SunFounder’s posture sequence](https://github.com/sunfounder/pidog/blob/cee4bff0874641143c1dad101a40ba88897a4c20/pidog/preset_actions.py)
