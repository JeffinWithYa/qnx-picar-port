// SPDX-License-Identifier: MIT
// Copyright JeffinWithYa 2026
#include "ov5647_sensor.h"
#include <cerrno>
#include <iostream>
#include <vector>

namespace {
constexpr uint16_t id_high = 0x300a;
constexpr uint16_t id_low = 0x300b;

struct Sensor {
    uint8_t high;
    uint8_t low;
    uint16_t failing_register;
    int read_error;
    std::vector<uint16_t> reads;
    unsigned writes = 0;
};

int read_register(void* context, uint16_t reg, uint8_t* value)
{
    auto& sensor = *static_cast<Sensor*>(context);
    sensor.reads.push_back(reg);
    if (reg == sensor.failing_register) return sensor.read_error;
    if (reg == id_high) *value = sensor.high;
    else if (reg == id_low) *value = sensor.low;
    else return EINVAL;
    return 0;
}

int write_register(void* context, uint16_t, uint8_t)
{
    ++static_cast<Sensor*>(context)->writes;
    return EACCES;
}

bool check(const char* label, Sensor sensor, int expected, const std::vector<uint16_t>& reads)
{
    const ov5647_bus bus{&sensor, read_register, write_register};
    const int result = ov5647_probe(&bus);
    if (result == expected && sensor.reads == reads && sensor.writes == 0) {
        std::cout << "PASS " << label << '\n';
        return true;
    }
    std::cerr << "FAIL " << label << " (expected status " << expected << ", got " << result
              << "). Registers read:";
    for (const auto reg : sensor.reads) std::cerr << " 0x" << std::hex << reg;
    std::cerr << std::dec << ". Writes attempted: " << sensor.writes << '\n';
    return false;
}
} // namespace

int main()
{
    int failures = 0;
    failures += !check("matching chip", {0x56, 0x47, 0, 0, {}}, 0, {id_high, id_low});
    failures += !check("wrong low byte", {0x56, 0x40, 0, 0, {}}, ENODEV, {id_high, id_low});
    failures += !check("wrong high byte", {0x12, 0x47, 0, 0, {}}, ENODEV, {id_high, id_low});
    failures += !check("unreachable bus", {0, 0, id_high, EIO, {}}, EIO, {id_high});
    failures += !check("second read times out", {0x56, 0, id_low, ETIMEDOUT, {}},
                       ETIMEDOUT, {id_high, id_low});
    const ov5647_bus missing_reader{};
    if (ov5647_probe(nullptr) != EINVAL || ov5647_probe(&missing_reader) != EINVAL) {
        std::cerr << "FAIL missing bus or read callback must return EINVAL\n";
        ++failures;
    }
    return failures == 0 ? 0 : 1;
}
