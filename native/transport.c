/* SPDX-License-Identifier: MIT */
#include <devctl.h>
#include <errno.h>
#include <hw/i2c.h>
#include <stdint.h>
#include <string.h>

enum { MAX_TRANSFER = 256 };

int picar_i2c_speed(int fd, unsigned hz)
{
    return devctl(fd, DCMD_I2C_SET_BUS_SPEED, &hz, sizeof(hz), NULL);
}

int picar_i2c_send(int fd, unsigned address, const uint8_t *bytes, unsigned size)
{
    struct { i2c_send_t header; uint8_t data[MAX_TRANSFER]; } message;
    if (address > 0x7f || !bytes || size == 0 || size > MAX_TRANSFER) {
        return EINVAL;
    }
    message.header = (i2c_send_t){ .slave = {address, I2C_ADDRFMT_7BIT},
                                  .len = size, .stop = 1 };
    memcpy(message.data, bytes, size);
    return devctl(fd, DCMD_I2C_SEND, &message, sizeof(message.header) + size, NULL);
}

int picar_i2c_recv(int fd, unsigned address, uint8_t *bytes, unsigned size)
{
    struct { i2c_recv_t header; uint8_t data[MAX_TRANSFER]; } message = {0};
    if (address > 0x7f || !bytes || size == 0 || size > MAX_TRANSFER) {
        return EINVAL;
    }
    message.header = (i2c_recv_t){ .slave = {address, I2C_ADDRFMT_7BIT},
                                  .len = size, .stop = 1 };
    int status = devctl(fd, DCMD_I2C_RECV, &message, sizeof(message.header) + size, NULL);
    if (status == 0) {
        memcpy(bytes, message.data, size);
    }
    return status;
}

int picar_i2c_read_register(int fd, unsigned address, uint8_t reg,
                            uint8_t *bytes, unsigned size)
{
    struct { i2c_sendrecv_t header; uint8_t data[MAX_TRANSFER]; } message = {0};
    if (address > 0x7f || !bytes || size == 0 || size > MAX_TRANSFER) {
        return EINVAL;
    }
    message.header = (i2c_sendrecv_t){ .slave = {address, I2C_ADDRFMT_7BIT},
                                      .send_len = 1, .recv_len = size, .stop = 1 };
    message.data[0] = reg;
    int status = devctl(fd, DCMD_I2C_SENDRECV, &message, sizeof(message.header) + size, NULL);
    if (status == 0) {
        memcpy(bytes, message.data, size);
    }
    return status;
}
