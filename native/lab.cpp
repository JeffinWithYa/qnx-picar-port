// SPDX-License-Identifier: MIT
#include "control.hpp"
#include "perception.hpp"

#include <algorithm>
#include <cerrno>
#include <cmath>
#include <csignal>
#include <cstdlib>
#include <ctime>
#include <iomanip>
#include <iostream>
#include <poll.h>
#include <stdexcept>
#include <string_view>
#include <system_error>
#include <thread>
#include <unistd.h>
#include <vector>

#ifdef __QNXNTO__
#include <sys/neutrino.h>
#include <time.h>
#endif

namespace {
using namespace picar;
using namespace std::chrono_literals;
constexpr auto period = 100ms;
volatile std::sig_atomic_t interrupted = 0;

void interrupt(int)
{
    interrupted = 1;
}

const char* environment(const char* key, const char* fallback)
{
    const auto value = std::getenv(key);
    return value && *value ? value : fallback;
}

class Tick {
public:
    Tick()
    {
#ifdef __QNXNTO__
        channel_ = ChannelCreate(_NTO_CHF_PRIVATE);
        if (channel_ == -1) {
            fail("ChannelCreate");
        }
        connection_ = ConnectAttach(0, 0, channel_, _NTO_SIDE_CHANNEL, 0);
        if (connection_ == -1) {
            fail("ConnectAttach");
        }
        sigevent event{};
        SIGEV_PULSE_INIT(&event, connection_, -1, _PULSE_CODE_MINAVAIL, 0);
        if (timer_create(CLOCK_MONOTONIC, &event, &timer_) == -1) {
            fail("timer_create");
        }
        running_ = true;
        itimerspec spec{};
        spec.it_value.tv_nsec = 100'000'000;
        spec.it_interval = spec.it_value;
        if (timer_settime(timer_, 0, &spec, nullptr) == -1) {
            fail("timer_settime");
        }
#endif
        next_ = Clock::now() + period;
    }

    ~Tick() { close(); }
    Tick(const Tick&) = delete;
    Tick& operator=(const Tick&) = delete;

    Clock::time_point wait()
    {
        const auto scheduled = next_;
        next_ += period;
#ifdef __QNXNTO__
        struct _pulse pulse{};
        const std::uint64_t timeout = 200'000'000;
        if (TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_RECEIVE, nullptr, &timeout, nullptr) == -1
            || MsgReceivePulse(channel_, &pulse, sizeof(pulse), nullptr) == -1) {
            if (!interrupted) {
                throw std::system_error(errno, std::generic_category(), "control pulse");
            }
        }
#else
        std::this_thread::sleep_until(scheduled);
#endif
        return scheduled;
    }

private:
    void close()
    {
#ifdef __QNXNTO__
        if (running_) { timer_delete(timer_); }
        if (connection_ != -1) { ConnectDetach(connection_); }
        if (channel_ != -1) { ChannelDestroy(channel_); }
#endif
    }

#ifdef __QNXNTO__
    [[noreturn]] void fail(const char* name)
    {
        const int error = errno;
        close();
        throw std::system_error(error, std::generic_category(), name);
    }

    int channel_ = -1;
    int connection_ = -1;
    timer_t timer_{};
    bool running_ = false;
#endif
    Clock::time_point next_;
};

struct Options {
    bool hardware = false;
    bool armed = false;
    std::string hat;
    std::string scenario = "clear";
    std::string config;
    std::vector<std::string> arguments;
};

Options parse(int argc, char** argv)
{
    Options options;
    for (int i = 1; i < argc; ++i) {
        const std::string_view item = argv[i];
        if (item == "--hardware") {
            options.hardware = true;
        } else if (item == "--arm") {
            options.armed = true;
        } else if (item == "--hat" || item == "--scenario" || item == "--config") {
            if (++i == argc) {
                throw std::invalid_argument(std::string(item) + " requires a value");
            }
            (item == "--hat" ? options.hat : item == "--scenario" ? options.scenario
                                                                    : options.config) = argv[i];
        } else if (item == "--help") {
            return {};
        } else {
            options.arguments.emplace_back(item);
        }
    }
    return options;
}

