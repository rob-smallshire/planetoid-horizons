#include "scene.hpp"

#include <fstream>
#include <stdexcept>

namespace ph {

namespace {

Point point_from(const nlohmann::json& j) {
  if (!j.is_array() || j.size() != 3) throw std::runtime_error("expected [x, y, z]");
  // Doubles convert exactly to the rational kernel.
  return Point(j[0].get<double>(), j[1].get<double>(), j[2].get<double>());
}

}  // namespace

Scene load_scene(const std::string& scene_filepath) {
  std::ifstream in(scene_filepath);
  if (!in) throw std::runtime_error("cannot open scene file " + scene_filepath);
  nlohmann::json j = nlohmann::json::parse(in);
  if (j.value("format", "") != "planetoid-horizons/scene")
    throw std::runtime_error("not a planetoid-horizons scene file");
  if (j.value("version", 0) != 1) throw std::runtime_error("unsupported scene version");

  Scene s;
  s.raw = j;
  s.name = j.value("name", "unnamed");
  s.reference_radius = j.value("reference_radius", 1.0);
  for (const auto& p : j.at("core").at("points")) s.core_points.push_back(point_from(p));
  for (const auto& pj : j.at("pyramids")) {
    PyramidSpec p;
    p.raw = pj;
    p.id = pj.at("id").get<int>();
    p.generation = pj.at("generation").get<int>();
    p.support = pj.value("support", -1);
    p.apex = point_from(pj.at("apex"));
    const auto& cs = pj.at("corners");
    if (cs.size() != 4) throw std::runtime_error("pyramid needs exactly 4 corners");
    for (int k = 0; k < 4; ++k) p.corners[k] = point_from(cs[k]);
    p.inner = point_from(pj.at("inner"));
    if (p.id != static_cast<int>(s.pyramids.size()))
      throw std::runtime_error("pyramid ids must be 0, 1, 2, ... in order");
    s.pyramids.push_back(std::move(p));
  }
  return s;
}

}  // namespace ph
