# 11. Follow camera data through QNX pulses

> **Learning outcomes**
>
> - Capture a still image and verify the live camera stream.
> - Trace how a QNX pulse signals that a frame is ready and how the program turns it into an image.

[All PiCar presenter scripts](../picar-presenter-script.md)

**On screen**

Show the camera ribbon and draw two arrows. Label them **Settings** and **Pictures** first, then add **I²C** and **CSI-2** as you name each link. Show the capture code in order. Wait for a picture, borrow its memory and give it back. Then show the saved image and live browser view with the same marker in shot. [Lesson 11](../../docs/codelab.md#11-follow-camera-data-through-qnx-pulses) · [Camera installer](../../scripts/configure_ov5647.py) · [Native snapshot](../../native/snapshot.c) · [Browser stream](../../qnx_picar/stream.py)

**Say**

> Look at the camera ribbon. There are two jobs happening here. We use I²C to read and write settings on the OV5647 camera sensor. Actual pictures go over a faster link called Camera Serial Interface 2, or CSI-2. Two lanes carry the pixels to the receiver in RP1, the Raspberry Pi 5’s input and output chip. A sensor can answer our I²C questions while this separate picture link is configured incorrectly. That’s how we ended up with black frames during bring-up. A frame is one picture from the camera.
>
> The QNX Sensor Framework manages that picture path. I install the development packages, build the camera program and deploy the camera plugin, a library the service loads to work with this sensor. The platform driver handles the receiver. It can move camera data into memory with direct memory access, or DMA, so the main processor doesn’t have to copy each byte itself.
>
> I’ll show the installer’s preview before applying it. A unit is the number QNX gives a camera source. On this image, unit 4 is the camera port marked CAM/DISP1 and uses `/dev/i2c4` for camera settings. The other connector is unit 3 and uses `/dev/i2c6`. I select the one the ribbon is plugged into. The installer backs up the settings, and the Sensor service loads the plugin after reboot. Unit 1 is available separately and generates a pattern, so we can test the capture program with a known image.
>
> Now follow `camera_open`. The program gives it a unit number and gets back a handle to refer to that camera. `CAMERA_MODE_DREAD` lets us read the image data. `CAMERA_MODE_PREAD` and `CAMERA_MODE_PWRITE` let us read and change the settings. Only one open handle per unit can have permission to change settings at a time. That’s why I close the browser capture before opening the same camera for the mission. `camera_get_vf_property` checks the image format, meaning how the pixels are stored. `camera_set_vf_property` selects a format and tells QNX to skip creating a preview window. A successful Camera API call reports `CAMERA_EOK`.
>
> Here’s how we find out a picture is ready. We set up a QNX channel and connection, just as we did with the timer. `camera_enable_viewfinder_event` asks QNX to send a pulse to that channel when a frame is ready. The viewfinder here is the camera’s live preview feed. The call gives us an event key, which we’ll later pass back to the Camera API to identify that request. Then `camera_start_viewfinder` starts the feed and `MsgReceivePulse` waits for the notification. We give each wait up to five seconds.
>
> Once the pulse arrives, `camera_get_viewfinder_buffers` gives me the buffer, the block of memory holding the picture. I’ve requested read-only access, so I can use those bytes and leave them unchanged. This car’s camera gives us 1536-by-864 images. I skip the first twelve while the camera adjusts to the light. For every image I borrow, I call `camera_return_buffer` so the service can use that space again, even when I skip a frame or saving it fails. At the end, `camera_stop_viewfinder` stops the feed, `camera_disable_event` turns off the notification and `camera_close` releases my access to the camera.
>
> Freeze at `save_frame`. Suppose the disk fills up. Follow the very next lines with me. We remember the error, still call `camera_return_buffer`, then leave the capture loop. The event key identifies our subscription across many pictures. The buffer holds one picture that the camera can reuse as soon as we return it. The pulse has already done its job by waking us up. [Snapshot client](../../native/snapshot.c)
>
> The live camera stores a brightness value for every pixel and shares color values across each two-by-two square. That format is called NV12. The code uses the reported row spacing and the starting position of the color data to find the right values. It then calculates red, green and blue for every pixel, often shortened to RGB. The native helper writes those values as a simple image file called a Portable Pixmap, or PPM. For the browser, a library called TurboJPEG turns those frames into smaller, compressed images in the JPEG format. The browser gets those images one after another. I’ll move a marker and briefly cover the lens so you can see that the frames come from this camera.
>
> On Linux, Video4Linux 2, or V4L2, is a common interface to a camera. A client opens `/dev/videoN`, asks the driver for buffers, and waits for the device to say a frame is ready. `VIDIOC_DQBUF` takes a filled buffer out of the queue and `VIDIOC_QBUF` gives it back. On QNX, the pulse tells me the frame is ready and the Camera API lets me borrow and return it. In both cases I have a notification to wait for and a memory buffer to hand back.

[Raspberry Pi RP1](https://www.raspberrypi.com/documentation/computers/io-controllers.html) · [NV12 pixel layout](https://www.kernel.org/doc/html/latest/userspace-api/media/v4l/pixfmt-yuv-planar.html) · [QNX 8 Quick Start camera setup](https://www.qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.target_images/topic/qsti/next-steps.html#camera) · [QNX 7.1 Camera API camera_open](https://qnx.com/developers/docs/7.1/com.qnx.doc.camera/topic/camera_open.html) · [QNX 7.1 Camera API event registration](https://qnx.com/developers/docs/7.1/com.qnx.doc.camera/topic/camera_enable_viewfinder_event.html) · [QNX 7.1 Camera API event mode and buffer return](https://qnx.com/developers/docs/7.1/com.qnx.doc.camera/topic/manual/camera_event_mode.html) · [Linux V4L2 memory-mapped streaming](https://docs.kernel.org/userspace-api/media/v4l/mmap.html)
