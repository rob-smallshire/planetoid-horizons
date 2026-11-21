"""Planetoid Horizons offline geometry lab.

The Python side of the lab is responsible for:

* generating *scenes* (seeded, reproducible descriptions of the source solids),
* the analytic radial model of a scene (the exact construction, evaluated in
  floating point, used as an independent oracle),
* independent validation of the boundary representation produced by the exact
  CGAL tool in ``labs/geometry/cgal``.

See ``docs/geometry/construction.md`` for the mathematics.
"""
