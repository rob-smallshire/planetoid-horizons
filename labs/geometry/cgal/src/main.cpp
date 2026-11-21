// phbrep: exact construction of a planetoid boundary representation.
//
//   phbrep SCENE.json -o OUT.brep.json [--exact] [--quiet] [--fast]
//
// Reads a scene (core points + radial pyramids), forms the exact union of
// the solids, extracts the polygonal B-rep, validates it exactly and writes
// it as JSON. Exit status: 0 valid, 2 validation failure, 1 error, and 3 for a
// --fast build whose checks all passed but whose expensive certificates were
// skipped.
#include "boolean.hpp"
#include "brep.hpp"
#include "export.hpp"
#include "report.hpp"
#include "scene.hpp"
#include "solids.hpp"
#include "validate.hpp"

#include <fstream>
#include <iostream>
#include <string>

namespace {

void usage() { std::cerr << "usage: phbrep SCENE.json -o OUT.brep.json [--exact] [--quiet] [--fast]\n"; }

}  // namespace

int main(int argc, char** argv) {
  std::string scene_filepath, output_filepath;
  ph::ExportOptions opts;
  ph::Report report;
  bool thorough = true;
  for (int i = 1; i < argc; ++i) {
    std::string a = argv[i];
    if (a == "-o" && i + 1 < argc)
      output_filepath = argv[++i];
    else if (a == "--exact")
      opts.exact_coordinates = true;
    else if (a == "--quiet")
      report.verbose = false;
    else if (a == "--fast")
      thorough = false;
    else if (!a.empty() && a[0] != '-' && scene_filepath.empty())
      scene_filepath = a;
    else {
      usage();
      return 1;
    }
  }
  if (scene_filepath.empty() || output_filepath.empty()) {
    usage();
    return 1;
  }

  try {
    ph::Stopwatch total;
    ph::Scene scene = ph::load_scene(scene_filepath);
    std::cerr << "scene '" << scene.name << "': " << scene.core_points.size() << " core points, "
              << scene.pyramids.size() << " pyramids\n";

    ph::Stopwatch t;
    std::cerr << "building solids and checking preconditions\n";
    ph::Solids solids = ph::build_solids(scene, report);
    report.timings["solids"] = t.seconds();

    t = ph::Stopwatch();
    std::cerr << "exact union\n";
    ph::Mesh mesh = ph::union_solids(solids, report);
    report.timings["union"] = t.seconds();

    t = ph::Stopwatch();
    std::cerr << "extracting polygonal B-rep\n";
    ph::Brep brep = ph::extract_brep(mesh, solids.planes, report);
    report.timings["brep"] = t.seconds();

    t = ph::Stopwatch();
    std::cerr << "validating\n";
    ph::validate(mesh, brep, solids.planes, report, thorough);
    auto convex = ph::edge_convexity(brep, solids.planes);
    ph::quality_metrics(brep, solids.planes, convex, scene.reference_radius, report);
    report.timings["validate"] = t.seconds();
    report.timings["total"] = total.seconds();

    auto j = ph::export_brep(scene, solids.planes, brep, convex, report, opts);
    std::ofstream out(output_filepath);
    out << j.dump() << "\n";
    std::cerr << (report.ok ? "VALID" : thorough ? "INVALID" : "FAST (not certified)") << ": " << brep.vertices.size() << " vertices, "
              << brep.edges.size() << " edges, " << brep.faces.size() << " faces (" << brep.holes << " holes) in "
              << report.timings["total"].get<double>() << " s -> " << output_filepath << "\n";
    if (!thorough) {
      bool others_ok = true;
      for (const auto& c : report.checks)
        if (!c["passed"].get<bool>() && c["name"] != "validation.thorough") others_ok = false;
      return others_ok ? 3 : 2;
    }
    return report.ok ? 0 : 2;
  } catch (const std::exception& e) {
    std::cerr << "error: " << e.what() << "\n";
    return 1;
  }
}