void usage()
{
    std::cout << "picar-native [--hardware] [--hat v4|v5] [--arm] [--config PATH]\n"
              << "             [--scenario clear|obstacle|approaching|demo-obstacle|cliff|floor-dip|floor-drop|no-echo|tape-gap|bare-floor] COMMAND\n"
              << "  hello | doctor | grayscale | sonar | battery\n"
              << "  servo pan|tilt|steering DEGREES | stop | look\n"
              << "  drive DUTY SECONDS | follow SECONDS [DUTY] | track SECONDS DUTY SIDE | approach SECONDS [STEERING [DUTY]]\n"
              << "  survey-turn left|right SECONDS DUTY | jog left|right|forward | donut DUTY [SECONDS]\n"
              << "  circle DUTY [SECONDS]  (1-900 s, or send beat\\n on stdin at least once every 3 s)\n"
              << "  trajectory DUTY  (send left, straight, or right on stdin, one line at least every 3 s)\n"
              << "  explore left|ahead|right SECONDS DUTY\n"
              << "  guarded-forward  (30-second maximum, ultrasonic and cliff stops)\n"
              << "  vision CAMERA.ppm\n";
}

double number(const std::string& text, double low, double high)
{
    std::size_t parsed = 0;
    const auto value = std::stod(text, &parsed);
    if (parsed != text.size() || !std::isfinite(value) || value < low || value > high) {
        throw std::invalid_argument("number outside the accepted range: " + text);
    }
    return value;
}

void require_args(const Options& options, unsigned count)
{
    if (options.arguments.size() != count) {
        throw std::invalid_argument("wrong number of command arguments, see --help");
    }
}

Servo axis_for(const std::string& axis)
{
    if (axis == "pan") { return Servo::pan; }
    if (axis == "tilt") { return Servo::tilt; }
    if (axis == "steering") { return Servo::steering; }
    throw std::invalid_argument("axis must be pan, tilt, or steering");
}

void print_counts(const Counts& counts, std::ostream& out = std::cout)
{
    out << "[" << counts[0] << ", " << counts[1] << ", " << counts[2] << "]";
}

void print_range(std::string_view field, std::optional<double> range)
{
    std::cout << field << '=';
    if (range) {
        std::cout << *range;
    } else {
        std::cout << "unavailable";
    }
}

enum class Maneuver { drive, survey_turn, manual_drive, circle, trajectory, guarded_forward };

// Use the same clock as the supervisor's time.monotonic_ns() for fault ordering.
std::int64_t monotonic_ns()
{
#ifdef CLOCK_MONOTONIC
    timespec ts{};
    if (clock_gettime(CLOCK_MONOTONIC, &ts) == -1) {
        throw std::system_error(errno, std::generic_category(), "clock_gettime");
    }
    return ts.tv_sec * 1'000'000'000LL + ts.tv_nsec;
#else
    return std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now().time_since_epoch()).count();
#endif
}

const char* guard_result(Stop reason)
{
    switch (reason) {
    case Stop::none: return "deadline"; // The 30-second movement budget expired.
    case Stop::obstacle: return "obstacle";
    case Stop::no_echo: return "no_echo";
    case Stop::cliff: return "cliff";
    case Stop::stale: return "stale";
    case Stop::deadline: return "control_deadline";
    default: return "control_error";
    }
}

// The supervisor owns the write end of a pipe for the entire continuous drive.
class SupervisorLease {
public:
    explicit SupervisorLease(bool steered) : steered_(steered) {}

