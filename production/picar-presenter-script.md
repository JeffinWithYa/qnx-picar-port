# PiCar-X on QNX presenter scripts

Read the **Say** passages aloud. **On screen** gives you the page, code and demo to prepare. Show the part or the behavior first, then reveal the technical label and highlight the matching line of code. Pause at checkpoints to read the actual output from your take. Allow about an hour for narration, plus demos. Use the documentation links for prep and the codelab for full commands. [PiCar codelab](../docs/codelab.md) · [Shot list](codelab-shot-list.md)

## Modules

- [Overview](picar-presenter-scripts/00-overview.md)
- [1. Flash QNX, preload Wi-Fi and set up SSH](picar-presenter-scripts/01-flash-qnx.md)
- [2. Build and deploy your first C++ executable](picar-presenter-scripts/02-connect-and-deploy-cpp.md)
- [3. Deploy and verify with the simulator](picar-presenter-scripts/03-build-and-deploy-transport.md)
- [4. Read the Robot HAT battery ADC](picar-presenter-scripts/04-read-battery-adc.md)
- [5. Interpret three reflectance channels](picar-presenter-scripts/05-read-reflectance-sensors.md)
- [6. Time an ultrasonic echo with QNX GPIO](picar-presenter-scripts/06-time-ultrasonic-echo.md)
- [7. Trace steering, pan and tilt to servo PWM](picar-presenter-scripts/07-trace-servo-pwm.md)
- [8. Drive the rear motors on the correct HAT](picar-presenter-scripts/08-drive-rear-motors.md)
- [9. Turn sensor samples into a driving decision](picar-presenter-scripts/09-make-driving-decisions.md)
- [10. Follow audio through QNX services](picar-presenter-scripts/10-follow-audio.md)
- [11. Follow camera data through QNX pulses](picar-presenter-scripts/11-capture-camera-frames.md)
- [11.1 Write a QNX camera driver](picar-presenter-scripts/11.1-write-camera-driver.md)
- [12. Trace a complete drive](picar-presenter-scripts/12-trace-complete-drive.md)
- [13. Give the PiCar a local LLM mission](picar-presenter-scripts/13-run-local-llm-mission.md)
- [14. Coordinate PiCar and PiDog over ROS 2](picar-presenter-scripts/14-coordinate-over-ros2.md)
- [15. Update PiCar motor duty over the air with Mender](picar-presenter-scripts/15-mender-ota.md)

## Course references for recording

These references open in the course folder beside the PiCar checkout. Each module also links to the corresponding PiCar implementation and public documentation.

| PiCar module | What to show during the take | Local course material for prep |
| --- | --- | --- |
| 1 · Flash QNX, Wi-Fi and SSH | Sign in as `qnxuser` and test `picar-qnx`. Show the memory range labeled `imagefs`, then browse the files it contains. In the course buildfile, find the startup program, `procnto` and the boot script. That example targets an x86 virtual machine. Use the Pi image for the demonstration. | [Boot sequence slides](../../real-time-programming-for-qnx-os-course-exercises-1767968878%20%281%29/QNX%20Course%20Slides/01%20-%20QNX%20Architecture/09%20-%20Boot%20Sequence) · [Training buildfile](../../real-time-programming-for-qnx-os-course-exercises-1767968878%20%281%29/images/solutions/training_image_sol.build) |
| 2 · Build and deploy C++ | Point at the compiler’s target choice before copying the program. Then show which terminal actually runs it. | [Momentics target views](../../real-time-programming-for-qnx-os-course-exercises-1767968878%20%281%29/QNX%20Course%20Slides/02%20-%20Momentics%20Development%20Basics/02%20-%20Targets) · [Hello build target](../../real-time-programming-for-qnx-os-course-exercises-1767968878%20%281%29/hello/solutions/Makefile) |
| 3–6 · Transport and sensors | Follow one pin read from request to reply. The course client sends text and gets a checksum. PiCar sends a pin number and gets its level. Use the resource-manager example to show where the server installs its handlers. | [Message-passing slides](../../real-time-programming-for-qnx-os-course-exercises-1767968878%20%281%29/QNX%20Course%20Slides/05%20-%20QNX%20Interprocess%20Communication/02%20-%20Message%20Passing) · [Client](../../real-time-programming-for-qnx-os-course-exercises-1767968878%20%281%29/ipc/solutions/client.c) · [Server](../../real-time-programming-for-qnx-os-course-exercises-1767968878%20%281%29/ipc/solutions/server.c) · [Handler initialization](../../real-time-programming-for-qnx-os-course-exercises-1767968878%20%281%29/rm_intro/solutions/example_initialization.c) · [Interrupt wait exercise](../../real-time-programming-for-qnx-os-course-exercises-1767968878%20%281%29/interrupt/solutions/intsimple_kbd_ist.c) |
| 7, 9, 12 · Servo and drive timing | Point to the HAT pin for the electrical pulse, then to the controller thread for the timer notification. In `pidin`, show the timer interval and the thread waiting between ticks. | [Timer slides](../../real-time-programming-for-qnx-os-course-exercises-1767968878%20%281%29/QNX%20Course%20Slides/08%20-%20Timers%2C%20Clocks%2C%20and%20Timeouts/01%20-%20Timers) · [Repeating timer](../../real-time-programming-for-qnx-os-course-exercises-1767968878%20%281%29/time/solutions/reptimer.c) · [Receive timeout example](../../real-time-programming-for-qnx-os-course-exercises-1767968878%20%281%29/time/solutions/nonblockpulserec.c) |
| 10–11 · Audio and camera | For audio, pause at submission and again at completion. For video, follow the notification separately from the image buffer. The course event client sets up its own notification. PiCar uses the Camera API’s subscription and event key. | [Event-delivery slides](../../real-time-programming-for-qnx-os-course-exercises-1767968878%20%281%29/QNX%20Course%20Slides/05%20-%20QNX%20Interprocess%20Communication/12%20-%20Event%20Delivery) · [Event client](../../real-time-programming-for-qnx-os-course-exercises-1767968878%20%281%29/ipc/solutions/event_client.c) · [Pulse receiver](../../real-time-programming-for-qnx-os-course-exercises-1767968878%20%281%29/ipc/solutions/pulse_server.c) |
| 11.1 · Camera driver | In the course queue, the shared condition is “data available.” In the plugin, ask what happens if `requested` becomes false immediately before the worker goes to sleep. | [Condition-variable slides](../../real-time-programming-for-qnx-os-course-exercises-1767968878%20%281%29/QNX%20Course%20Slides/04%20-%20Processes%2C%20Threads%2C%20and%20Synchronization/08%20-%20Synchronization%20-%20Conditional%20Variables) · [Queue and condition-variable exercise](../../real-time-programming-for-qnx-os-course-exercises-1767968878%20%281%29/proc_thread/solutions/condvar_queue_ex.c) |
