/* SPDX-License-Identifier: MIT */
#include <errno.h>
#include <semaphore.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/usbdi.h>
#include <time.h>

enum {
    USB_VENDOR = 0x08bb,
    USB_PRODUCT = 0x2902,
    CONFIGURATION = 1,
    STREAM_INTERFACE = 1,
    STREAM_ALTERNATE = 1,
    STREAM_ENDPOINT = 0x82,
    PACKET_BYTES = 100,
    PACKETS_PER_REQUEST = 16,
    SAMPLE_RATE = 48000,
    SAMPLE_BYTES = 2,
};

static sem_t device_ready;
static atomic_flag device_selected = ATOMIC_FLAG_INIT;
static usbd_device_instance_t microphone;

static void inserted(struct usbd_connection *connection, usbd_device_instance_t *instance)
{
    (void)connection;
    if (instance->config == CONFIGURATION && instance->iface == STREAM_INTERFACE
        && instance->alternate == 0 && !atomic_flag_test_and_set(&device_selected)) {
        microphone = *instance;
        sem_post(&device_ready);
    }
}

static void removed(struct usbd_connection *connection, usbd_device_instance_t *instance)
{
    (void)connection;
    (void)instance;
    /* io-usb reports an aborted transfer to the waiting recording thread. */
}

static int wait_for(sem_t *event, int seconds)
{
    struct timespec deadline;
    if (clock_gettime(CLOCK_MONOTONIC, &deadline) < 0) {
        return errno;
    }
    deadline.tv_sec += seconds;
    while (sem_clockwait(event, CLOCK_MONOTONIC, &deadline) < 0) {
        if (errno != EINTR) {
            return errno;
        }
    }
    return 0;
}

static void completed(struct usbd_urb *urb, struct usbd_pipe *pipe, void *event)
{
    (void)urb;
    (void)pipe;
    sem_post(event);
}

static void put_le32(uint8_t *bytes, uint32_t value)
{
    for (unsigned index = 0; index < 4; ++index) {
        bytes[index] = (uint8_t)(value >> (8 * index));
    }
}

static int write_header(FILE *file, uint32_t data_bytes)
{
    uint8_t header[44] = {
        'R', 'I', 'F', 'F', 0, 0, 0, 0, 'W', 'A', 'V', 'E',
        'f', 'm', 't', ' ', 16, 0, 0, 0, 1, 0, 1, 0,
        0, 0, 0, 0, 0, 0, 0, 0, SAMPLE_BYTES, 0, SAMPLE_BYTES * 8, 0,
        'd', 'a', 't', 'a', 0, 0, 0, 0,
    };
    put_le32(header + 4, 36 + data_bytes);
    put_le32(header + 24, SAMPLE_RATE);
    put_le32(header + 28, SAMPLE_RATE * SAMPLE_BYTES);
    put_le32(header + 40, data_bytes);
    return fwrite(header, 1, sizeof(header), file) == sizeof(header) ? 0 : EIO;
}

static int open_input(struct usbd_device *device, struct usbd_pipe **pipe)
{
    struct usbd_desc_node *node = NULL;
    if (!usbd_interface_descriptor(device, CONFIGURATION, STREAM_INTERFACE,
                                   STREAM_ALTERNATE, &node)) {
        return ENODEV;
    }
    for (int index = 0; ; ++index) {
        usbd_descriptors_t *desc = usbd_parse_descriptors(device, node, USB_DESC_ENDPOINT,
                                                         index, NULL);
        if (!desc) {
            return ENODEV;
        }
        const usbd_endpoint_descriptor_t *endpoint = (usbd_endpoint_descriptor_t *)desc;
        if (endpoint->bEndpointAddress == STREAM_ENDPOINT) {
            if ((endpoint->bmAttributes & 3) != 1 || endpoint->bInterval != 1
                || endpoint->wMaxPacketSize != PACKET_BYTES) {
                return ENOTSUP;
            }
            return usbd_open_pipe(device, desc, pipe);
        }
    }
}

static int read_packets(struct usbd_pipe *pipe, struct usbd_urb *urb, sem_t *ready,
                        uint8_t *bytes, usbd_isoch_frame_request_t *packets)
{
    for (unsigned index = 0; index < PACKETS_PER_REQUEST; ++index) {
        packets[index] = (usbd_isoch_frame_request_t){ .frame_len = PACKET_BYTES };
    }
    int status = usbd_setup_isochronous_stream(urb, URB_DIR_IN | URB_ISOCH_ASAP
                                               | URB_SHORT_XFER_OK, 0, bytes,
                                               PACKET_BYTES * PACKETS_PER_REQUEST, packets,
                                               PACKETS_PER_REQUEST);
    if (status == 0) {
        status = usbd_io(urb, pipe, completed, ready, 1000);
    }
    if (status == 0) {
        status = wait_for(ready, 2);
        if (status) {
            usbd_abort_pipe(pipe);
            return status;
        }
        uint32_t completion, transferred;
        status = usbd_urb_status(urb, &completion, &transferred);
        if (status == 0 && (completion & USBD_URB_STATUS_MASK) != USBD_STATUS_CMP) {
            status = EIO;
        }
    }
    return status;
}

