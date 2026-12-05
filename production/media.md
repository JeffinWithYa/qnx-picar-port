# Media to capture

Use the [PiCar and PiDog codelab shot list](codelab-shot-list.md) for the current C++ codelabs. The table below accompanies the earlier PiCar video rundown.

Save files under `production/media/`. Names match the chapter numbers in
`rundown.md`. A still is a photo or a screenshot. A clip is the robot
or the screen, with no music bed, so it can be cut under your voice.

## Stills

| File | What to frame |
| --- | --- |
| `01-imager.png` | Imager on the custom QNX image and the SD card, before you click write |
| `01-boot-files.png` | `wpa_supplicant.conf` and `network` on the FAT boot partition |
| `01-welcome.jpg` | QNX welcome screen with the address visible |
| `03-hat-silkscreen.jpg` | HAT revision text, V4 or V5, in focus |
| `05-grayscale.jpg` | The three reflectance sensors and the tape you will use |
| `06-ultrasonic.jpg` | Trigger and echo transducers, with a flat target in front |
| `07-linkages.jpg` | Steering linkage and the camera pan/tilt brackets, free to move |
| `08-wheels-up.jpg` | Rear wheels clear of the table |
| `11-module.jpg` | Camera module and its cable seating |
| `12-course.jpg` | Overhead of the tape line, start mark, and obstacle |

## Screen captures

| File | Source |
| --- | --- |
| `02-hello.txt` | `.\picar.ps1 hello` |
| `03-doctor.txt` | `.\picar.ps1 doctor` |
| `04-math.png` | The 3200-count voltage arithmetic next to the live voltage |
| `05-sensors.txt` | One bright reading, one dark-line reading, one in-air reading |
| `07-pwm.txt` | `pwm-preview`, including `22 01 33` |
| `09-follow-sim.txt` | Simulated follow-line output |
| `10-tone.txt` | WAV parameters from `.\picar.ps1 tone` |
| `11-frame.ppm` | `frame.ppm` copied back with `scp picar-qnx:picar-lab/picar-qnx/frame.ppm production/media/11-frame.ppm` |
| `11-stream.png` | Browser at `http://127.0.0.1:8080/` |

## Robot clips

| File | Action, and the command already in the rundown |
| --- | --- |
| `07-steering.mp4` | Wheel turns to center and holds |
| `07-pan.mp4` | Camera pans to 15 degrees and returns |
| `07-tilt.mp4` | Camera tilts to −10 degrees and returns |
| `08-wheels.mp4` | Lifted rear wheels pulse, then stop |
| `12-centered.mp4` | Line follow from the center mark |
| `12-shifted.mp4` | Same command after the car is set to the right of the line |
| `12-obstacle.mp4` | Obstacle inside 25 cm, wheels do not start |

Keep each clip under 20 seconds. Film the whole car plus the surface,
not only a servo horn. For chapter 12, mark the start position with tape
so the three takes are obviously different.
