// Polygonal boundary representation extracted from the exact union mesh.
//
// Faces are maximal connected regions of union triangles lying on one source
// plane (an exact test). Vertices are the *structural* vertices -- those
// incident to three or more faces; vertices interior to a face, or lying in
// the middle of an edge between two faces, are artefacts of corefinement and
// are removed (they are exactly coplanar, resp. exactly collinear, so nothing
// is approximated). Edges are maximal chains of union edges between two
// faces, running from one structural vertex to the next.
#pragma once

#include "kernel.hpp"
#include "report.hpp"
#include "solids.hpp"

#include <vector>

namespace ph {

struct BFace {
  int plane;  // index into PlaneRegistry::classes()
  // loops[0] is the outer boundary, counter-clockwise seen from outside;
  // loops[1..] are holes, clockwise seen from outside. Entries are indices
  // into Brep::vertices.
  std::vector<std::vector<int>> loops;
  // Edge index and direction (true: edge runs v0->v1 along this loop) for
  // each step of each loop, parallel to loops.
  std::vector<std::vector<std::pair<int, bool>>> loop_edges;
  int union_triangles = 0;  // number of corefinement triangles merged
};

struct BEdge {
  int v0, v1;
  int left;   // the face whose loop traverses v0 -> v1
  int right;  // the face whose loop traverses v1 -> v0
  int interior_points = 0;  // collinear corefinement vertices removed
};

struct BTriangle {
  std::array<int, 3> v;  // counter-clockwise seen from outside
  int face;
};

struct Brep {
  std::vector<EPoint> vertices;
  std::vector<BFace> faces;
  std::vector<BEdge> edges;
  std::vector<BTriangle> triangles;  // constrained Delaunay, structural vertices only
  int holes = 0;
};

// Throws on structural failure (after recording the failing check).
Brep extract_brep(const Mesh& mesh, const PlaneRegistry& planes, Report& report);

}  // namespace ph