    const char* update(Clock::time_point now, double& heading)
    {
        if (now >= expires_) return "supervisor timeout";
        pollfd fd{STDIN_FILENO, POLLIN, 0};
        const int ready = poll(&fd, 1, 0);
        if (ready < 0) return errno == EINTR ? nullptr : "supervisor pipe error";
        if (ready == 0) return nullptr;
        if (fd.revents & (POLLHUP | POLLERR | POLLNVAL)) return "supervisor closed";
        char bytes[128];
        const auto count = read(STDIN_FILENO, bytes, sizeof(bytes));
        if (count == 0) return "supervisor closed";
        if (count < 0) return errno == EINTR ? nullptr : "supervisor pipe error";
        // A stalled or flooding writer must not bank a backlog of future renewals.
        if (static_cast<size_t>(count) == sizeof(bytes)) return "supervisor protocol error";
        for (ssize_t i = 0; i < count; ++i) {
            if (steered_ && position_ == 0) {
                switch (bytes[i]) {
                case 'l': message_ = "left\n"; break;
                case 'r': message_ = "right\n"; break;
                case 's': message_ = "straight\n"; break;
                default: return "supervisor protocol error";
                }
            }
            if (bytes[i] != message_[position_]) return "supervisor protocol error";
            if (++position_ == message_.size()) {
                position_ = 0;
                if (steered_) heading = message_.front() == 'l' ? -30 : message_.front() == 'r' ? 30 : 0;
                active_ = true;
                expires_ = now + 3s;
            }
        }
        return nullptr;
    }

    bool active() const { return active_; }

private:
    Clock::time_point expires_ = Clock::now() + 3s;
    bool steered_;
    std::string_view message_ = "beat\n";
    size_t position_ = 0;
    bool active_ = false;
};

