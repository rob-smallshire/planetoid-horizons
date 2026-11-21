// Source solids (the convex core and one convex "cone" per pyramid) and the
// registry of their exact, oriented supporting planes.
#pragma once

#include "kernel.hpp"
#include "report.hpp"
#include "scene.hpp"

#include <map>
#include <optional>
#include <vector>

namespace ph {

enum class SourceKind { Core, Lateral, Wall };

const char* to_string(SourceKind k);

// One face of one source solid.
struct SourceFace {
  SourceKind kind;
  int pyramid;  // -1 for the core
  int index;    // core facet index, or lateral/wall index k in 0..3
};

// Oriented plane in canonical form: coefficients (a, b, c, d) of
// a x + b y + c z + d = 0, with (a, b, c) the outward normal, scaled so that
// the first non-zero of a, b, c has absolute value 1. Two oriented planes are
// equal iff their canonical keys are equal -- an exact test.
using PlaneKey = std::array<EFT, 4>;

struct PlaneKeyLess {
  bool operator()(const PlaneKey& a, const PlaneKey& b) const {
    for (int i = 0; i < 4; ++i) {
      if (a[i] < b[i]) return true;
      if (b[i] < a[i]) return false;
    }
    return false;
  }
};

// Returns nullopt for a degenerate (collinear) triangle.
std::optional<PlaneKey> canonical_plane(const EPoint& a, const EPoint& b, const EPoint& c);

struct PlaneClass {
  PlaneKey key;
  std::vector<SourceFace> sources;  // usually exactly one
  bool only_walls() const;
};

class PlaneRegistry {
 public:
  int add(const PlaneKey& key, SourceFace src);
  std::optional<int> find(const PlaneKey& key) const;
  const std::vector<PlaneClass>& classes() const { return classes_; }

 private:
  std::vector<PlaneClass> classes_;
  std::map<PlaneKey, int, PlaneKeyLess> index_;
};

struct Solids {
  Mesh core;
  std::vector<Mesh> cones;  // one per pyramid, in scene order
  PlaneRegistry planes;
};

// Builds the solids, registers every source plane and checks (exactly) the
// preconditions of the construction. Throws if a precondition fails.
Solids build_solids(const Scene& scene, Report& report);

}  // namespace ph
