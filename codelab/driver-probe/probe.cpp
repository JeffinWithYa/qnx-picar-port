// SPDX-License-Identifier: MIT
// Copyright JeffinWithYa 2026
#include "ov5647_sensor.h"
#include <cerrno>

int ov5647_probe(const ov5647_bus* bus)
{
    if (!bus || !bus->read_reg) return EINVAL;

    // Read the high and low chip ID bytes using bus->read_reg(bus->context, ...).
    // Return each read error immediately. Return zero only for ID 0x5647.
    return ENOSYS;
}
