# Replay the PiCar and PiDog reindeer demo

Open the [Orchard dashboard](http://127.0.0.1:8765/) on the laptop. **Start full demo** arms PiDog for one new handoff, starts PiCar’s patrol, and starts one 20-second timer. When that timer expires, PiCar summons PiDog even if the deer was not confirmed, and PiDog runs the same approach and howl it uses after a sighting. A sighting does not send the handoff early. The timer does not start again until **Start full demo** is clicked for another take.

## Record a full take

1. Click **Pause both robots** and wait until both cards show **Paused** before repositioning them. Select **Agent** on both cards.
2. Point PiCar toward the broad side of the stationary wooden reindeer, with room on level floor to steer left, right, and straight. Give PiDog a separate straight lane. Center the reindeer in PiDog’s seated camera, 10–300 cm ahead. A flat backing directly behind the prop at sonar height helps it return an echo. Keep feet and equipment out of both routes.
3. Check both camera views. Keep the dashboard open and the laptop tab unmuted. Start your recording, then click **Start full demo** once.
4. Watch PiCar’s **Agent activity** for the steering commands. A deer confirmation may appear in that log. After 20 seconds, PiCar logs `call_pidog()` and the ROS handoff whether or not the deer was confirmed. PiDog should report **REINDEER**, a seated sonar measurement, and one `travel_forward` call. For example, 135 cm gives 125 cm of requested travel. The gait distance is an estimate and the final gap can vary.
5. PiDog sits and performs the howl. The dashboard tab that started the take plays the original howl when PiDog reports the gesture. PiDog then pauses. PiCar can keep patrolling after the handoff. Click **Pause both robots** to end the take, reset the props and robots, and repeat from step 3.

## Rehearse one stage

| Button | What happens |
| --- | --- |
| **Patrol only** | PiCar’s local Qwen chooses left, right, and straight while the car watches for the deer. PiDog stays parked. Click **Pause** on PiCar to end the patrol. |
| **Detect deer** | PiCar stays parked and checks one fresh camera frame. On a positive sighting it checks the same image again for the deer’s position. Use this to check framing before recording. |
| **Send ROS handoff** | PiCar stays parked, arms PiDog, and sends an operator-triggered inspection request over ROS. PiDog checks the prop and seated range, then approaches and howls if both checks pass. |
| **Approach and howl** | PiDog alone runs the same seated inspection, distance calculation, walk, and howl. Reset its starting position before each replay. |
| **Howl only** | PiDog performs the howl gesture in place and the laptop plays the sound at the gesture cue. |

Each stage runs once per click. Use the robot cards for progress and the reason for a hold. A disabled button needs its participating robots connected, parked, and in **Agent** mode. **Pause both robots** also releases a pending handoff before a different rehearsal.

## If a take holds

- **PiCar sees no deer.** The full demo still summons PiDog once after 20 seconds. Use **Detect deer** with the prop larger and closer to the middle of its camera to check framing. After both robots are paused, click **Start full demo** again to arm another timer.
- **PiCar parks at an obstacle.** Its forward sonar stops it at 20 cm. It can resume once the stationary sonar confirms clearance of at least 25 cm.
- **PiCar reports a cliff threshold.** Read `grayscale=[left, center, right]` and `cliff_reference` in its result. These are the downward sensors. The `end_cm` and `min_cm` fields describe forward sonar. Move PiCar to clear, level floor before restarting after a sustained low reading.
- **PiDog holds on range or vision.** Check the seated view and the prop’s sonar backing. Use **Approach and howl** to retry just that stage. The recording setup logs IMU tilt during the approach. Touch and dashboard Pause can interrupt the walk.
- **The gesture is silent.** Check the initiating tab, the laptop output device and volume. If the dashboard reports unavailable audio, restart it with `--howl-file` pointing to the original `howling.mp3`, then use **Howl only** to check playback.

## Start the services after a shutdown

For the staged hackathon boards, start the local Qwen vision servers on PiCar port 8088 and PiDog port 8087. With the models running, use a separate SSH terminal for each board and run the following command **only if its orchard agent is stopped**. Both launchers start parked and restore ROS domain 29 and the other board’s peer address.

```sh
sh "$HOME/orchard-stage/replay-controls-r1/start-paused.sh"
```

On the Windows laptop, run the following from the `qnx-picar-port` checkout if the dashboard is stopped. Leave the terminal open.

```powershell
python -m lab.orchard_dashboard --picar qnxuser@192.168.2.35 --pidog qnxuser@192.168.2.40 --howl-file "..\pi_dog\pidog\sounds\howling.mp3"
```

On another installation, start the PiCar agent with `--trajectory-patrol --start-paused` and the PiDog agent with `--inspect-on-handoff-once --start-paused`. The staged PiDog launcher also selects `--log-tilt-only` for the supervised approach. Both boards need the replay-capable orchard runtime and the same ROS domain. [Model and board setup](https://github.com/JeffinWithYa/qnx-picar-port/blob/main/docs/stage-demo.md)
