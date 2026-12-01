// SPDX-License-Identifier: MIT
#include "perception.hpp"

#include <array>
#include <fstream>
#include <stdexcept>

namespace picar {
std::optional<Marker> find_blue_marker(const std::string& path)
{
    std::ifstream frame(path, std::ios::binary);
    std::string kind;
    unsigned width = 0, height = 0, depth = 0;
    if (!(frame >> kind >> width >> height >> depth) || kind != "P6" || depth != 255
        || width < 2 || width > 4096 || height == 0 || height > 4096 || frame.get() != '\n') {
        throw std::invalid_argument("expected P6 RGB output from picar-snapshot");
    }
    unsigned hits = 0;
    double column_sum = 0;
    std::array<unsigned char, 3> pixel{};
    for (unsigned y = 0; y < height; ++y) {
        for (unsigned x = 0; x < width; ++x) {
            if (!frame.read(reinterpret_cast<char*>(pixel.data()), pixel.size())) {
                throw std::invalid_argument("truncated P6 frame");
            }
            const auto [red, green, blue] = pixel;
            if (blue > 110 && blue >= red + 45 && blue >= green + 45) {
                column_sum += x;
                ++hits;
            }
        }
    }
    const double coverage = static_cast<double>(hits) / (width * height);
    if (coverage < 0.002 || coverage > 0.35) {
        return std::nullopt;
    }
    return Marker{2 * column_sum / (hits * (width - 1.0)) - 1, coverage};
}
} // namespace picar
