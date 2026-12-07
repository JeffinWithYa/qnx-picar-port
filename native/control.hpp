// SPDX-License-Identifier: MIT
#pragma once

#include <array>
#include <chrono>
#include <cstdint>
#include <memory>
#include <optional>
#include <string>

namespace picar {

using Clock = std::chrono::steady_clock;
using Counts = std::array<unsigned, 3>;
enum class Revision { v4, v5 };
enum class Servo { pan, tilt, steering };

class Io {
public:
    virtual ~Io() = default;
    virtual void write(unsigned address, const std::uint8_t* bytes, unsigned size) = 0;
    virtual std::uint8_t read_byte(unsigned address) = 0;
    virtual void output(unsigned pin, bool high) = 0;
    virtual std::optional<double> range_cm() = 0;
};

std::unique_ptr<Io> qnx_io(const char* i2c, const char* gpio);
std::unique_ptr<Io> simulated_io(std::string scenario);

struct Settings {
    Counts line{1000, 1000, 1000};
    Counts cliff{500, 500, 500};
    std::array<double, 3> servo_offset{};
    std::array<int, 2> motor_polarity{1, 1};
};

Settings read_settings(const std::string& path);
unsigned servo_ticks(double degrees);

class Car {
public:
    Car(Io& io, Revision revision, Settings settings = {}, unsigned address = 0x14,
        std::string speed_file = "/data/picar-x/speed-percent");
    ~Car();
    Car(const Car&) = delete;
    Car& operator=(const Car&) = delete;

    unsigned adc(unsigned channel);
    Counts grayscale();
    double battery();
    std::optional<double> range_cm();
    void servo(Servo axis, double degrees);
    std::array<double, 2> drive(double speed, double steering);
    void stop();

private:
    void word(unsigned reg, unsigned value);
    void timer(unsigned group, unsigned hz);
    void duty(unsigned channel, unsigned ticks);

    Io& io_;
    Revision revision_;
    Settings settings_;
    unsigned address_;
    std::string speed_file_;
    std::optional<unsigned> speed_percent_;
    std::array<unsigned, 4> frequencies_{};
    std::array<double, 2> previous_{};
    bool armed_ = false;
};

struct Sample {
    std::optional<double> range_cm;
    Counts grayscale;
    Clock::time_point taken;
};

enum class Stop { none, no_echo, obstacle, cliff, line_lost, stale, deadline };
struct Decision {
    Stop stop;
    double steering = 0;
};

Decision decide(const Sample& sample, const Settings& settings, bool follow_line,
                double stop_cm, Clock::time_point now);
const char* describe(Stop reason);

} // namespace picar
