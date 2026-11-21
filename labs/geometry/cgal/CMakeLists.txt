cmake_minimum_required(VERSION 3.20)
project(planetoid_brep LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE)
  # CGAL is unusably slow without optimisation.
  set(CMAKE_BUILD_TYPE Release)
endif()

find_package(CGAL 6.0 REQUIRED)
find_package(nlohmann_json 3.11 REQUIRED)

add_executable(phbrep
  src/main.cpp
  src/scene.cpp
  src/solids.cpp
  src/boolean.cpp
  src/brep.cpp
  src/validate.cpp
  src/export.cpp
)
target_link_libraries(phbrep PRIVATE CGAL::CGAL nlohmann_json::nlohmann_json)
target_compile_options(phbrep PRIVATE -Wall -Wextra -Wno-unused-parameter)
