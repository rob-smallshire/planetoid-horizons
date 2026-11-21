#include "validate.hpp"

#include <CGAL/Polygon_mesh_processing/measure.h>
#include <CGAL/Polygon_mesh_processing/orientation.h>
#include <CGAL/Polygon_mesh_processing/self_intersections.h>

#include <algorithm>
#include <cmath>
#include <map>
#include <set>

namespace PMP = CGAL::Polygon_mesh_processing;

namespace ph {

namespace {

EVector normal_of(const PlaneKey& k) { return EVector(k[0], k[1], k[2]); }

EVector vector_area(const std::vector<EPoint>& pts, const std::vector<int>& loop) {
  EVector a = CGAL::NULL_VECTOR;
  for (std::size_t i = 0; i < loop.size(); ++i)
    a = a + CGAL::cross_product(pts[loop[i]] - CGAL::ORIGIN, pts[loop[(i + 1) % loop.size()]] - CGAL::ORIGIN);
  return a;
}

// Number of union triangles crossed by the ray from the origin along d, or -1
// if the ray meets any union edge (non-generic direction; try another).
long ray_crossings(const Mesh& mesh, const K::Vector_3& d) {
  K::Ray_3 ray(CGAL::ORIGIN, d);
  for (auto e : mesh.edges()) {
    auto h = mesh.halfedge(e);
    if (CGAL::do_intersect(ray, K::Segment_3(mesh.point(mesh.source(h)), mesh.point(mesh.target(h))))) return -1;
  }
  long count = 0;
  for (auto f : mesh.faces()) {
    auto h = mesh.halfedge(f);
    K::Triangle_3 t(mesh.point(mesh.source(h)), mesh.point(mesh.target(h)), mesh.point(mesh.target(mesh.next(h))));
    if (CGAL::do_intersect(ray, t)) ++count;
  }
  return count;
}

}  // namespace

void validate(const Mesh& mesh, const Brep& b, const PlaneRegistry& planes, Report& report, bool thorough) {
  const auto& cls = planes.classes();

  // --- union mesh -------------------------------------------------------------
  if (thorough)
    report.check("union.no_self_intersections", !PMP::does_self_intersect(mesh));
  else
    report.check("validation.thorough", false, "fast build: self-intersection and star certificates skipped");
  report.check("union.outward_oriented", PMP::is_outward_oriented(mesh));
  auto volume = PMP::volume(mesh);
  report.check("union.positive_volume", CGAL::is_positive(volume), "volume " + std::to_string(CGAL::to_double(volume)));
  report.metrics["volume"] = CGAL::to_double(volume);

  // --- B-rep combinatorics ------------------------------------------------------
  const long V = static_cast<long>(b.vertices.size()), E = static_cast<long>(b.edges.size()),
             F = static_cast<long>(b.faces.size()), Hh = b.holes;
  report.check("brep.euler_characteristic", V - E + F - Hh == 2,
               "V - E + F - H = " + std::to_string(V) + " - " + std::to_string(E) + " + " + std::to_string(F) + " - " +
                   std::to_string(Hh) + " = " + std::to_string(V - E + F - Hh) + " (sphere: 2)");

  std::vector<int> degree(V, 0);
  std::set<std::pair<int, int>> vertex_pairs;
  int duplicate_edges = 0;
  for (const auto& e : b.edges) {
    degree[e.v0]++;
    degree[e.v1]++;
    if (!vertex_pairs.insert({std::min(e.v0, e.v1), std::max(e.v0, e.v1)}).second) ++duplicate_edges;
  }
  int low_degree = static_cast<int>(std::count_if(degree.begin(), degree.end(), [](int d) { return d < 3; }));
  report.check("brep.vertex_degree_at_least_3", low_degree == 0,
               low_degree ? std::to_string(low_degree) + " vertices of degree < 3" : "");
  report.check("brep.no_duplicate_edges", duplicate_edges == 0,
               duplicate_edges ? std::to_string(duplicate_edges) + " vertex pairs joined by more than one edge" : "");

  int coplanar_neighbours = 0;
  for (const auto& e : b.edges)
    if (b.faces[e.left].plane == b.faces[e.right].plane) ++coplanar_neighbours;
  report.check("brep.adjacent_faces_not_coplanar", coplanar_neighbours == 0,
               "no edge separates two faces of the same plane (no artificial edges)");

  // The two exact identities below (planarity, and render triangles tiling
  // each face) hold by construction and are expensive on large rationals; a
  // fast build skips them, and the final full build proves them.
  if (thorough) {
  // Each face's vertices lie exactly on its plane, and its loops are
    // consistent with the edge table.
    int off_plane = 0, loop_edge_mismatch = 0;
    for (std::size_t fi = 0; fi < b.faces.size(); ++fi) {
      const auto& f = b.faces[fi];
      const auto& k = cls[f.plane].key;
      for (std::size_t li = 0; li < f.loops.size(); ++li) {
        const auto& loop = f.loops[li];
        for (std::size_t i = 0; i < loop.size(); ++i) {
          const EPoint& p = b.vertices[loop[i]];
          if (!CGAL::is_zero(k[0] * p.x() + k[1] * p.y() + k[2] * p.z() + k[3])) ++off_plane;
          auto [ei, fwd] = f.loop_edges[li][i];
          const auto& e = b.edges[ei];
          int from = fwd ? e.v0 : e.v1, to = fwd ? e.v1 : e.v0, face = fwd ? e.left : e.right;
          if (from != loop[i] || to != loop[(i + 1) % loop.size()] || face != static_cast<int>(fi)) ++loop_edge_mismatch;
        }
      }
    }
    report.check("brep.faces_exactly_planar", off_plane == 0, "every face vertex satisfies its plane equation exactly");
    report.check("brep.loops_match_edges", loop_edge_mismatch == 0);
  
    // Render triangles tile each face exactly: their vector areas sum to the
    // face's (outer minus holes), and each is wound with the face normal.
    std::vector<EVector> tri_area(F, CGAL::NULL_VECTOR);
    for (const auto& t : b.triangles)
      tri_area[t.face] = tri_area[t.face] + CGAL::cross_product(b.vertices[t.v[1]] - b.vertices[t.v[0]],
                                                                b.vertices[t.v[2]] - b.vertices[t.v[0]]);
    int area_mismatch = 0;
    for (std::size_t fi = 0; fi < b.faces.size(); ++fi) {
      EVector a = CGAL::NULL_VECTOR;
      for (const auto& loop : b.faces[fi].loops) a = a + vector_area(b.vertices, loop);
      if (a != tri_area[fi]) ++area_mismatch;
    }
    report.check("brep.render_triangles_tile_faces", area_mismatch == 0,
                 area_mismatch ? std::to_string(area_mismatch) + " faces" : "exact vector-area identity per face");
  }

  // --- star-shapedness ------------------------------------------------------------
  // (a) Every face plane has the origin strictly on its inner side, so the
  //     central projection of the surface onto the unit sphere is an
  //     orientation-preserving local homeomorphism.
  int back_facing = 0;
  for (const auto& f : b.faces)
    if (!CGAL::is_negative(cls[f.plane].key[3])) ++back_facing;
  report.check("star.all_faces_front_facing_from_centre", back_facing == 0,
               back_facing ? std::to_string(back_facing) + " faces" : "");
  // (b) One generic ray from the origin crosses the surface exactly once, so
  //     the covering has degree 1 and every ray crosses exactly once.
  const std::array<K::Vector_3, 4> probes{K::Vector_3(0.5773502691896258, 0.5773502691896257, 0.5773502691896259),
                                          K::Vector_3(-0.3141592653589793, 0.2718281828459045, 0.9092974268256817),
                                          K::Vector_3(0.1234567, -0.7654321, 0.3333333),
                                          K::Vector_3(-0.61, -0.37, -0.701)};
  long crossings = -1;
  if (!thorough) return;
  for (const auto& d : probes) {
    crossings = ray_crossings(mesh, d);
    if (crossings >= 0) break;
  }
  report.check("star.generic_ray_crosses_once", crossings == 1, "crossings = " + std::to_string(crossings));
  report.check("star.star_shaped_about_centre", back_facing == 0 && crossings == 1,
               "every ray from the centre meets the surface in exactly one point");
}

std::vector<bool> edge_convexity(const Brep& b, const PlaneRegistry& planes) {
  std::vector<bool> out;
  out.reserve(b.edges.size());
  for (const auto& e : b.edges) {
    EVector nl = normal_of(planes.classes()[b.faces[e.left].plane].key);
    EVector nr = normal_of(planes.classes()[b.faces[e.right].plane].key);
    out.push_back(CGAL::is_positive(CGAL::cross_product(nl, nr) * (b.vertices[e.v1] - b.vertices[e.v0])));
  }
  return out;
}

void quality_metrics(const Brep& b, const PlaneRegistry& planes, const std::vector<bool>& convex,
                     double reference_radius, Report& report) {
  const auto& cls = planes.classes();
  std::vector<std::array<double, 3>> P;
  for (const auto& v : b.vertices) P.push_back(to_double3(v));
  auto sub = [](auto a, auto c) { return std::array<double, 3>{a[0] - c[0], a[1] - c[1], a[2] - c[2]}; };
  auto dot = [](auto a, auto c) { return a[0] * c[0] + a[1] * c[1] + a[2] * c[2]; };
  auto cross = [](auto a, auto c) {
    return std::array<double, 3>{a[1] * c[2] - a[2] * c[1], a[2] * c[0] - a[0] * c[2], a[0] * c[1] - a[1] * c[0]};
  };
  auto norm = [&](auto a) { return std::sqrt(dot(a, a)); };
  auto unit_normal = [&](int plane) {
    const auto& k = cls[plane].key;
    std::array<double, 3> n{CGAL::to_double(k[0]), CGAL::to_double(k[1]), CGAL::to_double(k[2])};
    double l = norm(n);
    return std::array<double, 3>{n[0] / l, n[1] / l, n[2] / l};
  };

  double min_edge = INFINITY, max_edge = 0, min_dihedral = INFINITY, max_dihedral = 0;
  int concave = 0;
  for (std::size_t i = 0; i < b.edges.size(); ++i) {
    const auto& e = b.edges[i];
    double l = norm(sub(P[e.v1], P[e.v0]));
    min_edge = std::min(min_edge, l);
    max_edge = std::max(max_edge, l);
    auto nl = unit_normal(b.faces[e.left].plane), nr = unit_normal(b.faces[e.right].plane);
    // Interior dihedral angle: 180 degrees for flat, < 180 for a ridge.
    double turn = std::acos(std::clamp(dot(nl, nr), -1.0, 1.0)) * 180.0 / M_PI;
    double dihedral = convex[i] ? 180.0 - turn : 180.0 + turn;
    min_dihedral = std::min(min_dihedral, dihedral);
    max_dihedral = std::max(max_dihedral, dihedral);
    if (!convex[i]) ++concave;
  }

  double min_area = INFINITY, total_area = 0, core_area = 0;
  std::size_t max_face_vertices = 0;
  std::map<std::string, int> faces_by_kind;
  std::vector<double> face_area(b.faces.size(), 0.0);
  for (const auto& t : b.triangles) {
    face_area[t.face] += 0.5 * norm(cross(sub(P[t.v[1]], P[t.v[0]]), sub(P[t.v[2]], P[t.v[0]])));
  }
  for (std::size_t fi = 0; fi < b.faces.size(); ++fi) {
    const auto& f = b.faces[fi];
    std::size_t nv = 0;
    for (const auto& l : f.loops) nv += l.size();
    max_face_vertices = std::max(max_face_vertices, nv);
    min_area = std::min(min_area, face_area[fi]);
    total_area += face_area[fi];
    const auto& src = cls[f.plane].sources.front();
    faces_by_kind[to_string(src.kind)]++;
    if (src.kind == SourceKind::Core) core_area += face_area[fi];
  }
  double rmin = INFINITY, rmax = 0;
  for (const auto& p : P) {
    rmin = std::min(rmin, norm(p));
    rmax = std::max(rmax, norm(p));
  }
  std::map<std::size_t, int> histogram;
  for (const auto& f : b.faces) {
    std::size_t nv = 0;
    for (const auto& l : f.loops) nv += l.size();
    histogram[nv]++;
  }
  nlohmann::json hist = nlohmann::json::object();
  for (auto [k, v] : histogram) hist[std::to_string(k)] = v;

  auto& m = report.metrics;
  m["vertices"] = b.vertices.size();
  m["edges"] = b.edges.size();
  m["faces"] = b.faces.size();
  m["holes"] = b.holes;
  m["render_triangles"] = b.triangles.size();
  m["faces_by_source_kind"] = faces_by_kind;
  m["face_vertex_count_histogram"] = hist;
  m["max_face_vertices"] = max_face_vertices;
  m["concave_edges"] = concave;
  m["min_edge_length"] = min_edge;
  m["max_edge_length"] = max_edge;
  m["min_edge_length_over_radius"] = min_edge / reference_radius;
  m["min_face_area"] = min_area;
  m["surface_area"] = total_area;
  m["exposed_core_area_fraction"] = total_area > 0 ? core_area / total_area : 0.0;
  m["min_dihedral_deg"] = min_dihedral;
  m["max_dihedral_deg"] = max_dihedral;
  m["min_vertex_radius"] = rmin;
  m["max_vertex_radius"] = rmax;
}

}  // namespace ph
