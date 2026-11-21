#include "brep.hpp"

#include <CGAL/Constrained_Delaunay_triangulation_2.h>
#include <CGAL/Triangulation_face_base_with_info_2.h>
#include <CGAL/Triangulation_vertex_base_with_info_2.h>

#include <algorithm>
#include <list>
#include <map>
#include <numeric>
#include <set>
#include <sstream>
#include <stdexcept>

namespace ph {

namespace {

using V = Mesh::Vertex_index;
using H = Mesh::Halfedge_index;
using F = Mesh::Face_index;

struct DisjointSets {
  std::vector<int> parent;
  explicit DisjointSets(int n) : parent(n) { std::iota(parent.begin(), parent.end(), 0); }
  int find(int x) {
    while (parent[x] != x) x = parent[x] = parent[parent[x]];
    return x;
  }
  void unite(int a, int b) {
    a = find(a);
    b = find(b);
    if (a != b) parent[std::max(a, b)] = std::min(a, b);  // deterministic
  }
};

[[noreturn]] void fail(Report& report, const std::string& name, const std::string& detail) {
  report.check(name, false, detail);
  throw std::runtime_error(name + ": " + detail);
}

EVector normal_of(const PlaneKey& k) { return EVector(k[0], k[1], k[2]); }

// --- constrained Delaunay triangulation of one planar polygon with holes ----

struct FaceInfo {
  int nesting = -1;
  bool in_domain() const { return nesting % 2 == 1; }
};
using Vb = CGAL::Triangulation_vertex_base_with_info_2<int, K>;
using Fbi = CGAL::Triangulation_face_base_with_info_2<FaceInfo, K>;
using Fb = CGAL::Constrained_triangulation_face_base_2<K, Fbi>;
using Tds = CGAL::Triangulation_data_structure_2<Vb, Fb>;
using CDT = CGAL::Constrained_Delaunay_triangulation_2<K, Tds, CGAL::No_constraint_intersection_tag>;

void mark_domains(CDT& cdt) {
  for (auto f : cdt.all_face_handles()) f->info().nesting = -1;
  std::list<CDT::Edge> border;
  auto flood = [&](CDT::Face_handle start, int level) {
    if (start->info().nesting != -1) return;
    std::list<CDT::Face_handle> queue{start};
    while (!queue.empty()) {
      auto fh = queue.front();
      queue.pop_front();
      if (fh->info().nesting != -1) continue;
      fh->info().nesting = level;
      for (int i = 0; i < 3; ++i) {
        auto n = fh->neighbor(i);
        if (n->info().nesting != -1) continue;
        if (cdt.is_constrained(CDT::Edge(fh, i)))
          border.push_back(CDT::Edge(fh, i));
        else
          queue.push_back(n);
      }
    }
  };
  flood(cdt.infinite_face(), 0);
  while (!border.empty()) {
    auto e = border.front();
    border.pop_front();
    auto n = e.first->neighbor(e.second);
    if (n->info().nesting == -1) flood(n, e.first->info().nesting + 1);
  }
}

void triangulate_face(const Brep& b, int face_index, const PlaneKey& plane, std::vector<BTriangle>& out) {
  const BFace& face = b.faces[face_index];
  // Project along the dominant axis of the normal; any axis with a non-zero
  // normal component gives a bijective projection of the plane.
  int drop = 0;
  for (int i = 1; i < 3; ++i)
    if (CGAL::abs(plane[i]) > CGAL::abs(plane[drop])) drop = i;
  auto project = [&](const EPoint& p) {
    std::array<EFT, 3> c{p.x(), p.y(), p.z()};
    std::array<EFT, 2> q;
    int j = 0;
    for (int i = 0; i < 3; ++i)
      if (i != drop) q[j++] = c[i];
    return K::Point_2(K::FT(q[0]), K::FT(q[1]));
  };
  CDT cdt;
  std::set<int> distinct;
  for (const auto& loop : face.loops) {
    std::vector<CDT::Vertex_handle> vh;
    for (int vi : loop) {
      auto h = cdt.insert(project(b.vertices[vi]));
      h->info() = vi;
      vh.push_back(h);
      distinct.insert(vi);
    }
    for (std::size_t i = 0; i < vh.size(); ++i) cdt.insert_constraint(vh[i], vh[(i + 1) % vh.size()]);
  }
  if (cdt.number_of_vertices() != distinct.size())
    throw std::runtime_error("face " + std::to_string(face_index) + ": constraints created new vertices");
  mark_domains(cdt);
  const EVector n = normal_of(plane);
  for (auto f : cdt.finite_face_handles()) {
    if (!f->info().in_domain()) continue;
    std::array<int, 3> t{f->vertex(0)->info(), f->vertex(1)->info(), f->vertex(2)->info()};
    const EPoint &p0 = b.vertices[t[0]], &p1 = b.vertices[t[1]], &p2 = b.vertices[t[2]];
    auto s = CGAL::sign(CGAL::cross_product(p1 - p0, p2 - p0) * n);
    if (s == CGAL::ZERO) throw std::runtime_error("degenerate render triangle");
    if (s == CGAL::NEGATIVE) std::swap(t[1], t[2]);
    out.push_back({t, face_index});
  }
}

// Renumbers vertices (lexicographic exact coordinates), faces (plane class,
// then vertex lists) and edges (sorted vertex pair, v0 < v1); rotates each
// loop to start at its smallest vertex and orders holes. The plane class ids
// are already deterministic: they follow the scene's input order.
void canonicalize(Brep& b) {
  const std::size_t nv = b.vertices.size();
  std::vector<int> order(nv);
  std::iota(order.begin(), order.end(), 0);
  std::sort(order.begin(), order.end(), [&](int i, int j) {
    return CGAL::compare_xyz(b.vertices[i], b.vertices[j]) == CGAL::SMALLER;
  });
  std::vector<int> vmap(nv);
  std::vector<EPoint> verts(nv);
  for (std::size_t k = 0; k < nv; ++k) {
    vmap[order[k]] = static_cast<int>(k);
    verts[k] = b.vertices[order[k]];
  }
  b.vertices = std::move(verts);

  std::map<std::pair<int, int>, int> interior;
  for (const auto& e : b.edges) {
    int a = vmap[e.v0], c = vmap[e.v1];
    interior[{std::min(a, c), std::max(a, c)}] = e.interior_points;
  }

  for (auto& f : b.faces) {
    for (auto& loop : f.loops) {
      for (int& v : loop) v = vmap[v];
      std::rotate(loop.begin(), std::min_element(loop.begin(), loop.end()), loop.end());
    }
    if (f.loops.size() > 2) std::sort(f.loops.begin() + 1, f.loops.end());
  }
  std::sort(b.faces.begin(), b.faces.end(), [](const BFace& x, const BFace& y) {
    if (x.plane != y.plane) return x.plane < y.plane;
    return x.loops < y.loops;
  });

  // Rebuild the edge table and the loop/edge incidences from the loops.
  std::map<std::pair<int, int>, std::pair<int, int>> sides;  // (v0<v1) -> (left, right)
  for (std::size_t fi = 0; fi < b.faces.size(); ++fi) {
    for (const auto& loop : b.faces[fi].loops) {
      for (std::size_t i = 0; i < loop.size(); ++i) {
        int a = loop[i], c = loop[(i + 1) % loop.size()];
        auto& s = sides.try_emplace({std::min(a, c), std::max(a, c)}, -1, -1).first->second;
        (a < c ? s.first : s.second) = static_cast<int>(fi);
      }
    }
  }
  b.edges.clear();
  std::map<std::pair<int, int>, int> edge_index;
  for (const auto& [key, s] : sides) {
    edge_index[key] = static_cast<int>(b.edges.size());
    b.edges.push_back({key.first, key.second, s.first, s.second, interior[key]});
  }
  for (auto& f : b.faces) {
    f.loop_edges.clear();
    for (const auto& loop : f.loops) {
      std::vector<std::pair<int, bool>> le;
      for (std::size_t i = 0; i < loop.size(); ++i) {
        int a = loop[i], c = loop[(i + 1) % loop.size()];
        le.push_back({edge_index[{std::min(a, c), std::max(a, c)}], a < c});
      }
      f.loop_edges.push_back(le);
    }
  }
}

}  // namespace

Brep extract_brep(const Mesh& mesh, const PlaneRegistry& planes, Report& report) {
  Brep b;
  if (!CGAL::is_closed(mesh)) fail(report, "union.closed", "union mesh has border edges");
  const int nf = static_cast<int>(mesh.number_of_faces());

  // 1. Classify every union triangle by its exact supporting plane.
  std::vector<int> tri_plane(nf, -1);
  int wall_triangles = 0;
  for (F f : mesh.faces()) {
    std::array<EPoint, 3> t;
    int i = 0;
    for (V v : CGAL::vertices_around_face(mesh.halfedge(f), mesh)) t[i++] = exact_point(mesh.point(v));
    auto key = canonical_plane(t[0], t[1], t[2]);
    if (!key) fail(report, "union.no_degenerate_triangles", "triangle " + std::to_string(f.idx()) + " is degenerate");
    auto cls = planes.find(*key);
    if (!cls)
      fail(report, "union.triangles_on_source_planes",
           "triangle " + std::to_string(f.idx()) + " lies on no oriented source plane");
    if (planes.classes()[*cls].only_walls()) ++wall_triangles;
    tri_plane[f.idx()] = *cls;
  }
  report.check("union.no_degenerate_triangles", true);
  report.check("union.triangles_on_source_planes", true, "every triangle lies exactly on an oriented source plane");
  report.check("union.no_exposed_walls", wall_triangles == 0,
               wall_triangles ? std::to_string(wall_triangles) + " triangles on buried wall planes" : "");

  // 2. Faces: connected components of triangles on the same plane.
  DisjointSets ds(nf);
  for (H h : mesh.halfedges()) {
    F f = mesh.face(h), g = mesh.face(mesh.opposite(h));
    if (tri_plane[f.idx()] == tri_plane[g.idx()]) ds.unite(f.idx(), g.idx());
  }
  std::vector<int> region(nf, -1);
  std::vector<int> root_to_region(nf, -1);
  for (int i = 0; i < nf; ++i) {
    int r = ds.find(i);
    if (root_to_region[r] < 0) {
      root_to_region[r] = static_cast<int>(b.faces.size());
      b.faces.push_back({tri_plane[i], {}, {}, 0});
    }
    region[i] = root_to_region[r];
    b.faces[region[i]].union_triangles++;
  }
  auto region_of = [&](H h) { return region[mesh.face(h).idx()]; };

  // 3. Structural vertices: incident to >= 3 faces, or where the cyclic
  // sequence of faces around the vertex changes more than twice (a pinch).
  std::vector<int> vindex(mesh.number_of_vertices(), -1);
  int removed_face_interior = 0, removed_edge_interior = 0;
  for (V v : mesh.vertices()) {
    std::vector<int> ring;
    for (F f : CGAL::faces_around_target(mesh.halfedge(v), mesh)) ring.push_back(region[f.idx()]);
    std::set<int> distinct(ring.begin(), ring.end());
    int changes = 0;
    for (std::size_t i = 0; i < ring.size(); ++i)
      if (ring[i] != ring[(i + 1) % ring.size()]) ++changes;
    if (distinct.size() >= 3 || changes > 2) {
      vindex[v.idx()] = static_cast<int>(b.vertices.size());
      b.vertices.push_back(exact_point(mesh.point(v)));
    } else if (distinct.size() == 1) {
      ++removed_face_interior;
    } else {
      ++removed_edge_interior;
    }
  }

  // 4. Boundary loops of every face, walked through the union mesh. For a
  // boundary halfedge h of region R the next boundary halfedge is found by
  // rotating about target(h) through R's triangles; this is correct even at
  // pinch vertices.
  std::vector<char> visited(mesh.number_of_halfedges(), 0);
  struct Chain {
    int face;
    int v_start, v_end;
    H first, last;
    int interior = 0;
  };
  std::vector<Chain> chains;
  std::map<std::size_t, int> chain_by_first;  // first halfedge index -> chain
  std::vector<std::vector<std::vector<int>>> face_loop_chains(b.faces.size());

  for (H h0 : mesh.halfedges()) {
    if (visited[h0.idx()] || region_of(h0) == region_of(mesh.opposite(h0))) continue;
    const int R = region_of(h0);
    std::vector<H> loop;
    H h = h0;
    do {
      visited[h.idx()] = 1;
      loop.push_back(h);
      H g = mesh.next(h);
      while (region_of(mesh.opposite(g)) == R) g = mesh.next(mesh.opposite(g));
      h = g;
    } while (h != h0);
    // Rotate so the loop starts at a structural vertex.
    auto is_structural = [&](H x) { return vindex[mesh.source(x).idx()] >= 0; };
    auto it = std::find_if(loop.begin(), loop.end(), is_structural);
    if (it == loop.end())
      fail(report, "brep.loops_have_structural_vertices",
           "a boundary loop of face " + std::to_string(R) + " has no structural vertex");
    std::rotate(loop.begin(), it, loop.end());
    std::vector<int> loop_chain_ids;
    Chain c{R, vindex[mesh.source(loop[0]).idx()], -1, loop[0], loop[0], 0};
    for (std::size_t i = 0; i < loop.size(); ++i) {
      H x = loop[i];
      V t = mesh.target(x);
      c.last = x;
      if (vindex[t.idx()] >= 0) {
        c.v_end = vindex[t.idx()];
        chain_by_first[c.first.idx()] = static_cast<int>(chains.size());
        loop_chain_ids.push_back(static_cast<int>(chains.size()));
        chains.push_back(c);
        if (i + 1 < loop.size()) c = Chain{R, c.v_end, -1, loop[i + 1], loop[i + 1], 0};
      } else {
        c.interior++;
      }
    }
    face_loop_chains[R].push_back(loop_chain_ids);
  }
  report.check("brep.loops_have_structural_vertices", true);

  // 5. Pair each chain with its twin on the neighbouring face.
  std::vector<int> twin(chains.size(), -1);
  int twin_failures = 0;
  for (std::size_t i = 0; i < chains.size(); ++i) {
    auto it = chain_by_first.find(mesh.opposite(chains[i].last).idx());
    if (it == chain_by_first.end()) {
      ++twin_failures;
      continue;
    }
    const Chain& t = chains[it->second];
    if (t.v_start != chains[i].v_end || t.v_end != chains[i].v_start || mesh.opposite(t.last) != chains[i].first ||
        t.face == chains[i].face)
      ++twin_failures;
    twin[i] = it->second;
  }
  for (std::size_t i = 0; i < chains.size(); ++i)
    if (twin[i] < 0 || twin[twin[i]] != static_cast<int>(i)) ++twin_failures;
  if (twin_failures)
    fail(report, "brep.edges_have_two_faces", std::to_string(twin_failures) + " edge chains without a consistent twin");
  report.check("brep.edges_have_two_faces", true,
               "every edge is shared by exactly two faces with opposite orientation");

  std::vector<int> chain_edge(chains.size(), -1);
  for (std::size_t i = 0; i < chains.size(); ++i) {
    if (chain_edge[i] >= 0) continue;
    int e = static_cast<int>(b.edges.size());
    const Chain& c = chains[i];
    b.edges.push_back({c.v_start, c.v_end, c.face, chains[twin[i]].face, c.interior});
    chain_edge[i] = e;
    chain_edge[twin[i]] = e;
  }

  // 6. Assemble face loops and classify outer boundary vs holes by the exact
  // sign of the loop's vector area along the face normal.
  int outer_failures = 0;
  for (std::size_t R = 0; R < b.faces.size(); ++R) {
    BFace& face = b.faces[R];
    const EVector n = normal_of(planes.classes()[face.plane].key);
    std::vector<std::pair<std::vector<int>, std::vector<std::pair<int, bool>>>> outer, holes;
    for (const auto& ids : face_loop_chains[R]) {
      std::vector<int> verts;
      std::vector<std::pair<int, bool>> edges;
      for (int ci : ids) {
        verts.push_back(chains[ci].v_start);
        int e = chain_edge[ci];
        edges.push_back({e, b.edges[e].v0 == chains[ci].v_start && b.edges[e].left == static_cast<int>(R)});
      }
      EVector area = CGAL::NULL_VECTOR;
      for (std::size_t i = 0; i < verts.size(); ++i) {
        const EPoint &p = b.vertices[verts[i]], &q = b.vertices[verts[(i + 1) % verts.size()]];
        area = area + CGAL::cross_product(p - CGAL::ORIGIN, q - CGAL::ORIGIN);
      }
      auto s = CGAL::sign(area * n);
      if (s == CGAL::POSITIVE)
        outer.push_back({verts, edges});
      else if (s == CGAL::NEGATIVE)
        holes.push_back({verts, edges});
      else
        ++outer_failures;
    }
    if (outer.size() != 1) {
      ++outer_failures;
      continue;
    }
    face.loops.push_back(outer[0].first);
    face.loop_edges.push_back(outer[0].second);
    for (auto& h : holes) {
      face.loops.push_back(h.first);
      face.loop_edges.push_back(h.second);
    }
    b.holes += static_cast<int>(holes.size());
  }
  if (outer_failures)
    fail(report, "brep.faces_have_one_outer_loop", std::to_string(outer_failures) + " faces with a bad loop structure");
  report.check("brep.faces_have_one_outer_loop", true, std::to_string(b.holes) + " holes in total");

  // 7. Canonical numbering. CGAL's corefinement orders its output by memory
  // address in places, so mesh element order is not reproducible; renumber
  // everything from the exact geometry alone.
  canonicalize(b);

  // 8. Render triangulation of each face.
  std::size_t faces_failed = 0;
  std::string first_error;
  for (std::size_t R = 0; R < b.faces.size(); ++R) {
    try {
      triangulate_face(b, static_cast<int>(R), planes.classes()[b.faces[R].plane].key, b.triangles);
    } catch (const std::exception& e) {
      if (!faces_failed++) first_error = e.what();
    }
  }
  if (faces_failed) fail(report, "brep.faces_triangulate", std::to_string(faces_failed) + " faces: " + first_error);
  report.check("brep.faces_triangulate", true);

  report.metrics["removed_vertices_face_interior"] = removed_face_interior;
  report.metrics["removed_vertices_edge_interior"] = removed_edge_interior;
  return b;
}

}  // namespace ph
