// SPDX-License-Identifier: MIT
#include "control.hpp"

#include <algorithm>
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
            const unsigned channel = 0x17 - bytes[0];
            if (channel < 3 && (scenario_ == "tape-gap" || scenario_ == "bare-floor")) {
                // A right edge, bare floor, then two center hits.
                // The bare-floor case never returns tape.
                const bool edge = samples_ == 1 && channel == 2;
                const bool centered = samples_ >= 12 && channel == 1;
                selected_ = scenario_ == "tape-gap" && (edge || centered) ? 780 : 2500;
            }
            if (scenario_ == "cliff" && bytes[0] == 0x17) {
                selected_ = 380;
            }
            if (scenario_ == "floor-dip" && channel < 3 && (samples_ == 4 || samples_ == 5)) {
                // Two consecutive measurements captured as the exhibit car braked.
                constexpr Counts first{51, 191, 429}, second{42, 58, 424};
                selected_ = (samples_ == 4 ? first : second)[channel];
            }
            if (scenario_ == "floor-drop" && samples_ == 4 && channel == 0) {
                selected_ = 40;
            }
            if (scenario_ == "floor-drop" && samples_ >= 7 && channel == 2) {
                selected_ = 38;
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
        ++samples_;
        if (scenario_ == "approaching") {
            constexpr std::array<double, 4> ranges{35, 25, 20.01, 20};
            return ranges[std::min(samples_, 4u) - 1];
        }
        if ((scenario_ == "obstacle" && samples_ >= 4) ||
            (scenario_ == "demo-obstacle" && samples_ >= 50)) {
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
    if (scenario != "clear" && scenario != "obstacle" && scenario != "approaching" && scenario != "demo-obstacle" && scenario != "cliff"
        && scenario != "floor-dip" && scenario != "floor-drop"
        && scenario != "tape-gap" && scenario != "bare-floor"
        && scenario != "no-echo") {
        throw std::invalid_argument("unknown scenario; see --help");
    }
    return std::make_unique<SimIo>(std::move(scenario));
}
} // namespace picar
