// SPDX-License-Identifier: MIT
#include "control.hpp"

#include <stdexcept>
#include <utility>

namespace picar {
namespace {
class SimIo final : public Io {
public:
    explicit SimIo(std::string scenario) : scenario_(std::move(scenario)) {}

    void write(unsigned, const std::uint8_t* bytes, unsigned size) override
    {
        if (size == 3 && bytes[0] >= 0x13 && bytes[0] <= 0x17) {
            constexpr std::array<unsigned, 5> readings{2550, 780, 2570, 0, 3200};
            selected_ = readings[0x17 - bytes[0]];
            if (scenario_ == "cliff" && bytes[0] == 0x17) {
                selected_ = 380;
            }
            high_ = true;
        }
    }

    std::uint8_t read_byte(unsigned) override
    {
        const auto value = high_ ? selected_ >> 8 : selected_ & 0xff;
        high_ = !high_;
        return static_cast<std::uint8_t>(value);
    }

    void output(unsigned, bool) override {}

    std::optional<double> range_cm() override
    {
        if (scenario_ == "no-echo") {
            return std::nullopt;
        }
        if (scenario_ == "obstacle" && ++samples_ >= 4) {
            return 20.0;
        }
        return 85.0;
    }

private:
    std::string scenario_;
    unsigned selected_ = 0;
    unsigned samples_ = 0;
    bool high_ = true;
};
} // namespace

std::unique_ptr<Io> simulated_io(std::string scenario)
{
    if (scenario != "clear" && scenario != "obstacle" && scenario != "cliff"
        && scenario != "no-echo") {
        throw std::invalid_argument("scenario must be clear, obstacle, cliff, or no-echo");
    }
    return std::make_unique<SimIo>(std::move(scenario));
}
} // namespace picar
