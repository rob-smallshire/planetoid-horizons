// Kernel and basic exact helpers.
//
// Everything geometric is computed with CGAL's Epeck kernel (filtered lazy
// exact constructions over GMP rationals). Inputs are IEEE doubles, which are
// exactly representable rationals, so every predicate and every constructed
// point in the pipeline is exact. No tolerances appear anywhere in the
// construction or in the exact validation.
#pragma once

#include <CGAL/Exact_predicates_exact_constructions_kernel.h>
#include <CGAL/Surface_mesh.h>

#include <array>

namespace ph {

using K = CGAL::Exact_predicates_exact_constructions_kernel;
using EK = K::Exact_kernel;  // pure rational kernel underlying Epeck
using Point = K::Point_3;
using Mesh = CGAL::Surface_mesh<Point>;
using EPoint = EK::Point_3;
using EVector = EK::Vector_3;
using EFT = EK::FT;

inline const EPoint& exact_point(const Point& p) { return CGAL::exact(p); }

// Sign of the position of s relative to the plane through a, b, c, oriented so
// that the normal (b - a) x (c - a) points to the positive side. For a
// triangle wound counter-clockwise seen from outside, interior points are
// NEGATIVE.
inline CGAL::Sign side(const EPoint& a, const EPoint& b, const EPoint& c, const EPoint& s) {
  return CGAL::sign(CGAL::cross_product(b - a, c - a) * (s - a));
}

// The same predicate on Epeck points, through CGAL's filtered orientation
// test: exact, but usually decided in interval arithmetic without touching
// GMP. CGAL::orientation(a, b, c, s) is the sign of det(b - a, c - a, s - a),
// i.e. identical to the exact version above (the cone convexity
// preconditions would fail if the conventions disagreed).
inline CGAL::Sign side(const Point& a, const Point& b, const Point& c, const Point& s) {
  return CGAL::orientation(a, b, c, s);
}

inline std::array<double, 3> to_double3(const EPoint& p) {
  return {CGAL::to_double(p.x()), CGAL::to_double(p.y()), CGAL::to_double(p.z())};
}

}  // namespace ph
