# 10. Follow audio through QNX services

> **Learning outcomes**
>
> - Check whether QNX detects the USB microphone and exposes an audio interface.
> - Record and play back a clip to verify you captured recognizable sound.
> - Distinguish submitting a USB request from receiving its samples.

[All PiCar presenter scripts](../picar-presenter-script.md)

**On screen**

Show the microphone first. Then draw a few points on a sound wave and label the recorded numbers as samples before showing the words **PCM endpoint**. Use `usb -avvv` for device detection, `arecord -l` and `aplay -l` for the audio inputs and outputs, and the voice clip for playback. When showing the helper, highlight separately when QNX accepts the request and when the samples arrive. [Lesson 10](../../docs/codelab.md#10-follow-audio-through-qnx-services) · [Native USB mic helper](../../native/usb_mic.c)

**Say**

> I’ll plug the microphone into the Pi using its Universal Serial Bus, or USB, connection. Now I want to know three things. Does QNX see the mic? Has the sound system made it available to a recording program? And can I record my voice and hear it back?
>
> Here’s what I mean by available to a recording program. Digital audio is a stream of numbers. Each number measures the sound wave at one instant. Storing those measurements at regular intervals is called pulse-code modulation, or PCM. A PCM endpoint is the input or output a program can open to read or write those numbers. A microphone can show up in the USB device list while its recording input is still unavailable.
>
> I use `usb -avvv` to see whether the device is present. Then I use `arecord -l` and `aplay -l` to list the devices the sound system offers for recording and playback. In this QNX image, the sound service that provides those inputs and outputs is `io-snd`. When I run `mmrplay`, it asks another service, `mm-renderer`, to play my saved file on the configured output. The V4 board’s built-in speaker uses a connection that carries digital sound between chips. That’s called Inter-IC Sound, or I²S. I check the speaker’s own output separately from the mic.
>
> On this setup the USB listing showed `08bb:2902`, the mic’s manufacturer and product numbers. The normal audio route reported an error moving the data. I’ll show how the helper checks whether that particular mic can still deliver samples through the USB service. `usbd_connect` connects the program to the separate QNX USB process. I pass it the device numbers and functions to call when the device appears or disappears. A function the service calls back later is a callback. Once we find the mic, `usbd_attach` gives us access to it.
>
> The USB endpoint here is the route the microphone uses to send audio packets over the cable. A packet is one chunk of data. We select the microphone’s active streaming mode, then `usbd_open_pipe` gives the program a handle, a reference it can use to send requests to that endpoint. The bus can schedule regular time slots for audio. That kind of transfer is called isochronous. `usbd_setup_isochronous_stream` prepares a USB request block, or URB, with space for 16 packets of up to 100 bytes each. `usbd_io` submits that request with a one-second timeout and a callback for completion.
>
> There are two moments to check. A successful submit says the stack accepted the request. When it finishes, the callback posts to a semaphore, a signal the recording thread can wait for. Then `usbd_urb_status` and the individual packet results tell the program what came back. If the recording thread’s wait expires, the helper aborts the pipe. If it gets valid samples, it saves them in a waveform audio file, or WAV, which also records how to play those samples.
>
> Let’s pause just before the recorder waits. What if the callback already finished? `sem_post` left a count of one. The recording thread takes that count and continues immediately. If the count is zero, `sem_clockwait` puts the thread to sleep. I give it a deadline two seconds from now on the monotonic clock, which keeps measuring elapsed time if the Pi corrects its date. If a signal interrupts the wait halfway through, I use the original deadline again. Giving it another two seconds on every retry would extend the recording’s wait. [Microphone helper](../../native/usb_mic.c) · [QNX semaphore wait](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/s/sem_clockwait.html)
>
> For one second of audio, 48 kilohertz means 48,000 samples. This mic gives us one channel, and each sample takes two bytes, so the file should have 96,000 bytes of audio plus its header. If the output is working, I’ll play the recording and name the speaker we’re listening to. On Linux, the Advanced Linux Sound Architecture, or ALSA, commonly provides the PCM interface for USB microphones. A Linux kernel USB driver can also submit URBs with `usb_submit_urb`. In our helper, the request goes from a QNX program to the separate USB service through its `libusbdi` library.

[PCM audio interface](https://www.alsa-project.org/alsa-doc/alsa-lib/pcm.html) · [QNX Quick Start audio routes](https://www.qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.target_images/topic/qsti/next-steps.html#audio) · [QNX USB stack architecture](https://www.qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.qpg/topic/driver_USB_background.html) · [QNX usbd_connect and callbacks](https://www.qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.qpg/topic/driver_USB_stack.html) · [QNX USB endpoint I/O](https://www.qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.qpg/topic/driver_USB_IO_endpoints.html) · [Linux kernel USB Request Blocks](https://docs.kernel.org/driver-api/usb/URB.html)
