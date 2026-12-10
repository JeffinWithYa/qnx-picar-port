// SPDX-License-Identifier: MIT
#include "control.hpp"

#include <algorithm>
#include <cerrno>
#include <cmath>
#include <exception>
#include <fstream>
#include <sstream>
#include <stdexcept>
#include <thread>
#include <utility>

namespace picar {
namespace {
constexpr unsigned period = 4095;
constexpr unsigned pwm_clock = 72'000'000;
constexpr std::array<unsigned, 2> v4_pwm{13, 12};
constexpr std::array<unsigned, 2> v4_direction{23, 24};

unsigned read_speed_percent(const std::string& path)
{
    std::ifstream file(path, std::ios::binary);
    if (!file) {
        if (errno == ENOENT) {
            return 100;  // Existing installations run at their original duty.
        }
        throw std::runtime_error("cannot read motor speed limit " + path);
    }
    char bytes[8];
    file.read(bytes, sizeof bytes);
    std::string value(bytes, static_cast<std::size_t>(file.gcount()));
    if (!value.empty() && value.back() == '\n') {
        value.pop_back();
        if (!value.empty() && value.back() == '\r') {
            value.pop_back();
        }
    }
    if (!file.eof() || file.bad() || value.empty() || value.size() > 3
        || value.find_first_not_of("0123456789") != std::string::npos
        || std::stoul(value) > 100) {
        throw std::runtime_error("invalid motor speed limit in " + path + " (expected 0..100)");
    }
    return static_cast<unsigned>(std::stoul(value));
}

double limit(double value, double low, double high)
{
    if (!std::isfinite(value)) {
        throw std::invalid_argument("control inputs must be finite");
    }
    return std::clamp(value, low, high);
}

template<class T, std::size_t N>
void setting_values(std::string value, std::array<T, N>& result)
{
    for (char& byte : value) {
        if (byte == '[' || byte == ']' || byte == '(' || byte == ')' || byte == ',') {
            byte = ' ';
        }
    }
    std::istringstream numbers(value);
    for (auto& item : result) {
        if (!(numbers >> item)) {
            throw std::invalid_argument("invalid calibration values");
        }
    }
    std::string extra;
    if (numbers >> extra) {
        throw std::invalid_argument("unexpected calibration values");
    }
}
} // namespace

Settings read_settings(const std::string& path)
{
    Settings settings;
    std::ifstream file(path);
    if (!file) {
        throw std::runtime_error("cannot read calibration file " + path);
    }
    std::string line;
    while (std::getline(file, line)) {
        const auto equal = line.find('=');
        if (equal == std::string::npos) {
            continue;
        }
        std::istringstream name(line.substr(0, equal));
        std::string key;
        name >> key;
        const auto value = line.substr(equal + 1);
        if (key == "line_reference") {
            setting_values(value, settings.line);
        } else if (key == "cliff_reference") {
            setting_values(value, settings.cliff);
        } else if (key == "center_line_contrast" || key == "turn_line_contrast") {
            std::array<unsigned, 1> counts{};
            setting_values(value, counts);
            if (counts[0] > 4095) {
                throw std::invalid_argument(key + " outside ADC range");
            }
            (key == "center_line_contrast" ? settings.center_contrast : settings.turn_contrast) = counts[0];
        } else if (key == "picarx_dir_motor") {
            setting_values(value, settings.motor_polarity);
        } else {
            constexpr std::array<const char*, 3> axes{
                "picarx_cam_pan_servo", "picarx_cam_tilt_servo", "picarx_dir_servo"};
            for (unsigned i = 0; i < axes.size(); ++i) {
                if (key == axes[i]) {
                    std::array<double, 1> offset{};
                    setting_values(value, offset);
                    settings.servo_offset[i] = limit(offset[0], -90, 90);
                }
            }
        }
    }
    for (unsigned i = 0; i < settings.line.size(); ++i) {
        if (settings.line[i] > 4095 || settings.cliff[i] > 4095
            || settings.cliff[i] >= settings.line[i]) {
            throw std::invalid_argument("expected 0 <= cliff < line <= 4095");
        }
    }
    for (const auto polarity : settings.motor_polarity) {
        if (polarity != 1 && polarity != -1) {
            throw std::invalid_argument("motor polarity must be 1 or -1");
        }
    }
    return settings;
}

unsigned servo_ticks(double degrees)
{
    const double angle = limit(degrees, -90, 90);
    const double pulse_us = 500 + (angle + 90) * 2000 / 180;
    return static_cast<unsigned>(pulse_us * period / 20'000);
}

Car::Car(Io& io, Revision revision, Settings settings, unsigned address, std::string speed_file)
    : io_(io), revision_(revision), settings_(settings), address_(address),
      speed_file_(std::move(speed_file))
{
    if (address < 0x14 || address > 0x16) {
        throw std::invalid_argument("Robot HAT address must be 0x14, 0x15 or 0x16");
    }
}

Car::~Car()
{
    try {
        stop();
    } catch (...) {
        // Explicit stop() reports cleanup errors to the caller.
    }
}

void Car::word(unsigned reg, unsigned value)
{
    const std::array<std::uint8_t, 3> bytes{
        static_cast<std::uint8_t>(reg), static_cast<std::uint8_t>(value >> 8),
        static_cast<std::uint8_t>(value)};
    io_.write(address_, bytes.data(), bytes.size());
}

unsigned Car::adc(unsigned channel)
{
    if (channel > 4) {
        throw std::invalid_argument("ADC channel must be A0 to A4");
    }
    word(0x17 - channel, 0);
    const unsigned high = io_.read_byte(address_);
    const unsigned low = io_.read_byte(address_);
    const unsigned counts = (high << 8) | low;
    if (counts > 4095) {
        throw std::runtime_error("Robot HAT returned an invalid 12-bit ADC value");
    }
    return counts;
}

Counts Car::grayscale()
{
    return {adc(0), adc(1), adc(2)};
}

double Car::battery()
{
    return adc(4) * 9.9 / 4095;
}

std::optional<double> Car::range_cm()
{
    return io_.range_cm();
}

void Car::timer(unsigned group, unsigned hz)
{
    if (frequencies_[group] == hz) {
        return;
    }
    if (frequencies_[group]) {
        throw std::logic_error("PWM timer already has a different frequency");
    }
    const auto divisor = static_cast<unsigned>(
        std::lround(static_cast<double>(pwm_clock) / ((period + 1) * hz)));
    word(0x44 + group, period);
    word(0x40 + group, divisor - 1);
    frequencies_[group] = hz;
}

void Car::duty(unsigned channel, unsigned ticks)
{
    word(0x20 + channel, ticks);
}

void Car::servo(Servo axis, double degrees)
{
    const auto channel = static_cast<unsigned>(axis);
    const double physical_angle = axis == Servo::steering ? limit(degrees, -30, 30)
                                : axis == Servo::tilt ? -limit(degrees, -35, 65)
                                : -limit(degrees, -90, 90);
    timer(0, 50);
    duty(channel, servo_ticks(physical_angle + settings_.servo_offset[channel]));
}

void Car::stop()
{
    speed_percent_.reset();
    if (!armed_) {
        return;
    }
    std::exception_ptr error;
    const unsigned last = revision_ == Revision::v4 ? 13 : 15;
    for (unsigned channel = 12; channel <= last; ++channel) {
        try {
            duty(channel, 0);
        } catch (...) {
            if (!error) {
                error = std::current_exception();
            }
        }
    }
    previous_ = {};
    if (error) {
        std::rethrow_exception(error);
    }
    armed_ = false;
}

std::array<double, 2> Car::drive(double speed, double steering)
{
    speed = limit(speed, -100, 100);
    steering = limit(steering, -30, 30);
    const double inner = 1 - std::abs(steering) / 100;
    return drive_wheels(speed * (steering < 0 ? inner : 1),
                        speed * (steering > 0 ? inner : 1));
}

void Car::pivot(double signed_duty)
{
    const double duty = limit(signed_duty, -100, 100);
    drive_wheels(duty, -duty);
}

std::array<double, 2> Car::drive_wheels(double left, double right)
{
    // Read once per motion session, outside the timed feedback iterations.
    auto percent = speed_percent_;
    if ((left != 0 || right != 0) && !percent) {
        percent = read_speed_percent(speed_file_);
    }
    const double scale = percent.value_or(100) / 100.0;
    const std::array<double, 2> target{
        left * scale * settings_.motor_polarity[0],
        -right * scale * settings_.motor_polarity[1]};
    try {
        if (target[0] * previous_[0] < 0 || target[1] * previous_[1] < 0) {
            stop();
            std::this_thread::sleep_for(std::chrono::milliseconds(20));
        }
        if (!armed_) {
            armed_ = true;
            stop();
            armed_ = true;
            timer(3, revision_ == Revision::v4 ? 1758 : 100);
        }
        for (unsigned motor = 0; motor < target.size(); ++motor) {
            const auto ticks = static_cast<unsigned>(std::abs(target[motor]) * period / 100);
            if (revision_ == Revision::v4) {
                if (target[motor]) {
                    io_.output(v4_direction[motor], target[motor] < 0);
                }
                duty(v4_pwm[motor], ticks);
            } else {
                const unsigned first = 12 + motor * 2;
                const unsigned reverse = target[motor] < 0;
                duty(first + (1 - reverse), 0);
                duty(first + reverse, ticks);
            }
        }
        previous_ = target;
        speed_percent_ = percent;
        return target;
    } catch (...) {
        try {
            stop();
        } catch (...) {
            // Keep the original exception while the destructor retries zeroing.
        }
        throw;
    }
}

Decision decide(const Sample& sample, const Settings& settings, bool follow_line,
                double stop_cm, Clock::time_point now)
{
    using namespace std::chrono_literals;
    if (now - sample.taken > 100ms) {
        return {Stop::stale};
    }
    if (!sample.range_cm || !std::isfinite(*sample.range_cm) || *sample.range_cm <= 0) {
        return {Stop::no_echo};
    }
    if (*sample.range_cm <= stop_cm) {
        return {Stop::obstacle};
    }
    unsigned dark = 0;
    double steering = 0;
    constexpr std::array<double, 3> positions{-20, 0, 20};
    for (unsigned i = 0; i < sample.grayscale.size(); ++i) {
        if (sample.grayscale[i] <= settings.cliff[i]) {
            return {Stop::cliff};
        }
        if (sample.grayscale[i] < settings.line[i]) {
            dark |= 1u << i;
            steering += positions[i];
        }
    }
    if (!follow_line) {
        return {Stop::none};
    }
    // A bend may put even the adjacent sensor below the tape threshold.
    // Use full lock only when a calibrated outer sensor clearly wins.
    if (settings.turn_contrast > 0) {
        const auto& g = sample.grayscale;
        if ((dark & 1) && g[0] + settings.turn_contrast <= std::min(g[1], g[2])) {
            return {Stop::none, -30};
        }
        if ((dark & 4) && g[2] + settings.turn_contrast <= std::min(g[0], g[1])) {
            return {Stop::none, 30};
        }
    }
    if ((dark & 2) && settings.center_contrast > 0
        && sample.grayscale[1] + settings.center_contrast
            <= std::min(sample.grayscale[0], sample.grayscale[2])) {
        return {Stop::none, 0};
    }
    if (dark == 0 || dark == 5 || dark == 7) {
        return {Stop::line_lost};
    }
    return {Stop::none, steering / (dark == 3 || dark == 6 ? 2 : 1)};
}

Decision TapeTracker::update(const Sample& sample, const Settings& settings, Clock::time_point now)
{
    auto decision = decide(sample, settings, true, 25.0, now);
    if (!searching() && decision.stop == Stop::none) {
        if (decision.steering != 0) last_side = decision.steering < 0 ? -1 : 1;
        return decision;
    }
    if (searching() && decision.stop == Stop::none && settings.turn_contrast > 0) {
        // Dim wood can put one or two sensors just below the line threshold.
        // Keep sweeping until the array actually sees a contrasting stripe.
        const auto bounds = std::minmax_element(sample.grayscale.begin(), sample.grayscale.end());
        if (*bounds.second - *bounds.first < settings.turn_contrast) {
            decision = {Stop::line_lost};
        }
    } else if (decision.stop == Stop::line_lost) {
        // Only bare floor starts a sweep. A split stripe or uniform dark
        // patch is ambiguous, even when encountered during recovery.
        for (unsigned i = 0; i < sample.grayscale.size(); ++i) {
            if (sample.grayscale[i] < settings.line[i]) return decision;
        }
    } else if (decision.stop != Stop::none) {
        return decision;
    }
    if (!searching()) first_side_ = last_side == 0 ? -1 : last_side;
    if (decision.stop == Stop::none && decision.steering == 0 && hits_ == 1) {
        ++reacquired;
        hits_ = attempt_ticks_ = 0;
        return decision;
    }
    if (++attempt_ticks_ > max_ticks) return {Stop::search_exhausted};
    if (decision.stop == Stop::none && decision.steering == 0) {
        hits_ = 1;
        return {Stop::none, 0, TapeMotion::hold};
    }
    hits_ = 0;
    ++search_ticks;
    int side = attempt_ticks_ <= first_sweep ? first_side_ : -first_side_;
    if (decision.stop == Stop::none) {
        // The tape reached an outside sensor. Rotate it under the center
        // sensor before applying forward drive again.
        side = decision.steering < 0 ? -1 : 1;
        last_side = side;
    }
    return {Stop::none, side * 30.0, TapeMotion::pivot};
}

Decision ExploreLeg::update(const Sample& sample, const Settings& settings, Clock::time_point now)
{
    const auto guard = decide(sample, settings, false, 35, now);
    if (guard.stop != Stop::none) return guard;
    const auto range = *sample.range_cm;
    if (!started_) {
        started_ = true;
        started_at_ = now;
        turning_ = range < 45;
    }
    if (turning_) {
        if (heading_ == 0 || now - started_at_ >= std::chrono::seconds(2))
            return {Stop::no_opening};
        clear_samples_ = range >= 50 ? clear_samples_ + 1 : 0;
        if (clear_samples_ < 2) return {Stop::none, heading_, TapeMotion::pivot};
        // The chassis has already turned to this side. Enter the opening straight.
        turning_ = false;
        heading_ = 0;
    }
    // In open space, steer through an arc while rolling, then straighten out.
    return {Stop::none, now - started_at_ < std::chrono::milliseconds(1400) ? heading_ : 0};
}

const char* describe(Stop reason)
{
    switch (reason) {
    case Stop::none: return "clear";
    case Stop::no_echo: return "no echo";
    case Stop::obstacle: return "obstacle";
    case Stop::cliff: return "cliff threshold";
    case Stop::line_lost: return "line lost or ambiguous";
    case Stop::search_exhausted: return "tape search exhausted";
    case Stop::stale: return "stale sensor sample";
    case Stop::deadline: return "control deadline";
    case Stop::no_opening: return "no clear opening";
    }
    return "unknown stop reason";
}

} // namespace picar
