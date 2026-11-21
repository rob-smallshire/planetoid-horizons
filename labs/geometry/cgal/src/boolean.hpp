#pragma once

#include "report.hpp"
#include "solids.hpp"

namespace ph {

// Exact union of the core and all cones by sequential corefinement.
Mesh union_solids(const Solids& solids, Report& report);

}  // namespace ph
