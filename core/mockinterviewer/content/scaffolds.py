"""Build files and test layout for generated challenges, per language.

The model writes only code and tests. Every build or project file a language
needs (CMakeLists.txt, package.json, go.mod, Cargo.toml, pom.xml) is written by
the tool, so a small mistake in one of them can't stop the starter building on
every attempt. Each language's HOW text tells the model exactly where files go.

C++ was the first case. Letting the model write CMakeLists.txt was the weak spot: one missing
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

CPP_FILES = {"CMakeLists.txt": CMAKE_LISTS, "tests/check.h": CHECK_H}

CPP_HOW = (
    "C++17. Do NOT write CMakeLists.txt or tests/check.h: the tool adds them. The build compiles every "
    "src/*.cpp into one library (src/main.cpp is ignored), with include/, src/ and tests/ on the include path, "
    "and builds each tests/*.cpp as its own test program with its own main(). Put declarations in include/*.h "
    "and code in src/*.cpp. Tests #include \"check.h\" and use CHECK(cond), CHECK_EQ(actual, expected) and "
    "CHECK_THROWS(expr), then end main() with 'return check_summary();'. Never use assert(), abort() or exit() in "
    "tests. Starter stubs must compile with no warnings-as-errors and return a harmless default (return {}; or "
    "return -1;), not throw. Only the standard library; code must build with GCC, Clang and MSVC (no "
    "<bits/stdc++.h>, no compiler extensions)."
)


# ---- Python -----------------------------------------------------------------------

PYTHON_HOW = (
    "Python 3.10+, standard library only. Put the code in one or more modules at the top level of the folder "
    "(for example inventory.py) and the tests in files named test_*.py, also at the top level, using unittest "
    "(class ...(unittest.TestCase) with test_* methods) and importing the module by name "
    "(from inventory import Inventory). No pytest, no __main__ guards needed, no packages or src/ folder. "
    "Starter stubs raise NotImplementedError or return a placeholder value."
)

# ---- JavaScript and TypeScript (Node's built-in test runner) ----------------------

PACKAGE_JSON = """{
  "name": "challenge",
  "private": true,
  "type": "module",
  "scripts": { "test": "node --test" }
}
"""

JS_HOW = (
    "Modern JavaScript as ES modules, no npm dependencies. Do NOT write package.json: the tool adds one with "
    "\"type\": \"module\". Put code in src/*.js (for example src/rateLimiter.js) using export, and tests in "
    "test/*.test.js using 'import { test } from \"node:test\";' and 'import assert from \"node:assert/strict\";'. "
    "Import code with relative paths that include the extension: import { RateLimiter } from \"../src/rateLimiter.js\". "
    "No require(), no Jest/Mocha APIs (describe/it are allowed only when imported from node:test). Starter stubs "
    "throw new Error(\"not implemented\") or return a placeholder."
)

TS_HOW = (
    "TypeScript run directly by Node 22.18+ (type stripping), no npm dependencies and no tsconfig. Do NOT write "
    "package.json: the tool adds one with \"type\": \"module\". Put code in src/*.ts and tests in test/*.test.ts "
    "using 'import { test } from \"node:test\";' and 'import assert from \"node:assert/strict\";'. Relative imports "
    "MUST include the .ts extension (import { Cache } from \"../src/cache.ts\"), and type-only imports must use "
    "'import type'. Only erasable syntax: no enum, no namespace, no constructor parameter properties "
    "(constructor(private x: number)), no decorators. Starter stubs throw new Error(\"not implemented\") or "
    "return a placeholder."
)

# ---- Go ---------------------------------------------------------------------------

GO_MOD = "module challenge\n\ngo 1.21\n"

GO_HOW = (
    "Go 1.21+, standard library only. Do NOT write go.mod: the tool adds 'module challenge'. Put every .go file "
    "at the top level of the folder in 'package challenge' (no subfolders, no main package). Tests are *_test.go "
    "files in the same package using the testing package (func TestXxx(t *testing.T)); table-driven tests with "
    "t.Run are welcome. Starter stubs must compile: no unused imports or variables (use _ = x if needed), and return "
    "zero values or panic(\"not implemented\")."
)

# ---- Rust -------------------------------------------------------------------------

CARGO_TOML = """[package]
name = "challenge"
version = "0.1.0"
edition = "2021"

[lib]
path = "src/lib.rs"

[dependencies]
"""

RUST_HOW = (
    "Rust 2021, standard library only. Do NOT write Cargo.toml: the tool adds a library crate named challenge. "
    "Put the code in src/lib.rs (more modules under src/ are fine, declared with mod in lib.rs) with pub items, and "
    "the tests in tests/*.rs integration test files that 'use challenge::...;'. Do NOT put #[cfg(test)] tests in "
    "src/: the reference solution must not touch test code. Starter stubs must compile: prefix unused parameters "
    "with _ and use todo!() or return a placeholder."
)

# ---- Java (Maven) -----------------------------------------------------------------

POM_XML = """<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0"
         xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
         xsi:schemaLocation="http://maven.apache.org/POM/4.0.0 https://maven.apache.org/xsd/maven-4.0.0.xsd">
  <modelVersion>4.0.0</modelVersion>
  <groupId>challenge</groupId>
  <artifactId>challenge</artifactId>
  <version>1.0</version>
  <properties>
    <maven.compiler.release>17</maven.compiler.release>
    <project.build.sourceEncoding>UTF-8</project.build.sourceEncoding>
  </properties>
  <dependencies>
    <dependency>
      <groupId>org.junit.jupiter</groupId>
      <artifactId>junit-jupiter</artifactId>
      <version>5.10.2</version>
      <scope>test</scope>
    </dependency>
  </dependencies>
  <build>
    <plugins>
      <!-- Pinned: older Maven (e.g. 3.8 from apt) defaults to compiler 3.1, which ignores release 17. -->
      <plugin>
        <groupId>org.apache.maven.plugins</groupId>
        <artifactId>maven-compiler-plugin</artifactId>
        <version>3.13.0</version>
      </plugin>
      <plugin>
        <groupId>org.apache.maven.plugins</groupId>
        <artifactId>maven-surefire-plugin</artifactId>
        <version>3.2.5</version>
      </plugin>
    </plugins>
  </build>
</project>
"""

JAVA_HOW = (
    "Java 17, JUnit Jupiter 5 only. Do NOT write pom.xml: the tool adds one. Use package 'challenge': code in "
    "src/main/java/challenge/*.java and tests in src/test/java/challenge/*Test.java (class names end in Test) with "
    "'import org.junit.jupiter.api.Test;' and 'import static org.junit.jupiter.api.Assertions.*;'. No other "
    "libraries (no AssertJ, Mockito, Lombok). Starter stubs throw new UnsupportedOperationException(\"not "
    "implemented\") or return a placeholder."
)
