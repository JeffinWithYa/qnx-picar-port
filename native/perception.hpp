// SPDX-License-Identifier: MIT
#pragma once

#include <optional>
#include <string>

namespace picar {
struct Marker {
    double bearing;
    double coverage;
};

std::optional<Marker> find_blue_marker(const std::string& path);
} // namespace picar
