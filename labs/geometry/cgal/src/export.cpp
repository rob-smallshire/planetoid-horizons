#include "export.hpp"

#include <cmath>
#include <sstream>

namespace ph {

namespace {

nlohmann::json source_json(const SourceFace& s) {
  return {{"kind", to_string(s.kind)}, {"pyramid", s.pyramid}, {"index", s.index}};
}

std::string rational(const EFT& x) {
  std::ostringstream os;
  os << x;
  return os.str();
}

}  // namespace

nlohmann::json export_brep(const Scene& scene, const PlaneRegistry& planes, const Brep& b,
                           const std::vector<bool>& convex, const Report& report, const ExportOptions& opts) {
  using nlohmann::json;
  json out;
  out["format"] = "planetoid-horizons/brep";
  out["version"] = 1;
  out["name"] = scene.name;
  out["scene"] = {
      {"name", scene.name},
      {"description", scene.raw.value("description", "")},
      {"seed", scene.raw.value("seed", json())},
      {"params", scene.raw.value("params", json::object())},
      {"reference_radius", scene.reference_radius},
      {"core_points", scene.raw.at("core").at("points")},
      {"core_point_owners", scene.raw.at("core").value("owners", json())},
  };
  json pyramids = json::array();
  for (const auto& p : scene.pyramids) pyramids.push_back(p.raw);
  out["pyramids"] = pyramids;

  // Only planes that carry at least one face are written; renumber.
  const auto& cls = planes.classes();
  std::vector<int> plane_out(cls.size(), -1);
  json planes_json = json::array();
  for (const auto& f : b.faces) {
    if (plane_out[f.plane] >= 0) continue;
    plane_out[f.plane] = static_cast<int>(planes_json.size());
    const auto& k = cls[f.plane].key;
    double n[3] = {CGAL::to_double(k[0]), CGAL::to_double(k[1]), CGAL::to_double(k[2])};
    double len = std::sqrt(n[0] * n[0] + n[1] * n[1] + n[2] * n[2]);
    json srcs = json::array();
    for (const auto& s : cls[f.plane].sources) srcs.push_back(source_json(s));
    json pj = {{"normal", {n[0] / len, n[1] / len, n[2] / len}},
               {"offset", -CGAL::to_double(k[3]) / len},
               {"sources", srcs}};
    if (opts.exact_coordinates) pj["exact"] = {rational(k[0]), rational(k[1]), rational(k[2]), rational(k[3])};
    planes_json.push_back(pj);
  }
  out["planes"] = planes_json;

  json verts = json::array();
  for (const auto& v : b.vertices) {
    auto d = to_double3(v);
    verts.push_back({d[0], d[1], d[2]});
  }
  out["vertices"] = verts;
  if (opts.exact_coordinates) {
    json ev = json::array();
    for (const auto& v : b.vertices) ev.push_back({rational(v.x()), rational(v.y()), rational(v.z())});
    out["vertices_exact"] = ev;
  }

  json faces = json::array();
  for (const auto& f : b.faces) {
    json loop_edges = json::array();
    for (const auto& le : f.loop_edges) {
      json l = json::array();
      for (auto [e, fwd] : le) l.push_back(fwd ? e : ~e);  // ~e: traversed v1 -> v0
      loop_edges.push_back(l);
    }
    faces.push_back({{"plane", plane_out[f.plane]},
                     {"source", source_json(cls[f.plane].sources.front())},
                     {"loops", f.loops},
                     {"loop_edges", loop_edges},
                     {"union_triangles", f.union_triangles}});
  }
  out["faces"] = faces;

  json edges = json::array();
  for (std::size_t i = 0; i < b.edges.size(); ++i) {
    const auto& e = b.edges[i];
    edges.push_back({{"v", {e.v0, e.v1}},
                     {"faces", {e.left, e.right}},
                     {"convex", static_cast<bool>(convex[i])},
                     {"interior_points", e.interior_points}});
  }
  out["edges"] = edges;

  json idx = json::array(), tf = json::array();
  for (const auto& t : b.triangles) {
    idx.push_back(t.v[0]);
    idx.push_back(t.v[1]);
    idx.push_back(t.v[2]);
    tf.push_back(t.face);
  }
  out["triangles"] = {{"indices", idx}, {"face", tf}};

  out["validation"] = {{"ok", report.ok}, {"checks", report.checks}};
  out["metrics"] = report.metrics;
  out["timings_s"] = report.timings;
  return out;
}

}  // namespace ph
