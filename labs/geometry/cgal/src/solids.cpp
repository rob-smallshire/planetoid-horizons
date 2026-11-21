#include "solids.hpp"

#include <CGAL/convex_hull_3.h>

#include <sstream>
#include <stdexcept>

namespace ph {

const char* to_string(SourceKind k) {
  switch (k) {
    case SourceKind::Core: return "core";
    case SourceKind::Lateral: return "lateral";
    case SourceKind::Wall: return "wall";
  }
  return "?";
}

std::optional<PlaneKey> canonical_plane(const EPoint& a, const EPoint& b, const EPoint& c) {
  EVector n = CGAL::cross_product(b - a, c - a);
  if (n == CGAL::NULL_VECTOR) return std::nullopt;
  EFT d = -(n * (a - CGAL::ORIGIN));
  PlaneKey key{n.x(), n.y(), n.z(), d};
  EFT scale = 0;
  for (int i = 0; i < 3; ++i) {
    if (!CGAL::is_zero(key[i])) {
      scale = CGAL::abs(key[i]);
      break;
    }
  }
  for (auto& x : key) x /= scale;
  return key;
}

bool PlaneClass::only_walls() const {
  for (const auto& s : sources)
    if (s.kind != SourceKind::Wall) return false;
  return true;
}

int PlaneRegistry::add(const PlaneKey& key, SourceFace src) {
  auto it = index_.find(key);
  if (it != index_.end()) {
    classes_[it->second].sources.push_back(src);
    return it->second;
  }
  int id = static_cast<int>(classes_.size());
  classes_.push_back({key, {src}});
  index_.emplace(key, id);
  return id;
}

std::optional<int> PlaneRegistry::find(const PlaneKey& key) const {
  auto it = index_.find(key);
  if (it == index_.end()) return std::nullopt;
  return it->second;
}

namespace {

// True iff every vertex of the convex closed mesh m not on face f lies
// strictly on the inner side of f's plane, for every f: i.e. m is a strictly
// convex polyhedron with outward-oriented faces.
bool strictly_convex_outward(const Mesh& m) {
  for (auto f : m.faces()) {
    std::vector<Point> tri;
    std::vector<Mesh::Vertex_index> tv;
    for (auto v : CGAL::vertices_around_face(m.halfedge(f), m)) {
      tri.push_back(m.point(v));
      tv.push_back(v);
    }
    for (auto v : m.vertices()) {
      if (v == tv[0] || v == tv[1] || v == tv[2]) continue;
      if (side(tri[0], tri[1], tri[2], m.point(v)) != CGAL::NEGATIVE) return false;
    }
  }
  return true;
}

// A convex outward-oriented triangle mesh with its facets' exact points
// cached, for repeated point classification.
struct ConvexFacets {
  std::vector<std::array<Point, 3>> tris;
  explicit ConvexFacets(const Mesh& m) {
    for (auto f : m.faces()) {
      std::array<Point, 3> t;
      int i = 0;
      for (auto v : CGAL::vertices_around_face(m.halfedge(f), m)) t[i++] = m.point(v);
      tris.push_back(t);
    }
  }
  // NEGATIVE strictly inside, ZERO on the boundary, POSITIVE outside.
  CGAL::Sign side_of(const Point& p) const {
    CGAL::Sign worst = CGAL::NEGATIVE;
    for (const auto& t : tris) {
      CGAL::Sign s = side(t[0], t[1], t[2], p);
      if (s == CGAL::POSITIVE) return CGAL::POSITIVE;
      if (s == CGAL::ZERO) worst = CGAL::ZERO;
    }
    return worst;
  }
};

Mesh build_cone(const PyramidSpec& p) {
  // hull(inner, apex, c0..c3): four lateral faces (apex, c_k, c_k+1) and four
  // buried walls (inner, c_k+1, c_k), all wound counter-clockwise from outside.
  Mesh m;
  auto q = m.add_vertex(p.inner);
  auto a = m.add_vertex(p.apex);
  std::array<Mesh::Vertex_index, 4> c;
  for (int k = 0; k < 4; ++k) c[k] = m.add_vertex(p.corners[k]);
  for (int k = 0; k < 4; ++k) {
    if (m.add_face(a, c[k], c[(k + 1) % 4]) == Mesh::null_face())
      throw std::runtime_error("cannot build lateral face");
  }
  for (int k = 0; k < 4; ++k) {
    if (m.add_face(q, c[(k + 1) % 4], c[k]) == Mesh::null_face())
      throw std::runtime_error("cannot build wall face");
  }
  return m;
}

std::string pyr(int i) { return "pyramid " + std::to_string(i); }

}  // namespace

Solids build_solids(const Scene& scene, Report& report) {
  Solids out;
  const EPoint origin = CGAL::ORIGIN;
  const Point korigin = CGAL::ORIGIN;

  // --- core -----------------------------------------------------------------
  CGAL::convex_hull_3(scene.core_points.begin(), scene.core_points.end(), out.core);
  if (!report.check("core.is_polyhedron", CGAL::is_closed(out.core) && out.core.number_of_faces() >= 4,
                    std::to_string(out.core.number_of_faces()) + " hull facets"))
    throw std::runtime_error("core hull is degenerate");
  const ConvexFacets core_facets(out.core);
  std::vector<ConvexFacets> cone_facets;  // primaries only are used as supports
  report.check("core.origin_strictly_inside", core_facets.side_of(korigin) == CGAL::NEGATIVE);
  int fi = 0;
  for (auto f : out.core.faces()) {
    std::vector<EPoint> t;
    for (auto v : CGAL::vertices_around_face(out.core.halfedge(f), out.core)) t.push_back(exact_point(out.core.point(v)));
    out.planes.add(*canonical_plane(t[0], t[1], t[2]), {SourceKind::Core, -1, fi++});
  }

  // --- pyramids -------------------------------------------------------------
  int bad_convex = 0, bad_inner = 0, bad_corners = 0, bad_lateral_origin = 0;
  std::ostringstream detail;
  for (const auto& p : scene.pyramids) {
    Mesh cone = build_cone(p);
    if (!strictly_convex_outward(cone)) {
      ++bad_convex;
      detail << pyr(p.id) << ": cone not strictly convex; ";
    }
    const ConvexFacets* support = &core_facets;
    if (p.support >= 0) {
      if (p.support >= static_cast<int>(cone_facets.size()) || scene.pyramids[p.support].generation != 1)
        throw std::runtime_error(pyr(p.id) + ": support must be an earlier primary pyramid");
      support = &cone_facets[p.support];
    }
    // The buried part hull(inner, base) must lie inside the support, which is
    // convex, so it suffices that inner is strictly inside and the corners are
    // inside or on its boundary.
    if (support->side_of(p.inner) != CGAL::NEGATIVE) {
      ++bad_inner;
      detail << pyr(p.id) << ": inner point not strictly inside support; ";
    }
    for (const auto& c : p.corners) {
      if (support->side_of(c) == CGAL::POSITIVE) {
        ++bad_corners;
        detail << pyr(p.id) << ": corner outside support; ";
        break;
      }
    }
    // Every exposed face must see the origin strictly on its inner side
    // (needed for star-shapedness); check the lateral planes now.
    for (int k = 0; k < 4; ++k) {
      if (side(p.apex, p.corners[k], p.corners[(k + 1) % 4], korigin) != CGAL::NEGATIVE) {
        ++bad_lateral_origin;
        detail << pyr(p.id) << ": origin not inside lateral plane " << k << "; ";
      }
      const EPoint a = exact_point(p.apex), b = exact_point(p.corners[k]), c = exact_point(p.corners[(k + 1) % 4]);
      out.planes.add(*canonical_plane(a, b, c), {SourceKind::Lateral, p.id, k});
    }
    for (int k = 0; k < 4; ++k) {
      const EPoint q = exact_point(p.inner), b = exact_point(p.corners[(k + 1) % 4]), c = exact_point(p.corners[k]);
      out.planes.add(*canonical_plane(q, b, c), {SourceKind::Wall, p.id, k});
    }
    cone_facets.emplace_back(cone);
    out.cones.push_back(std::move(cone));
  }
  const std::string d = detail.str();
  report.check("pyramids.cones_strictly_convex", bad_convex == 0, bad_convex ? d : "");
  report.check("pyramids.inner_points_inside_support", bad_inner == 0, bad_inner ? d : "");
  report.check("pyramids.corners_inside_support", bad_corners == 0, bad_corners ? d : "");
  report.check("pyramids.origin_inside_lateral_planes", bad_lateral_origin == 0, bad_lateral_origin ? d : "");

  int shared = 0;
  for (const auto& c : out.planes.classes())
    if (c.sources.size() > 1) ++shared;
  report.metrics["source_planes"] = out.planes.classes().size();
  report.metrics["source_planes_shared_by_several_faces"] = shared;
  if (!report.ok) throw std::runtime_error("scene violates construction preconditions");
  return out;
}

}  // namespace ph
