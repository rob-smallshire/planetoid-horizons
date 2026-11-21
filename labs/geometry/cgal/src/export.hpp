#pragma once

#include "brep.hpp"
#include "report.hpp"
#include "scene.hpp"
#include "solids.hpp"

#include <nlohmann/json.hpp>

namespace ph {

struct ExportOptions {
  bool exact_coordinates = false;  // also write vertices as exact rationals
};

// The B-rep file format is documented in docs/geometry/formats.md.
nlohmann::json export_brep(const Scene& scene, const PlaneRegistry& planes, const Brep& brep,
                           const std::vector<bool>& convex, const Report& report, const ExportOptions& opts);

}  // namespace ph