void feedback(Car& car, const Settings& settings, std::optional<double> seconds, bool follow, double heading,
              double duty, TapeTracker* tracker = nullptr, Maneuver maneuver = Maneuver::drive,
              ExploreLeg* explore = nullptr)
{
    Tick tick;
    const auto limit = seconds ? Clock::now() + std::chrono::duration_cast<Clock::duration>(
                                     std::chrono::duration<double>(*seconds)) : Clock::time_point::max();
    const auto recovery_limit = tracker ? limit + (TapeTracker::max_ticks + 2) * period : limit;
    const auto active_limit = [&] { return tracker && tracker->searching() ? recovery_limit : limit; };
    Stop reason = Stop::none;
    const bool trajectory = maneuver == Maneuver::trajectory;
    const bool patrol = trajectory || maneuver == Maneuver::circle;
    SupervisorLease lease(trajectory);
    const char* supervisor_stop = nullptr;
    auto worst_wakeup = Clock::duration::zero();
    auto worst_work = Clock::duration::zero();
    unsigned updates = 0;
    unsigned clear_floor_ticks_needed = 0;
    unsigned floor_hold_ticks = 0;
    const bool guarded = maneuver == Maneuver::guarded_forward;
    const double stop_cm = trajectory ? 20.0 : (maneuver == Maneuver::drive || guarded ? 25.0 : 35.0);
    std::optional<std::int64_t> sample_ns;
    bool speed_disabled = false;
    std::array<double, 2> applied{};
    unsigned left_turns = 0, right_turns = 0;
    std::optional<double> applied_heading;
    std::optional<Sample> last_sample;
    std::optional<double> first_range;
    std::optional<double> end_cm, min_cm;
    std::optional<Clock::time_point> pivot_start, forward_start;
    struct TrackTick { Counts sensors; Decision decision; };
    const bool trace = tracker && std::string_view(environment("PICAR_TRACK_TRACE", "")) == "1";
    std::vector<TrackTick> history;
    if (trace) history.reserve(20 + TapeTracker::max_ticks + 2);
    while (!interrupted && Clock::now() + period < active_limit()) {
        const auto scheduled = tick.wait();
        const auto start = Clock::now();
        if (interrupted) {
            break;
        }
        worst_wakeup = std::max(worst_wakeup, start - scheduled);
        if (start >= active_limit()) {
            break;
        }
        if (start - scheduled >= period) {
            reason = Stop::deadline;
            break;
        }
        if (!seconds) {
            supervisor_stop = lease.update(start, heading);
            if (supervisor_stop) break;
            if (!lease.active()) continue;
        }
        if (guarded) sample_ns = monotonic_ns();
        const Sample sample{car.range_cm(), car.grayscale(), start};
        if (!last_sample) first_range = sample.range_cm;
        last_sample = sample;
        if (patrol) {
            end_cm = sample.range_cm;
            if (end_cm && std::isfinite(*end_cm) && *end_cm > 0) {
                if (!min_cm || *end_cm < *min_cm) min_cm = end_cm;
            } else {
                end_cm.reset();
            }
        }
        const auto decision = explore ? explore->update(sample, settings, Clock::now())
                              : tracker ? tracker->update(sample, settings, Clock::now())
                                      : decide(sample, settings, follow, stop_cm, Clock::now());
        if (trace) history.push_back({sample.grayscale, decision});
        reason = decision.stop;
        if (trajectory && reason == Stop::cliff && floor_hold_ticks < 10) {
            // The chassis can coast across a second sensor sample after braking.
            if (floor_hold_ticks == 0) {
                car.stop();
                applied = {};
                applied_heading.reset();
                std::clog << "event=floor_hold grayscale=";
                print_counts(sample.grayscale, std::clog);
                std::clog << " cliff_reference=";
                print_counts(settings.cliff, std::clog);
                std::clog << std::endl;
            }
            clear_floor_ticks_needed = 3;
            reason = Stop::none;
        } else if (reason == Stop::none && clear_floor_ticks_needed > 0) {
            if (--clear_floor_ticks_needed == 0) {
                std::clog << "event=floor_clear held_ticks=" << floor_hold_ticks << std::endl;
                floor_hold_ticks = 0;
            }
        }
        if (reason != Stop::none || interrupted || Clock::now() >= active_limit()) {
            break;
        }
        if (clear_floor_ticks_needed > 0) {
            ++floor_hold_ticks;
            if (Clock::now() - scheduled >= period) {
                reason = Stop::deadline;
                break;
            }
            continue;
        }
        const auto steering = (follow || explore) ? decision.steering : heading;
        car.servo(Servo::steering, steering);
        if (interrupted || Clock::now() >= active_limit() || Clock::now() - scheduled >= period) {
            reason = Stop::deadline;
            break;
        }
        if (maneuver == Maneuver::survey_turn || decision.motion == TapeMotion::pivot) {
            car.pivot(steering > 0 ? duty : -duty);
            if (explore && !pivot_start) pivot_start = Clock::now();
        } else if (decision.motion == TapeMotion::hold) {
            car.stop();
        } else {
            applied = car.drive(duty, steering);
            if (trajectory && steering != applied_heading && (applied[0] || applied[1])) {
                applied_heading = steering;
                std::clog << "event=trajectory_applied heading=" << (steering < 0 ? "left" : steering > 0 ? "right" : "straight")
                          << " updates=" << updates + 1 << " left_pct=" << std::abs(applied[0])
                          << " right_pct=" << std::abs(applied[1]) << std::endl;
            }
            if (guarded && updates == 0) {
                if (applied[0] == 0 && applied[1] == 0) {
                    speed_disabled = true;
                    break;
                }
                std::cout << "event=moving sample_ns=" << *sample_ns
                          << " range_cm=" << *sample.range_cm << std::endl;
            }
            if (explore && !forward_start && (applied[0] || applied[1])) forward_start = Clock::now();
        }
        left_turns += steering < 0;
        right_turns += steering > 0;
        const auto finished = Clock::now();
        worst_work = std::max(worst_work, finished - start);
        ++updates;
        if (finished - scheduled >= period) {
            reason = Stop::deadline;
            break;
        }
    }
    const auto motion_end = Clock::now();
    car.stop();
    if (guarded) {
        std::cout << "event=stopped reason=" << (interrupted ? "interrupted" : speed_disabled ? "speed_disabled" : guard_result(reason));
        if (sample_ns) std::cout << " sample_ns=" << *sample_ns;
        if (last_sample && last_sample->range_cm) std::cout << " range_cm=" << *last_sample->range_cm;
        std::cout << " updates=" << updates << std::endl;
        return;
    }
    for (const auto& tick : history) {
        const auto& d = tick.decision;
        std::cerr << "adc " << tick.sensors[0] << ' ' << tick.sensors[1] << ' ' << tick.sensors[2]
                  << ' ' << (d.stop != Stop::none ? describe(d.stop) : d.motion == TapeMotion::pivot ? "pivot"
                             : d.motion == TapeMotion::hold ? "hold" : "follow") << ' ' << d.steering << '\n';
    }
    if (reason == Stop::none && tracker && tracker->searching()) reason = Stop::search_exhausted;
    const auto wakeup_us = std::chrono::duration_cast<std::chrono::microseconds>(worst_wakeup).count();
    const auto work_us = std::chrono::duration_cast<std::chrono::microseconds>(worst_work).count();
    std::cout << "stop=" << (interrupted ? "interrupted" : supervisor_stop ? supervisor_stop : reason == Stop::none ? "time budget"
                                                                                 : describe(reason))
              << " updates=" << updates
              << " worst_wakeup_us=" << wakeup_us
              << " worst_sample_to_motor_us=" << work_us;
    if (follow || trajectory) std::cout << " left_ticks=" << left_turns << " right_ticks=" << right_turns;
    if (trajectory) std::cout << " straight_ticks=" << updates - left_turns - right_turns;
    if (maneuver == Maneuver::manual_drive || patrol) {
        std::cout << " left_pct=" << std::abs(applied[0]) << " right_pct=" << std::abs(applied[1]);
    }
    if (patrol) {
        if (reason == Stop::cliff && last_sample) {
            std::cout << " grayscale=";
            print_counts(last_sample->grayscale);
            std::cout << " cliff_reference=";
            print_counts(settings.cliff);
        }
        print_range(" end_cm", end_cm);
        print_range(" min_cm", min_cm);
    }
    if (explore) {
        const auto ms = [](Clock::duration d) { return std::chrono::duration_cast<std::chrono::milliseconds>(d).count(); };
        std::cout << " pivot_ms=" << (pivot_start ? ms(forward_start.value_or(motion_end) - *pivot_start) : 0)
                  << " forward_ms=" << (forward_start ? ms(motion_end - *forward_start) : 0);
        if (first_range) std::cout << " start_cm=" << *first_range;
        if (last_sample && last_sample->range_cm) std::cout << " end_cm=" << *last_sample->range_cm;
    }
    if (tracker) std::cout << " search_ticks=" << tracker->search_ticks
                           << " reacquired=" << tracker->reacquired << " last_side=" << tracker->last_side;
    if (tracker && last_sample) {
        std::cout << " last_grayscale=";
        print_counts(last_sample->grayscale);
    }
    std::cout << "\n";
}

