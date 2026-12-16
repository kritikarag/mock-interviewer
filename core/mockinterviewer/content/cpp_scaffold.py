"""Build files for generated C++ challenges.

Letting the model write CMakeLists.txt was the weak spot: one missing
enable_testing(), a wrong source path or an assert() that pops a dialog on
Windows, and the starter never builds, on every attempt. So the generator
writes these two files itself and the model only writes code and tests:

- CMakeLists.txt compiles every src/*.cpp into a library and turns each
  tests/*.cpp into its own test program, registered with CTest.
- tests/check.h gives CHECK, CHECK_EQ and CHECK_THROWS, which print the failing
  case and carry on, instead of assert(), which aborts (and on Windows, opens a
  dialog that blocks until someone clicks it).

Both work with GCC and Clang (Linux, macOS) and MSVC or MinGW (Windows), and with
single- and multi-config generators (hence --config / -C in the test command).
"""

CMAKE_LISTS = r"""# Provided by Mock Interviewer. Every src/*.cpp is compiled into one library
# and every tests/*.cpp becomes its own test program. You don't need to edit this.
cmake_minimum_required(VERSION 3.16)
project(challenge CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)
if(MSVC)
  add_compile_options(/utf-8)
endif()

enable_testing()

set(CHALLENGE_INCLUDES
  ${CMAKE_CURRENT_SOURCE_DIR}/include
  ${CMAKE_CURRENT_SOURCE_DIR}/src
  ${CMAKE_CURRENT_SOURCE_DIR}/tests)

file(GLOB_RECURSE CHALLENGE_SOURCES CONFIGURE_DEPENDS
  ${CMAKE_CURRENT_SOURCE_DIR}/src/*.cpp ${CMAKE_CURRENT_SOURCE_DIR}/src/*.cc)
list(FILTER CHALLENGE_SOURCES EXCLUDE REGEX "/main\\.(cpp|cc)$")

if(CHALLENGE_SOURCES)
  add_library(challenge STATIC ${CHALLENGE_SOURCES})
  target_include_directories(challenge PUBLIC ${CHALLENGE_INCLUDES})
else()
  add_library(challenge INTERFACE)
  target_include_directories(challenge INTERFACE ${CHALLENGE_INCLUDES})
endif()

file(GLOB TEST_SOURCES CONFIGURE_DEPENDS
  ${CMAKE_CURRENT_SOURCE_DIR}/tests/*.cpp ${CMAKE_CURRENT_SOURCE_DIR}/tests/*.cc)
foreach(test_src ${TEST_SOURCES})
  get_filename_component(test_name ${test_src} NAME_WE)
  add_executable(${test_name} ${test_src})
  target_link_libraries(${test_name} PRIVATE challenge)
  add_test(NAME ${test_name} COMMAND ${test_name})
  set_tests_properties(${test_name} PROPERTIES TIMEOUT 30)
endforeach()
"""

CHECK_H = r"""// Provided by Mock Interviewer: tiny test helpers with no dependencies.
// A failed check prints what went wrong and the test keeps going;
// return check_summary() from main() so the test fails if any check did.
#pragma once
#include <iostream>
#include <iterator>
#include <sstream>
#include <string>
#include <type_traits>
#include <utility>

#if defined(_MSC_VER)
#include <crtdbg.h>
#include <cstdlib>
#endif

namespace check_detail {

#if defined(_MSC_VER)
// Send crash reports to the console instead of a dialog that waits for a click.
inline const bool quiet_crashes = [] {
  _set_abort_behavior(0, _WRITE_ABORT_MSG | _CALL_REPORTFAULT);
  _CrtSetReportMode(_CRT_ASSERT, _CRTDBG_MODE_FILE);
  _CrtSetReportFile(_CRT_ASSERT, _CRTDBG_FILE_STDERR);
  _CrtSetReportMode(_CRT_ERROR, _CRTDBG_MODE_FILE);
  _CrtSetReportFile(_CRT_ERROR, _CRTDBG_FILE_STDERR);
  return true;
}();
#endif

inline int& checks() { static int n = 0; return n; }
inline int& failures() { static int n = 0; return n; }

template <class T, class = void> struct streamable : std::false_type {};
template <class T>
struct streamable<T, std::void_t<decltype(std::declval<std::ostream&>() << std::declval<const T&>())>>
    : std::true_type {};

template <class T, class = void> struct iterable : std::false_type {};
template <class T>
struct iterable<T, std::void_t<decltype(std::begin(std::declval<const T&>())),
                               decltype(std::end(std::declval<const T&>()))>> : std::true_type {};

template <class T> std::string show(const T& value) {
  std::ostringstream out;
  if constexpr (std::is_same_v<T, bool>) {
    out << (value ? "true" : "false");
  } else if constexpr (streamable<T>::value) {
    out << value;
  } else if constexpr (iterable<T>::value) {
    out << "[";
    bool first = true;
    for (const auto& item : value) {
      out << (first ? "" : ", ") << show(item);
      first = false;
    }
    out << "]";
  } else {
    out << "(value)";
  }
  return out.str();
}

inline void fail(const char* file, int line, const std::string& what) {
  ++failures();
  std::cout << "FAIL " << file << ":" << line << "  " << what << std::endl;
}

}  // namespace check_detail

#define CHECK(cond)                                                              \
  do {                                                                           \
    ++check_detail::checks();                                                    \
    if (!(cond)) check_detail::fail(__FILE__, __LINE__, "CHECK(" #cond ")");     \
  } while (0)

#define CHECK_EQ(actual, expected)                                               \
  do {                                                                           \
    ++check_detail::checks();                                                    \
    const auto& check_a_ = (actual);                                             \
    const auto& check_e_ = (expected);                                           \
    if (!(check_a_ == check_e_))                                                 \
      check_detail::fail(__FILE__, __LINE__,                                     \
                         "CHECK_EQ(" #actual ", " #expected "): got " +          \
                             check_detail::show(check_a_) + ", expected " +      \
                             check_detail::show(check_e_));                      \
  } while (0)

#define CHECK_THROWS(expr)                                                       \
  do {                                                                           \
    ++check_detail::checks();                                                    \
    bool check_threw_ = false;                                                   \
    try { (void)(expr); } catch (...) { check_threw_ = true; }                   \
    if (!check_threw_)                                                           \
      check_detail::fail(__FILE__, __LINE__, "CHECK_THROWS(" #expr "): nothing thrown"); \
  } while (0)

inline int check_summary() {
  int passed = check_detail::checks() - check_detail::failures();
  std::cout << passed << "/" << check_detail::checks() << " checks passed" << std::endl;
  return check_detail::failures() == 0 ? 0 : 1;
}
"""

FILES = {"CMakeLists.txt": CMAKE_LISTS, "tests/check.h": CHECK_H}

HOW = (
    "C++17. Do NOT write CMakeLists.txt or tests/check.h: the tool adds them. The build compiles every "
    "src/*.cpp into one library (src/main.cpp is ignored), with include/, src/ and tests/ on the include path, "
    "and builds each tests/*.cpp as its own test program with its own main(). Put declarations in include/*.h "
    "and code in src/*.cpp. Tests #include \"check.h\" and use CHECK(cond), CHECK_EQ(actual, expected) and "
    "CHECK_THROWS(expr), then end main() with 'return check_summary();'. Never use assert(), abort() or exit() in "
    "tests. Starter stubs must compile with no warnings-as-errors and return a harmless default (return {}; or "
    "return -1;), not throw. Only the standard library; code must build with GCC, Clang and MSVC (no "
    "<bits/stdc++.h>, no compiler extensions)."
)