static int record(struct usbd_pipe *pipe, FILE *file, unsigned seconds)
{
    uint32_t pending = seconds * SAMPLE_RATE * SAMPLE_BYTES;
    int status = write_header(file, pending);
    if (status) {
        usbd_close_pipe(pipe);
        return status;
    }
    sem_t ready;
    if (sem_init(&ready, 0, 0) < 0) {
        status = errno;
        usbd_close_pipe(pipe);
        return status;
    }
    uint8_t *bytes = usbd_alloc(PACKET_BYTES * PACKETS_PER_REQUEST);
    struct usbd_urb *urb = usbd_alloc_urb(NULL);
    usbd_isoch_frame_request_t *packets = NULL;
    status = usbd_alloc_isochronous_frame_list(PACKETS_PER_REQUEST, &packets);
    if (!bytes || !urb) {
        status = ENOMEM;
    }
    struct timespec start, now;
    if (status == 0 && clock_gettime(CLOCK_MONOTONIC, &start) < 0) {
        status = errno;
    }
    unsigned measured_packets = 0, measured_bytes = 0;
    while (status == 0 && pending) {
        if (clock_gettime(CLOCK_MONOTONIC, &now) < 0) {
            status = errno;
            break;
        }
        if (now.tv_sec - start.tv_sec > (time_t)seconds + 4) {
            status = ETIMEDOUT;
            break;
        }
        status = read_packets(pipe, urb, &ready, bytes, packets);
        for (unsigned index = 0; status == 0 && index < PACKETS_PER_REQUEST && pending; ++index) {
            const unsigned count = packets[index].frame_len;
            if (packets[index].frame_status || count == 0) {
                continue;
            }
            if (count > PACKET_BYTES || count % SAMPLE_BYTES) {
                status = EIO;
                break;
            }
            if (measured_packets < 32) {
                measured_bytes += count;
                if (++measured_packets == 32 && measured_bytes < 32 * 94) {
                    fprintf(stderr, "USB microphone is not running at 48 kHz\n");
                    status = ENOTSUP;
                    break;
                }
            }
            const unsigned length = count < pending ? count : pending;
            if (fwrite(bytes + index * PACKET_BYTES, 1, length, file) != length) {
                status = EIO;
                break;
            }
            pending -= length;
        }
    }
    usbd_close_pipe(pipe);
    if (packets) {
        usbd_free_isochronous_frame_list(packets);
    }
    if (urb) {
        usbd_free_urb(urb);
    }
    if (bytes) {
        usbd_free(bytes);
    }
    sem_destroy(&ready);
    return status;
}

static int capture(struct usbd_device *device, unsigned seconds, const char *path)
{
    int status = usbd_select_interface(device, STREAM_INTERFACE, STREAM_ALTERNATE);
    if (status) {
        return status;
    }
    struct usbd_pipe *pipe = NULL;
    status = open_input(device, &pipe);
    if (status == 0) {
        const int stream = strcmp(path, "-") == 0;
        FILE *file = stream ? stdout : fopen(path, "wbx");
        if (!file) {
            status = errno;
            usbd_close_pipe(pipe);
        } else {
            if (stream) {
                /* Finish the USB cleanup when the speech endpoint closes the pipe. */
                signal(SIGPIPE, SIG_IGN);
            }
            status = record(pipe, file, seconds);
            if (fclose(file) != 0 && status == 0) {
                status = errno;
            }
            if (status && !stream) {
                remove(path);
            } else if (stream && status == EIO && errno == EPIPE) {
                status = 0;
            }
        }
    }
    usbd_select_interface(device, STREAM_INTERFACE, 0);
    return status;
}

int main(int argc, char **argv)
{
    char *end = NULL;
    const long seconds = argc == 3 ? strtol(argv[1], &end, 10) : 0;
    if (!end || *end || seconds < 1 || seconds > 300) {
        fprintf(stderr, "usage: picar-usb-mic SECONDS OUTPUT.wav|-\n");
        return EXIT_FAILURE;
    }
    if (sem_init(&device_ready, 0, 0) < 0) {
        perror("sem_init");
        return EXIT_FAILURE;
    }
    usbd_device_ident_t filter = {USB_VENDOR, USB_PRODUCT, USBD_CONNECT_WILDCARD,
                                  USBD_CONNECT_WILDCARD, USBD_CONNECT_WILDCARD};
    usbd_funcs_t callbacks = {_USBDI_NFUNCS, inserted, removed, NULL};
    usbd_connect_parm_t settings = {
        .path = "/dev/usb/io-usb-otg", .vusb = USB_VERSION, .vusbd = USBD_VERSION,
        .ident = &filter, .funcs = &callbacks, .connect_wait = 1,
    };
    struct usbd_connection *connection = NULL;
    int status = usbd_connect(&settings, &connection);
    if (status == 0) {
        status = wait_for(&device_ready, 2);
        if (status == 0) {
            struct usbd_device *device = NULL;
            status = usbd_attach(connection, &microphone, 0, &device);
            if (status == 0) {
                status = capture(device, (unsigned)seconds, argv[2]);
                usbd_detach(device);
            }
        }
        usbd_disconnect(connection);
    }
    sem_destroy(&device_ready);
    if (status) {
        fprintf(stderr, "USB microphone %04x:%04x: %s\n", USB_VENDOR, USB_PRODUCT,
                strerror(status));
    }
    return status ? EXIT_FAILURE : EXIT_SUCCESS;
}
