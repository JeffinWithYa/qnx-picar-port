// SPDX-License-Identifier: MIT
#include "../native/control.hpp"

#include <array>
#include <cassert>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <stdexcept>
#include <utility>
#include <vector>
#include <unistd.h>

using namespace picar;
using namespace std::chrono_literals;

namespace {
class TraceBus final : public Io {
public:
    void write(unsigned address, const std::uint8_t* bytes, unsigned size) override
    {
        assert(address == 0x14 && size == 3);
        writes.push_back({bytes[0], bytes[1], bytes[2]});
        if (bytes[0] == fail_once) {
            fail_once = 0;
            throw std::runtime_error("injected bus fault");
        }
    }
    std::uint8_t read_byte(unsigned) override { return bytes.at(index++); }
    void output(unsigned pin, bool value) override { pins.emplace_back(pin, value); }
    std::optional<double> range_cm() override { return 85; }

    std::vector<std::array<unsigned, 3>> writes;
    std::vector<std::pair<unsigned, bool>> pins;
    std::array<std::uint8_t, 2> bytes{0x0c, 0x80};
    unsigned index = 0;
    unsigned fail_once = 0;
};

void battery_and_servo()
{
    TraceBus io;
    Car car(io, Revision::v4);
    assert(io.writes.empty() && io.pins.empty());
    assert(std::abs(car.battery() - 7.73626) < 0.001);
    assert((io.writes.back() == std::array<unsigned, 3>{0x13, 0, 0}));
    assert(io.pins.empty());
    car.servo(Servo::steering, 30);
    assert((io.writes.back() == std::array<unsigned, 3>{0x22, 0x01, 0x77}));
}

void v4_output()
{
    TraceBus io;
    Car car(io, Revision::v4);
    car.drive(25, 0);
    assert((io.pins == std::vector<std::pair<unsigned, bool>>{{23, false}, {24, true}}));
    assert((io.writes.back() == std::array<unsigned, 3>{0x2c, 0x03, 0xff}));
    const auto before = io.writes.size();
    car.drive(-25, 0);
    assert((io.writes[before] == std::array<unsigned, 3>{0x2c, 0, 0}));
    assert((io.writes[before + 1] == std::array<unsigned, 3>{0x2d, 0, 0}));
    io.fail_once = 0x2c;
    try {
        car.stop();
        assert(false);
    } catch (const std::runtime_error&) {
        assert((io.writes.back() == std::array<unsigned, 3>{0x2d, 0, 0}));
    }
}

void v5_output()
{
    TraceBus io;
    Car car(io, Revision::v5);
    car.drive(20, 0);
    assert(io.pins.empty());
    assert((io.writes.back() == std::array<unsigned, 3>{0x2f, 0x03, 0x33}));
    car.stop();
    for (unsigned channel = 0; channel < 4; ++channel) {
        assert((io.writes[io.writes.size() - 4 + channel]
                == std::array<unsigned, 3>{0x2c + channel, 0, 0}));
    }
}

void guards()
{
    const auto now = Clock::now();
    const Settings settings;
    Sample sample{85, {850, 2500, 2500}, now};
    assert(decide(sample, settings, true, 25, now).steering == -20);
    assert(decide(sample, settings, true, 25, now + 101ms).stop == Stop::stale);
    sample.grayscale[0] = 480;
    assert(decide(sample, settings, true, 25, now).stop == Stop::cliff);
    sample.range_cm = 21;
    assert(decide(sample, settings, true, 25, now).stop == Stop::obstacle);
    sample.range_cm.reset();
    assert(decide(sample, settings, true, 25, now).stop == Stop::no_echo);
}

void speed_update(Revision revision)
{
    char path[] = "/tmp/picar-speed-XXXXXX";
    const int fd = mkstemp(path);
    assert(fd != -1);
    close(fd);
    assert(std::remove(path) == 0);
    TraceBus io;
    Car car(io, revision, {}, 0x14, path);
    assert(car.drive(100, 0)[0] == 100);
    car.stop();
    std::ofstream(path) << "50\r\n";
    const auto applied = car.drive(100, 20);
    assert(applied[0] == 50 && applied[1] == -40);
    assert(car.drive(-30, 0)[0] == -15);
    const unsigned active = revision == Revision::v4 ? 0x2c : 0x2e;
    assert((io.writes.back() == std::array<unsigned, 3>{active, 0x02, 0x66}));
    car.stop();
    std::ofstream(path) << "0";
    assert(car.drive(100, 0)[0] == 0);
    car.stop();
    for (const char* bad : {"", "-1", "101", "5.0", "50\n100", "bad"}) {
        std::ofstream(path) << bad;
        const auto before = io.writes.size();
        try {
            car.drive(100, 0);
            assert(false);
        } catch (const std::runtime_error&) {
            assert(io.writes.size() == before);
        }
        car.drive(0, 0);
        car.stop();
    }
    std::ofstream(path) << "100\n";
    assert(car.drive(100, 0)[0] == 100);
    assert(std::remove(path) == 0);
}
} // namespace

int main()
{
    battery_and_servo();
    v4_output();
    v5_output();
    speed_update(Revision::v4);
    speed_update(Revision::v5);
    guards();
}
