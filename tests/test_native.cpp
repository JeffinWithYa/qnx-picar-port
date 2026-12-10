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
    Car car(io, Revision::v4, {}, 0x14, "");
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
    Car car(io, Revision::v5, {}, 0x14, "");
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
    Settings floor;
    floor.cliff = {75, 75, 75};
    floor.line = {348, 345, 333};
    sample = {40, {297, 141, 297}, now};
    assert(decide(sample, floor, true, 25, now).stop == Stop::line_lost);
    floor.center_contrast = 90;
    assert(decide(sample, floor, true, 25, now).stop == Stop::none);
    assert(decide(sample, floor, true, 25, now).steering == 0);
    floor.turn_contrast = 90;
    sample.grayscale = {148, 279, 316};
    assert(decide(sample, floor, true, 25, now).steering == -30);
    sample.grayscale = {310, 253, 151};
    assert(decide(sample, floor, true, 25, now).steering == 30);
    sample.grayscale = {321, 141, 378};
    assert(decide(sample, floor, true, 25, now).steering == 0);
    sample.grayscale = {145, 450, 146};
    assert(decide(sample, floor, true, 25, now).stop == Stop::line_lost);
    sample.grayscale = {445, 145, 438};
    assert(decide(sample, floor, true, 25, now).steering == 0);
    sample.grayscale = {445, 450, 438};
    assert(decide(sample, floor, true, 25, now).stop == Stop::line_lost);
    sample.grayscale = {150, 146, 155};
    assert(decide(sample, floor, true, 25, now).stop == Stop::line_lost);
    sample.grayscale[1] = 4;
    assert(decide(sample, floor, true, 25, now).stop == Stop::cliff);
}

void line_recovery()
{
    Settings s;
    const auto now = Clock::now();
    for (const int side : {-1, 1}) {
        TapeTracker track;
        Sample sample{70, side < 0 ? Counts{780, 2500, 2500} : Counts{2500, 2500, 780}, now};
        assert(track.update(sample, s, now).steering * side > 0);
        sample.grayscale = {2500, 2500, 2500};
        for (unsigned tick = 0; tick <= TapeTracker::first_sweep; ++tick) {
            const auto d = track.update(sample, s, now);
            assert(d.motion == TapeMotion::pivot);
            assert(d.stop == Stop::none && d.steering == (tick < TapeTracker::first_sweep ? side : -side)*30);
        }
        sample.grayscale[side < 0 ? 0 : 2] = 780;
        for (int i = 0; i < 3; ++i) {
            const auto d = track.update(sample, s, now);
            assert(d.motion == TapeMotion::pivot && d.steering == 30*side && track.reacquired == 0);
        }
        sample.grayscale = {2500, 780, 2500};
        assert(track.update(sample, s, now).motion == TapeMotion::hold);
        sample.grayscale[1] = 2500;
        assert(track.update(sample, s, now).motion == TapeMotion::pivot);
        sample.grayscale[1] = 780;
        assert(track.update(sample, s, now).motion == TapeMotion::hold && track.searching());
        assert(track.update(sample, s, now).motion == TapeMotion::follow && !track.searching());
        assert(track.reacquired == 1 && track.last_side == side);
    }
    Sample floor{70, {2500, 2500, 2500}, now};
    TapeTracker empty(1);
    for (unsigned tick = 0; tick < TapeTracker::max_ticks; ++tick)
        assert(empty.update(floor, s, now).stop == Stop::none);
    assert(empty.update(floor, s, now).stop == Stop::search_exhausted);
    TapeTracker guard;
    assert(guard.update(floor, s, now).steering == -30);
    assert(guard.update(floor, s, now + 101ms).stop == Stop::stale);
    floor.range_cm = 24;
    assert(guard.update(floor, s, now).stop == Stop::obstacle);
    floor.range_cm.reset();
    assert(guard.update(floor, s, now).stop == Stop::no_echo);
    floor.range_cm = 70;
    floor.grayscale[0] = 2;
    assert(guard.update(floor, s, now).stop == Stop::cliff);
    floor.grayscale = {780, 2500, 780};
    assert(guard.update(floor, s, now).stop == Stop::line_lost);
    floor.grayscale = {780, 780, 780};
    assert(guard.update(floor, s, now).stop == Stop::line_lost);
    Settings wood;
    wood.line = {348, 345, 333};
    wood.cliff = {75, 75, 75};
    wood.turn_contrast = wood.center_contrast = 90;
    TapeTracker corner(1);
    floor.grayscale = {450, 450, 450};
    assert(corner.update(floor, wood, now).motion == TapeMotion::pivot);
    floor.grayscale = {324, 328, 377}; // Shaded wood at the end of the physical sweep.
    auto d = corner.update(floor, wood, now);
    assert(d.motion == TapeMotion::pivot && d.steering > 0 && corner.last_side == 1);
}

