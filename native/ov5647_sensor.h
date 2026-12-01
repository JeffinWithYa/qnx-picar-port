// SPDX-License-Identifier: MIT
// Copyright JeffinWithYa 2026
#ifndef PICAR_OV5647_SENSOR_H
#define PICAR_OV5647_SENSOR_H

#include <stdint.h>
#include <stdbool.h>

#ifdef __cplusplus
extern "C" {
#endif

#define OV5647_I2C_ADDRESS 0x36
#define OV5647_FRAME_WIDTH 1536
#define OV5647_FRAME_HEIGHT 864
#define OV5647_FRAME_RATE 30
#define OV5647_LANE_RATE_BPS 408333333U
#define OV5647_EXPOSURE_MIN_US 111U
#define OV5647_EXPOSURE_MAX_US 33231U
#define OV5647_GAIN_MIN16 16U
#define OV5647_GAIN_MAX16 1023U

/* The camera uses 16-bit register addresses (MSB first) and 8-bit data.
 * The caller owns power, bus serialization and CSI receiver configuration.
 * All callbacks and operations return zero on success or a POSIX error code.
 */
struct ov5647_bus {
    void *context;
    int (*read_reg)(void *context, uint16_t reg, uint8_t *value);
    int (*write_reg)(void *context, uint16_t reg, uint8_t value);
};

int ov5647_probe(const struct ov5647_bus *bus);
/* Verify chip identity before any write. Leave the transmitter in standby. */
int ov5647_configure(const struct ov5647_bus *bus);
/* Call only on the positively identified and configured sensor. */
int ov5647_start(const struct ov5647_bus *bus);
int ov5647_stop(const struct ov5647_bus *bus);

/* Optional controls for an external ISP, valid after configure(). The
 * caller serializes changes on this bus. Configuration defaults to sensor
 * AEC/AGC. A successful setter selects manual operation for that control.
 */
int ov5647_set_manual_controls(const struct ov5647_bus *bus,
                               bool manual_exposure, bool manual_gain);
int ov5647_set_exposure_us(const struct ov5647_bus *bus, uint32_t microseconds);
int ov5647_set_gain16(const struct ov5647_bus *bus, uint16_t gain16);

#ifdef __cplusplus
}
#endif
#endif
