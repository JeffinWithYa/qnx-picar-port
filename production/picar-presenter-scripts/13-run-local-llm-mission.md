# 13. Give the PiCar a local voice-to-vision mission

> ### Learning outcomes
>
> - Trace one spoken task through the microphone, the camera and Qwen.
> - Explain how one task can trigger several functions in sequence.
> - Show which decisions the QNX controller makes while the car is moving.

[All PiCar presenter scripts](../picar-presenter-script.md) · [Chapter 13 commands](../../docs/codelab.md#13-give-the-picar-a-local-llm-mission)

### Open with the actual spoken task

**Show** the car at the start of the tape. Put a deer figurine where the camera can see its whole outline. Frame the terminal beside the course. For a first take, use preview mode.

**Say** “I’m going to give PiCar a task with a condition. Patrol the forest. If you see a deer, report it and call PiDog. I’ll leave the processes running and change the task with my voice on the second take.”

**Show** the microphone cue and the actual transcript. “This microphone measures sound. Whisper Tiny turns the audio samples into words on the Raspberry Pi. You can read exactly what the car heard. Qwen is a separate model on the same board. It can read the task and look at the camera image.” [Microphone helper](../../native/usb_mic.c) · [Speech client](../../lab/stage_voice.py)

### Show what the car saw

**Show** the diagram, then the view from camera unit 4. “When a camera frame is ready, the QNX camera service notifies our helper with a pulse. A pulse is a small kernel notification. The helper borrows the frame, copies the pixels and returns the buffer. Python shrinks the image and encodes it as a JPEG. The vision projector turns features from that picture into input Qwen understands. Watch for the actual camera label.” [Camera helper](../../native/snapshot.c) · [Snapshot and observation](../../lab/vision_agent.py)

**Say** “On our Pi 5, the model took about 8.6 seconds to answer a short question about a saved photo. One wooden deer was recognized. One close-up of Charizard was missed. That timing covers the image question. The next line on screen measures the separate tool decision. If the image is unclear I can change the viewing angle and test it again.” [Benchmark conditions](../../docs/compatibility.md)

### Follow the calls and their replies

**Show** the Qwen tool line and its result together. “A tool is an ordinary function with a name and a specific job. Qwen asks for one of the functions the car currently offers. Python checks the request and runs it. The reply carries the ID of that call. Qwen reads the reply and chooses what to do next.”

**Show** the transcript alongside **Qwen interpreted**. “I said ‘Let the station know if a deer comes into view.’ Qwen has to work out who should respond and what has to be true first. Here I expect the subject to be deer, the condition to be visible and the action to be a station call. Now I’ll keep the same photo and ask it to tell *me* if the lane is *clear* of deer. Watch which parts of the interpretation change.” Give the actual camera answer. Point to the tool name when it runs, or the unmet condition when the robot stays parked. [Mission interpreter and tool loop](../../lab/vision_agent.py)

**Say** “PiDog’s reply means it completed a head sweep at its station. If I add a distance to the instruction, there’s another piece of evidence to show. The camera identifies what’s straight ahead and the ultrasonic sensor measures how far away the echo is. A photo on its own can’t tell us we crossed 20 centimeters.” [PiDog service and acknowledgment](../../lab/stage_peer.py) · [Range sampling](../../lab/agent_mission.py)

### Explain the turn at floor level

**Show** the three downward-facing sensors and the rear wheels. “Watch what happens when the front sensors lose the tape. One rear wheel turns forward and the other backward, swinging the front sensors across the floor. When an outer sensor sees the stripe, the controller keeps turning until the center sensor sees it. It pauses there and checks again. If the tape is still under the center sensor, it resumes forward travel. If the search runs out of time, the motors stop.” Show `search_ticks`, `reacquired`, and `last_grayscale` alongside the floor footage.

**Say** “The decision to patrol came from Qwen. During travel a QNX timer wakes the control thread every tenth of a second. The thread checks the floor and the forward ultrasonic echo before updating the motors. Each segment ends by commanding zero motor duty. Now we can spend seconds looking at another photo with the car parked.” Point to the controller’s stop reason and the left and right tick counts. [Steering rules](../../native/control.cpp) · [Feedback loop](../../native/lab.cpp)

### Change the mission without restarting

**Show** the return to standby. Move the deer aside and put the dragon in view. Cue the microphone again. **Say to PiCar** “Watch for a dragon. If you see one, alert me and call PiDog.”

**Say to camera** “A watching task takes an image now and can wait until the next 30-second check. The same agent, camera and station serve both tasks. The useful evidence is the chain you just saw: what I said, what the model saw, which functions it requested, and what each function actually returned.” [Continuous two-robot setup](../../docs/stage-demo.md)
