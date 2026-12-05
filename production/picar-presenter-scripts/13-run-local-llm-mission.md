# 13. Give the PiCar a local LLM mission

> **Learning outcomes**
>
> - Give PiCar a plain-language task through a language model running on the Pi.
> - Use repeatable examples to show how the car checks visibility and distance before allowing motion.

[All PiCar presenter scripts](../picar-presenter-script.md)

**On screen**

Draw `frame → C++ detector → Python intent selection → C++ bounded approach → stand-off → pan`. Show the published model file and the lesson’s pinned package commands, the two SSH sessions, `perception.cpp` and `agent_mission.py`. Label marker fixture, hidden marker, no-echo replay and optional physical run in the edits. [Lesson 13](../../docs/codelab.md#13-give-the-picar-a-local-llm-mission) · [Detector](../../native/perception.cpp) · [Mission adapter](../../lab/agent_mission.py)

**Say**

> For the next demo I’m going to give the car an instruction in words. A large language model, or LLM, is software trained to work with language. Here I give it a limited job. Read the instruction and choose one of three actions we’ve already written. The controller we tested in the previous lesson still checks how and when the car can move.
>
> I install the QNX builds of `llama.cpp` and `llama-server` for this Pi with `apk`, the package installer. The downloaded Qwen model comes in a file that holds what the model learned during training, along with instructions the software uses to load it. That file format is called GGUF. The server runs the model on the Pi’s processor. The codelab sets `LD_LIBRARY_PATH` so QNX can find the extra libraries the server needs.
>
> The server listens on `127.0.0.1:8081`. `127.0.0.1` is the loopback address, meaning this machine talking to itself. `8081` is the port, the number that selects which program receives the request. We use the same protocol a browser uses to talk to a web service, called HTTP, to send the instruction. Running the model to get an answer is called inference. I can open the terminal over SSH while the model request and reply stay on the Pi.
>
> Start with a test image of a blue marker. The C++ detector counts pixels that are blue enough. Where those pixels appear tells us whether the marker is left, right or near the middle of the picture. The Python program tells the model whether it found the marker and passes along my instruction. The rule for the answer’s format, called a grammar, limits the output to one digit. Each digit selects one of the actions I wrote ahead of time. The car can stay put, look around, or approach and then look around. When there’s no marker, the program takes away the approach choice.
>
> Watch what happens after the answer. If the car is supposed to approach, it checks a fresh image and asks the native controller to drive for up to three quarters of a second. The code can repeat that up to four times. The same QNX timer and distance checks we used earlier still apply. Stand-off means coming to a stop with space between the car and the target. Our code lets the camera look around only after the distance check reports that stop. If the marker disappears, the echo is missing or the run uses up its time, it holds.
>
> I’ll show the marker and missing-marker tests before trying the full run. I can also supply a fixed decision and test the missing-echo stop without running the model. Then, if I’m doing the hardware take, I close the browser capture and check that both the camera and the sonar can see the same target. I’ll show the model’s choice, the stop in the terminal and the actual camera movement. The Python and server parts could work the same way on Linux. The camera, timer and hardware calls inside the controller are the pieces we built for QNX.

[QNX llama.cpp package and CPU guide](https://qnx.github.io/codelabs/running-llama-cpp-qnx/index.html)
