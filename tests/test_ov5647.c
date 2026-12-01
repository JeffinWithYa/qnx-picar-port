// SPDX-License-Identifier: MIT
// Copyright JeffinWithYa 2026
#include "ov5647_sensor.h"

#include <assert.h>
#include <errno.h>
#include <stdio.h>

struct fake_camera {
    uint8_t regs[65536];
    unsigned writes;
    int failed_read;
    int failed_write;
    int open_group;
    struct {
        uint16_t reg;
        uint8_t value;
    } pending[2][3];
    unsigned count[2];
};

static int read_reg(void *context, uint16_t reg, uint8_t *value)
{
    struct fake_camera *sensor = context;
    if (reg == sensor->failed_read) return EIO;
    *value = sensor->regs[reg];
    return 0;
}

static int write_reg(void *context, uint16_t reg, uint8_t value)
{
    struct fake_camera *sensor = context;
    ++sensor->writes;
    if (reg == sensor->failed_write) return EIO;
    if (reg == 0x3208) {
        unsigned group = value & 0x0f;
        assert(group < 2);
        switch (value >> 4) {
        case 0:
            sensor->open_group = (int)group;
            sensor->count[group] = 0;
            break;
        case 1:
            assert(sensor->open_group == (int)group);
            sensor->open_group = -1;
            break;
        case 10:
            assert(sensor->open_group == -1);
            for (unsigned i = 0; i < sensor->count[group]; ++i) {
                sensor->regs[sensor->pending[group][i].reg] = sensor->pending[group][i].value;
            }
            break;
        default:
            assert(0);
        }
        return 0;
    }
    if (sensor->open_group >= 0) {
        unsigned group = (unsigned)sensor->open_group;
        unsigned i = sensor->count[group]++;
        assert(i < 3);
        sensor->pending[group][i].reg = reg;
        sensor->pending[group][i].value = value;
        return 0;
    }
    sensor->regs[reg] = value;
    return 0;
}

static unsigned word(const struct fake_camera *sensor, uint16_t reg)
{
    return ((unsigned)sensor->regs[reg] << 8) | sensor->regs[reg + 1];
}

int main(void)
{
    struct fake_camera sensor = {.failed_read = -1, .failed_write = -1, .open_group = -1};
    struct ov5647_bus bus = {&sensor, read_reg, write_reg};

    assert(ov5647_configure(&bus) == ENODEV);
    assert(sensor.writes == 0);
    sensor.regs[0x300a] = 0x56;
    sensor.regs[0x300b] = 0x47;
    sensor.failed_read = 0x300b;
    assert(ov5647_configure(&bus) == EIO);
    assert(sensor.writes == 0);
    sensor.failed_read = -1;

    /* Fail partway through mode setup, then retry on the same sensor. */
    sensor.failed_write = 0x380f;
    assert(ov5647_configure(&bus) == EIO);
    assert(sensor.regs[0x4800] == 0x25 && sensor.regs[0x0100] == 0);
    sensor.failed_write = -1;
    assert(ov5647_configure(&bus) == 0);
    assert(word(&sensor, 0x3808) == OV5647_FRAME_WIDTH);
    assert(word(&sensor, 0x380a) == OV5647_FRAME_HEIGHT);
    assert(word(&sensor, 0x3804) - word(&sensor, 0x3800) + 1 == OV5647_FRAME_WIDTH + 8);
    assert(word(&sensor, 0x3806) - word(&sensor, 0x3802) + 1 == OV5647_FRAME_HEIGHT + 8);
    assert(sensor.regs[0x3811] == 5 && sensor.regs[0x3813] == 2);  /* ISP BGGR phase */
    assert(sensor.regs[0x503d] == 0);  /* Test-pattern generator is off. */
    assert(sensor.regs[0x4800] == 0x25 && sensor.regs[0x0100] == 0);

    assert(ov5647_start(&bus) == 0);
    assert(sensor.regs[0x4800] == 0x24 && sensor.regs[0x0100] == 1);
    assert(sensor.regs[0x3503] == 0);

    /* A failed multi-byte update must neither change the live value nor
     * switch off the existing automatic control. Preserve the VTS and gain
     * delay bits through every transition.
     */
    sensor.regs[0x3503] = 0x24;
    sensor.failed_write = 0x3502;
    assert(ov5647_set_exposure_us(&bus, 10000) == EIO);
    assert(word(&sensor, 0x3501) == 0 && sensor.regs[0x3503] == 0x24);
    sensor.failed_write = -1;
    assert(ov5647_set_exposure_us(&bus, OV5647_EXPOSURE_MIN_US) == 0);
    assert(word(&sensor, 0x3501) == (4 << 4));
    assert(ov5647_set_exposure_us(&bus, 10000) == 0);
    assert(word(&sensor, 0x3501) == (360 << 4));
    assert(ov5647_set_exposure_us(&bus, OV5647_EXPOSURE_MAX_US) == 0);
    assert(word(&sensor, 0x3501) == (1195 << 4) && sensor.regs[0x3503] == 0x25);
    assert(ov5647_set_gain16(&bus, OV5647_GAIN_MAX16) == 0);
    assert(word(&sensor, 0x350a) == 1023 && sensor.regs[0x3503] == 0x27);
    assert(ov5647_set_manual_controls(&bus, false, true) == 0 && sensor.regs[0x3503] == 0x26);
    assert(ov5647_set_manual_controls(&bus, false, false) == 0 && sensor.regs[0x3503] == 0x24);
    unsigned writes = sensor.writes;
    assert(ov5647_set_gain16(&bus, 15) == ERANGE && ov5647_set_gain16(&bus, 1024) == ERANGE);
    assert(ov5647_set_exposure_us(&bus, 0) == ERANGE);
    assert(ov5647_set_exposure_us(&bus, UINT32_MAX) == ERANGE && sensor.writes == writes);
    /* The standby command must still run if disabling the clock fails. */
    sensor.failed_write = 0x4800;
    assert(ov5647_stop(&bus) == EIO);
    assert(sensor.regs[0x0100] == 0);
    sensor.failed_write = -1;
    assert(ov5647_stop(&bus) == 0);
    assert(sensor.regs[0x4800] == 0x25);
    puts("OV5647 sensor register tests passed");
    return 0;
}