void print_battery(Car& car)
{
    const unsigned counts = car.adc(4);
    const unsigned high = counts >> 8;
    const unsigned low = counts & 0xffu;
    const unsigned reg = 0x17 - 4;
    const double pin = static_cast<double>(counts) * 3.3 / 4095.0;
    const double volts = static_cast<double>(counts) * 9.9 / 4095.0;
    const int lights = volts > 7.6 ? 2 : volts >= 7.15 ? 1 : 0;
    std::cout << std::dec << "counts=" << counts << "\n"
              << "high=0x" << std::hex << std::nouppercase << std::setfill('0') << std::setw(2) << high
              << " low=0x" << std::setw(2) << low << "\n"
              << std::dec << std::setfill(' ')
              << "assembled=" << high << "*256+" << low << "=" << counts << "\n"
              << "register=0x" << std::hex << reg << std::dec << "\n"
              << "bytes=" << std::hex << std::setfill('0') << std::setw(2) << reg << " 00 00\n"
              << std::dec << std::setfill(' ') << std::fixed << std::setprecision(2)
              << "pin_v=" << pin << "\n"
              << "battery_v=" << volts << "\n"
              << "lights=" << lights << "\n";
}

int run(const Options& options)
{
    if (options.arguments.empty()) {
        usage();
        return 0;
    }
    const auto& command = options.arguments.front();
    if (command == "hello") {
        require_args(options, 1);
        std::cout << "PiCar-X native C++ on "
#ifdef __QNXNTO__
                  << "QNX"
#else
                  << "host"
#endif
                  << "\n";
        return 0;
    }
    if (command == "vision") {
        require_args(options, 2);
        const auto marker = find_blue_marker(options.arguments[1]);
        if (marker) {
            std::cout << "{\"visible\":true,\"bearing\":" << marker->bearing
                      << ",\"coverage\":" << marker->coverage << "}\n";
        } else {
            std::cout << "{\"visible\":false}\n";
        }
        return 0;
    }
    const bool motor = command == "drive" || command == "follow" || command == "track" || command == "approach" || command == "survey-turn"
                       || command == "explore" || command == "jog" || command == "donut" || command == "circle" || command == "stop"
                       || command == "guarded-forward" || command == "trajectory";
    const bool motion = motor && command != "stop";
    if (options.hardware && (motion || command == "servo" || command == "look") && !options.armed) {
        throw std::invalid_argument("hardware motion requires local --arm");
    }
    if ((options.hardware && motor && options.hat.empty())
        || (!options.hat.empty() && options.hat != "v4" && options.hat != "v5")) {
        throw std::invalid_argument("select the actual HAT revision with --hat v4 or --hat v5");
    }
    const auto revision = options.hat == "v5" ? Revision::v5 : Revision::v4;
    std::unique_ptr<Io> io;
    if (options.hardware) {
#ifdef __QNXNTO__
        io = qnx_io(environment("PICAR_I2C", "/dev/i2c1"), environment("PICAR_GPIO", "/dev/gpio/msg"));
#else
        throw std::invalid_argument("--hardware requires the QNX target binary");
#endif
    } else {
        io = simulated_io(options.scenario);
    }
    const auto address = environment("PICAR_HAT_ADDRESS", "0x14");
    std::size_t used = 0;
    const auto selected = std::stoul(address, &used, 0);
    if (address[used] || selected < 0x14 || selected > 0x16) {
        throw std::invalid_argument("invalid PICAR_HAT_ADDRESS");
    }
    const auto config = options.config.empty() ? environment("PICAR_CONFIG", "") : options.config;
    const auto settings = config.empty() ? Settings{} : read_settings(config);
    Car car(*io, revision, settings, static_cast<unsigned>(selected));
    std::cout << std::fixed << std::setprecision(2);
    if (command == "doctor" || command == "battery" || command == "grayscale" || command == "sonar") {
        require_args(options, 1);
        if (command == "doctor") {
            std::cout << "transport=" << (options.hardware ? "qnx" : "simulated") << "\n";
        }
        if (command == "battery") {
            print_battery(car);
        } else if (command == "doctor") {
            std::cout << "battery_v=" << car.battery() << "\n";
        }
        if (command == "doctor" || command == "grayscale") {
            const auto readings = car.grayscale();
            std::cout << "grayscale=";
            print_counts(readings);
            std::cout << "\n";
        }
        if (command == "doctor" || command == "sonar") {
            print_range("range_cm", car.range_cm());
            std::cout << '\n';
        }
    } else if (command == "servo") {
        require_args(options, 3);
        car.servo(axis_for(options.arguments[1]), number(options.arguments[2], -90, 90));
        std::cout << "servo " << options.arguments[1] << " positioned\n";
    } else if (command == "look") {
        require_args(options, 1);
        for (const int angle : {-15, 15, 0}) {
            if (interrupted) {
                break;
            }
            car.servo(Servo::pan, angle);
            std::cout << "pan=" << angle << "\n";
            std::this_thread::sleep_for(250ms);
        }
    } else if (command == "drive") {
        require_args(options, 3);
        const auto duty = number(options.arguments[1], -30, 30);
        const auto seconds = number(options.arguments[2], 0.05, 0.75);
        car.servo(Servo::steering, 0);
        const auto applied = car.drive(duty, 0);
        const auto limit = Clock::now() + std::chrono::duration<double>(seconds);
        while (!interrupted && Clock::now() < limit) {
            std::this_thread::sleep_for(5ms);
        }
        car.stop();
        std::cout << "requested=" << duty << "% left=" << applied[0] << "% right="
                  << applied[1] << "%; drive pulse complete, zero duty requested\n";
    } else if (command == "guarded-forward") {
        require_args(options, 1);
#ifdef SIGPIPE
        std::signal(SIGPIPE, SIG_IGN); // A disconnected event reader must not kill the motor owner.
#endif
        car.drive(0, 0); // Establish zero duty even when the first sample blocks motion.
        feedback(car, settings, 30, false, 0, 30, nullptr, Maneuver::guarded_forward);
    } else if (command == "stop") {
        require_args(options, 1);
        car.drive(0, 0);
        car.stop();
        std::cout << "zero duty requested\n";
    } else if (command == "explore") {
        require_args(options, 4);
        const auto& side = options.arguments[1];
        if (side != "left" && side != "ahead" && side != "right")
            throw std::invalid_argument("explore needs left, ahead, or right");
        ExploreLeg leg(side == "left" ? -25 : side == "right" ? 25 : 0);
        feedback(car, settings, number(options.arguments[2], .25, 4), false, 0,
                 number(options.arguments[3], 1, 60), nullptr, Maneuver::drive, &leg);
    } else if (command == "jog") {
        require_args(options, 2);
        const auto& direction = options.arguments[1];
        if (direction != "left" && direction != "right" && direction != "forward") {
            throw std::invalid_argument("jog needs left, right, or forward");
        }
        const double heading = direction == "left" ? -20 : direction == "right" ? 20 : 0;
        feedback(car, settings, 1.4, false, heading, 85, nullptr, Maneuver::manual_drive);
    } else if (command == "trajectory") {
        require_args(options, 2);
        const double duty = number(options.arguments[1], 1, 100);
        car.drive(0, 0);
        feedback(car, settings, std::nullopt, false, 0, duty, nullptr, Maneuver::trajectory);
    } else if (command == "donut" || command == "circle") {
        std::optional<double> seconds;
        if (options.arguments.size() == 3) {
            seconds = number(options.arguments[2], 1, command == "circle" ? 900 : 12);
        } else {
            require_args(options, 2);
            if (command == "donut") seconds = 2.0;
        }
        const double duty = number(options.arguments[1], 1, 100);
        if (command == "circle") car.drive(0, 0); // Start parked before the first heartbeat and sensor tick.
        // At full right lock drive() powers both wheels forward, with less duty on the inside wheel.
        feedback(car, settings, seconds, false, 30, duty, nullptr,
                 command == "circle" ? Maneuver::circle : Maneuver::manual_drive);
    } else if (command == "survey-turn") {
        require_args(options, 4);
        const auto& side = options.arguments[1];
        if (side != "left" && side != "right") throw std::invalid_argument("survey-turn needs left or right");
        feedback(car, settings, number(options.arguments[2], .25, .65), false, side == "right" ? 25 : -25,
                 number(options.arguments[3], 1, 60), nullptr, Maneuver::survey_turn);
    } else if (command == "track") {
        require_args(options, 4);
        const auto& side = options.arguments[3];
        if (side != "0" && side != "-1" && side != "1") throw std::invalid_argument("track side must be -1, 0 or 1");
        TapeTracker tracker(std::stoi(side));
        feedback(car, settings, number(options.arguments[1], .25, 2), true, 0,
                 number(options.arguments[2], 1, 60), &tracker);
    } else if (command == "follow" || command == "approach") {
        double heading = 0;
        double duty = 20;
        const bool follow_duty = command == "follow" && options.arguments.size() == 3;
        const bool approach_duty = command == "approach" && options.arguments.size() == 4;
        if (follow_duty) {
            duty = number(options.arguments[2], 1, 60);
        } else if (command == "approach" && (options.arguments.size() == 3 || approach_duty)) {
            heading = number(options.arguments[2], -20, 20);
            if (approach_duty) {
                duty = number(options.arguments[3], 1, 60);
            }
        } else {
            require_args(options, 2);
        }
        const double max_seconds = approach_duty ? .75 : follow_duty ? 2 : 5;
        feedback(car, settings, number(options.arguments[1], 0.25, max_seconds),
                 command == "follow", heading, duty);
    } else {
        throw std::invalid_argument("unknown command " + command);
    }
    return interrupted ? 130 : 0;
}
} // namespace

int main(int argc, char** argv)
{
    std::signal(SIGINT, interrupt);
    std::signal(SIGTERM, interrupt);
    try {
        return run(parse(argc, argv));
    } catch (const std::exception& error) {
        std::cerr << "picar-native: " << error.what() << "\n";
        return EXIT_FAILURE;
    }
}
