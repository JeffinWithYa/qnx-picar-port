// SPDX-License-Identifier: MIT
#include "control.hpp"

#include <array>
#include <cerrno>
#include <fcntl.h>
#include <sys/iomgr.h>
#include <sys/iomsg.h>
#include <sys/neutrino.h>
#include <system_error>
#include <thread>
#include <unistd.h>

extern "C" {
int picar_i2c_speed(int fd, unsigned hz);
int picar_i2c_send(int fd, unsigned address, const std::uint8_t* bytes, unsigned size);
int picar_i2c_recv(int fd, unsigned address, std::uint8_t* bytes, unsigned size);
}

namespace picar {
namespace {
using namespace std::chrono_literals;
constexpr unsigned sonar_trigger = 27;
constexpr unsigned sonar_echo = 22;
constexpr unsigned gpio_manager_id = _IOMGR_PRIVATE_BASE + 35;

// Message ABI exposed by rpi_gpio at /dev/gpio/msg.
// https://github.com/qnx/Raspberry-Pi-Hardware-Component-Samples/blob/main/common/system/gpio/sys/rpi_gpio.h
enum GpioOperation { select_function = 0, write_level = 2, read_level = 3, set_pull = 7 };
struct GpioMessage {
    _io_msg header;
    unsigned pin;
    unsigned value;
};

void check(int error, const char* operation)
{
    if (error) {
        throw std::system_error(error, std::generic_category(), operation);
    }
}

void bound_message()
{
    const std::uint64_t timeout = 20'000'000;
    if (TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY,
                     nullptr, &timeout, nullptr) == -1) {
        check(errno, "TimerTimeout");
    }
}

class File {
public:
    explicit File(const char* path) : fd_(::open(path, O_RDWR))
    {
        if (fd_ == -1) {
            check(errno, path);
        }
    }
    ~File() { ::close(fd_); }
    File(const File&) = delete;
    File& operator=(const File&) = delete;
    int get() const { return fd_; }

private:
    int fd_;
};

class QnxIo final : public Io {
public:
    QnxIo(const char* i2c, const char* gpio) : i2c_(i2c), gpio_(gpio)
    {
        bound_message();
        check(picar_i2c_speed(i2c_.get(), 100'000), "DCMD_I2C_SET_BUS_SPEED");
    }

    void write(unsigned address, const std::uint8_t* bytes, unsigned size) override
    {
        bound_message();
        check(picar_i2c_send(i2c_.get(), address, bytes, size), "DCMD_I2C_SEND");
    }

    std::uint8_t read_byte(unsigned address) override
    {
        std::uint8_t value = 0;
        bound_message();
        check(picar_i2c_recv(i2c_.get(), address, &value, 1), "DCMD_I2C_RECV");
        return value;
    }

    void output(unsigned pin, bool high) override
    {
        if (!outputs_[pin]) {
            gpio(select_function, pin, 1);
            outputs_[pin] = true;
        }
        gpio(write_level, pin, high);
    }

    std::optional<double> range_cm() override
    {
        if (!echo_ready_) {
            output(sonar_trigger, false);
            gpio(select_function, sonar_echo, 0);
            gpio(set_pull, sonar_echo, 1);
            echo_ready_ = true;
        }
        std::this_thread::sleep_until(next_ping_);
        if (!wait_level(false)) {
            return std::nullopt;
        }
        output(sonar_trigger, true);
        const auto trigger_end = Clock::now() + 10us;
        while (Clock::now() < trigger_end) {
            // The trigger pulse is shorter than a typical scheduler wake-up.
        }
        output(sonar_trigger, false);
        const auto rising = wait_level(true);
        const auto falling = rising ? wait_level(false) : std::nullopt;
        next_ping_ = Clock::now() + 60ms;
        if (!rising || !falling) {
            return std::nullopt;
        }
        return std::chrono::duration<double>(*falling - *rising).count() * 17'150;
    }

private:
    unsigned gpio(GpioOperation operation, unsigned pin, unsigned value = 0)
    {
        GpioMessage message{};
        message.header.type = _IO_MSG;
        message.header.subtype = operation;
        message.header.mgrid = gpio_manager_id;
        message.pin = pin;
        message.value = value;
        bound_message();
        GpioMessage* reply = operation == read_level ? &message : nullptr;
        if (MsgSend(gpio_.get(), &message, sizeof(message),
                    reply, reply ? sizeof(message) : 0) == -1) {
            check(errno, "GPIO MsgSend");
        }
        return message.value;
    }

    std::optional<Clock::time_point> wait_level(bool high)
    {
        const auto end = Clock::now() + 20ms;
        while (Clock::now() < end) {
            if (static_cast<bool>(gpio(read_level, sonar_echo, 1)) == high) {
                const auto sample = Clock::now();
                return sample <= end ? std::optional{sample} : std::nullopt;
            }
        }
        return std::nullopt;
    }

    File i2c_;
    File gpio_;
    std::array<bool, 28> outputs_{};
    bool echo_ready_ = false;
    Clock::time_point next_ping_{};
};
} // namespace

std::unique_ptr<Io> qnx_io(const char* i2c, const char* gpio)
{
    return std::make_unique<QnxIo>(i2c, gpio);
}
} // namespace picar
