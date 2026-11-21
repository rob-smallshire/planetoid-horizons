#pragma once

#include "brep.hpp"
#include "report.hpp"
#include "solids.hpp"

namespace ph {

// Exact postconditions on the union mesh and the extracted B-rep, including
// the proof that the solid is star-shaped about the origin (see
// docs/geometry/construction.md, "Certifying star-shapedness").
// With thorough = false the two expensive checks (self-intersection and the
// ray-crossing certificate) are skipped; the report records this, so a fast
// build never passes for a fully validated one.
void validate(const Mesh& mesh, const Brep& brep, const PlaneRegistry& planes, Report& report, bool thorough = true);

// Exact convexity of each edge: true for a convex ridge, false for a valley.
std::vector<bool> edge_convexity(const Brep& brep, const PlaneRegistry& planes);

// Floating-point quality metrics (feature sizes, angles, complexity).
void quality_metrics(const Brep& brep, const PlaneRegistry& planes, const std::vector<bool>& convex,
                     double reference_radius, Report& report);

}  // namespace ph
