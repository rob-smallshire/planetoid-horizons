# Geometry experiments: quick start

## macOS

```sh
brew install cgal nlohmann-json cmake          # CGAL brings Boost, GMP, MPFR
cmake -S labs/geometry/cgal -B labs/geometry/cgal/build
cmake --build labs/geometry/cgal/build

cd labs/geometry
uv run pytest                                  # 20 tests
uv run phgeom gallery                          # build + validate all sample models into labs/out

cd ..
python3 -m http.server 8000                    # then open http://localhost:8000/viewer/
```

See [labs/README.md](../../labs/README.md) for more.
