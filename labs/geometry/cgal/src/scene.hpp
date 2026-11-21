// Scene input (see docs/geometry/formats.md).
#pragma once

#include "kernel.hpp"

#include <nlohmann/json.hpp>

#include <string>
#include <vector>

namespace ph {

struct PyramidSpec {
  int id = 0;
  int generation = 1;
  int support = -1;  // -1: the core; otherwise index of a primary pyramid
  Point apex;
  std::array<Point, 4> corners;  // counter-clockwise seen from outside
  Point inner;                   // strictly inside the support
  nlohmann::json raw;            // the scene entry, passed through to output
};

struct Scene {
  std::string name;
  double reference_radius = 1.0;
  std::vector<Point> core_points;
  std::vector<PyramidSpec> pyramids;
  nlohmann::json raw;
};

Scene load_scene(const std::string& scene_filepath);

}  // namespace ph