void explore_leg()
{
    const auto start = Clock::now();
    auto step = [&](ExploreLeg& leg, double cm, int milliseconds) {
        const auto now = start + std::chrono::milliseconds(milliseconds);
        return leg.update({cm, {2500, 2500, 2500}, now}, Settings{}, now);
    };
    ExploreLeg tight(-25), blocked(25), open(25), ahead(0);
    assert(step(tight, 38, 0).motion == TapeMotion::pivot);
    assert(step(tight, 52, 100).motion == TapeMotion::pivot);
    assert(step(tight, 48, 200).motion == TapeMotion::pivot);
    assert(step(tight, 51, 300).motion == TapeMotion::pivot);
    const auto enter = step(tight, 52, 400);
    assert(enter.stop == Stop::none && enter.motion == TapeMotion::follow && enter.steering == 0);
    assert(step(tight, 39, 500).motion == TapeMotion::follow);
    assert(step(tight, 35, 600).stop == Stop::obstacle);
    assert(step(ahead, 40, 0).stop == Stop::no_opening);
    assert(step(blocked, 38, 0).motion == TapeMotion::pivot);
    assert(step(blocked, 39, 2000).stop == Stop::no_opening);
    assert(step(open, 85, 0).steering == 25);
    assert(step(open, 84, 1400).steering == 0);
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
    // The live PiCar's OTA scale applies to every dashboard move.
    assert((car.drive(85, 0) == std::array<double, 2>{42.5, -42.5}));
    assert((car.drive(85, -20) == std::array<double, 2>{34, -42.5}));
    assert((car.drive(85, 20) == std::array<double, 2>{42.5, -34}));
    assert((car.drive(100, 30) == std::array<double, 2>{50, -35}));
    car.stop();
    const auto applied = car.drive(100, 20);
    assert(applied[0] == 50 && applied[1] == -40);
    const auto previous = io.writes.size();
    car.pivot(60);
    // Right wheel changes direction. Motors must be disabled before reapplying power.
    assert((io.writes[previous] == std::array<unsigned, 3>{0x2c, 0, 0}));
    assert((io.writes[previous + 1] == std::array<unsigned, 3>{0x2d, 0, 0}));
    if (revision == Revision::v4) {
        assert((io.pins.back() == std::make_pair(24u, false)));
        assert((io.writes.back() == std::array<unsigned, 3>{0x2c, 0x04, 0xcc}));
    } else {
        assert((io.writes.back() == std::array<unsigned, 3>{0x2e, 0x04, 0xcc}));
    }
    car.pivot(-60);
    if (revision == Revision::v4) {
        assert((io.pins.back() == std::make_pair(24u, true)));
    } else {
        assert((io.writes.back() == std::array<unsigned, 3>{0x2f, 0x04, 0xcc}));
    }
    assert(car.drive(-30, 0)[0] == -15);
    const unsigned active = revision == Revision::v4 ? 0x2c : 0x2e;
    assert((io.writes.back() == std::array<unsigned, 3>{active, 0x02, 0x66}));
    car.stop();
    std::ofstream(path) << "0";
    assert(car.drive(100, 0)[0] == 0);
    car.pivot(60);
    assert(io.writes.back()[1] == 0 && io.writes.back()[2] == 0);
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
    explore_leg();
    line_recovery();
}
