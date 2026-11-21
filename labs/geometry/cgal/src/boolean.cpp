#include "boolean.hpp"

#include <CGAL/Polygon_mesh_processing/corefinement.h>

#include <iostream>
#include <stdexcept>

namespace PMP = CGAL::Polygon_mesh_processing;

namespace ph {

Mesh union_solids(const Solids& solids, Report& report) {
  // The accumulated solid always contains the core, so each cone's buried
  // inner vertex and walls disappear into it as soon as the cone is added.
  Mesh acc = solids.core;
  const std::size_t n = solids.cones.size();
  for (std::size_t i = 0; i < n; ++i) {
    Mesh b = solids.cones[i];
    if (!PMP::corefine_and_compute_union(acc, b, acc))
      throw std::runtime_error("corefinement union failed at pyramid " + std::to_string(i));
    acc.collect_garbage();
    // Force exact evaluation of every vertex, which prunes the lazy
    // construction DAGs so later steps do not build on ever-deeper
    // expression trees. Each vertex's exact value is a rational of bounded
    // size (it is the intersection of three input planes).
    for (auto v : acc.vertices()) (void)CGAL::exact(acc.point(v));
    if ((i + 1) % 10 == 0 || i + 1 == n)
      std::cerr << "  union: " << (i + 1) << "/" << n << " solids, " << acc.number_of_faces() << " triangles\n";
  }
  report.metrics["union_triangles"] = acc.number_of_faces();
  report.metrics["union_vertices"] = acc.number_of_vertices();
  return acc;
}

}  // namespace ph
