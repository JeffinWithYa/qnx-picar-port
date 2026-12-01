// SPDX-License-Identifier: MIT
// Copyright JeffinWithYa 2026
#include "ov5647_sensor.h"
#include <devctl.h>
#include <fcntl.h>
#include <hw/i2c.h>
#include <unistd.h>

#include <cerrno>
#include <cstdio>
#include <cstring>

namespace {
struct Port {
    const char* path;
    int fd;
};

int read_register(void* context, uint16_t reg, uint8_t* value)
{
    const auto& port = *static_cast<Port*>(context);
    struct {
        i2c_sendrecv_t header;
        uint8_t bytes[2];
    } message{};
    message.header.slave.addr = OV5647_I2C_ADDRESS;
    message.header.slave.fmt = I2C_ADDRFMT_7BIT;
    message.header.send_len = 2;
    message.header.recv_len = 1;
    message.header.stop = 1;
    message.bytes[0] = static_cast<uint8_t>(reg >> 8);
    message.bytes[1] = static_cast<uint8_t>(reg);

    // TODO: dispatch the combined transfer using the exact header + payload length.
    const int status = ENOSYS;
    if (status != EOK) {
        std::fprintf(stderr, "%s: reading register 0x%04x: %s (%d)\n",
                     port.path, static_cast<unsigned>(reg), std::strerror(status), status);
        return status;
    }
    *value = message.bytes[0];
    std::printf("0x%04x -> 0x%02x\n", static_cast<unsigned>(reg), static_cast<unsigned>(*value));
    return EOK;
}
} // namespace

int main(int argc, char** argv)
{
    if (argc != 2 || (std::strcmp(argv[1], "/dev/i2c4") && std::strcmp(argv[1], "/dev/i2c6"))) {
        std::fprintf(stderr, "usage: qnx-probe /dev/i2c4|/dev/i2c6\n");
        return 2;
    }
    Port port{argv[1], open(argv[1], O_RDWR | O_CLOEXEC)};
    if (port.fd < 0) {
        std::perror(port.path);
        return 1;
    }
    const ov5647_bus bus{&port, read_register, nullptr};
    const int result = ov5647_probe(&bus);
    close(port.fd);
    if (result != EOK) {
        std::fprintf(stderr, "OV5647 probe on %s: %s (%d)\n", port.path, std::strerror(result), result);
        return 1;
    }
    std::printf("OV5647 detected on %s\n", port.path);
    return 0;
}
