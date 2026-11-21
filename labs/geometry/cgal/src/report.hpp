// Validation report: a list of named pass/fail checks plus metrics, written
// into the output file so that every generated model carries its own proof
// obligations and their outcome.
#pragma once

#include <nlohmann/json.hpp>

#include <chrono>
#include <iostream>
#include <string>

namespace ph {

struct Report {
  nlohmann::json checks = nlohmann::json::array();
  nlohmann::json metrics = nlohmann::json::object();
  nlohmann::json timings = nlohmann::json::object();
  bool ok = true;
  bool verbose = true;

  bool check(const std::string& name, bool passed, const std::string& detail = "") {
    checks.push_back({{"name", name}, {"passed", passed}, {"detail", detail}});
    if (!passed) ok = false;
    if (verbose || !passed) {
      std::cerr << (passed ? "  [pass] " : "  [FAIL] ") << name;
      if (!detail.empty()) std::cerr << " -- " << detail;
      std::cerr << "\n";
    }
    return passed;
  }
};

class Stopwatch {
 public:
  Stopwatch() : start_(std::chrono::steady_clock::now()) {}
  double seconds() const {
    return std::chrono::duration<double>(std::chrono::steady_clock::now() - start_).count();
  }

 private:
  std::chrono::steady_clock::time_point start_;
};

}  // namespace ph
