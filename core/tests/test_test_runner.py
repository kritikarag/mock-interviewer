"""Test-command detection and pass/fail counting for each language's test runner."""
import pytest

from mockinterviewer.workspace.tests import _counts, detect_command, failure_signature


@pytest.mark.parametrize("files, expected", [
    ({"go.mod": "module x\n"}, "go test -v ./..."),
    ({"sum_test.go": "package x\n"}, "go test -v ./..."),
    ({"Cargo.toml": "[package]\n"}, "cargo test"),
    ({"pom.xml": "<project/>"}, "mvn -B -ntp test"),
    ({"pom.xml": "<project/>", "mvnw": ""}, "./mvnw -B -ntp test"),
    ({"build.gradle.kts": ""}, "gradle test"),
    ({"build.gradle": "", "gradlew": ""}, "./gradlew test"),
    ({"App.csproj": "<Project/>"}, "dotnet test"),
    ({"App.sln": ""}, "dotnet test"),
    ({"package.json": "{}"}, "npm test --silent"),
    ({"test_x.py": ""}, "python -m pytest -q"),
    ({"Makefile": "test:\n\tgo test ./...\n", "go.mod": ""}, "make test"),
    ({"notes.txt": ""}, None),
])
def test_detects_the_test_command(tmp_path, files, expected):
    for name, body in files.items():
        (tmp_path / name).write_text(body)
    assert detect_command(tmp_path) == expected


GO = """=== RUN   TestSum
--- PASS: TestSum (0.00s)
=== RUN   TestWindow
    window_test.go:14: got 3, want 4
--- FAIL: TestWindow (0.00s)
=== RUN   TestWindow/empty
    --- PASS: TestWindow/empty (0.00s)
FAIL
FAIL\texample.com/x\t0.004s
"""

CARGO = """running 3 tests
test a ... ok
test b ... FAILED
test c ... ok
test result: FAILED. 2 passed; 1 failed; 0 ignored; 0 measured; 0 filtered out

running 1 test
test result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out
"""

MAVEN = """[INFO] Tests run: 3, Failures: 1, Errors: 0, Skipped: 0, Time elapsed: 0.1 s -- in x.ATest
[INFO] Tests run: 2, Failures: 0, Errors: 1, Skipped: 0, Time elapsed: 0.1 s -- in x.BTest
[ERROR] Tests run: 5, Failures: 1, Errors: 1, Skipped: 1
"""

GRADLE = """WindowTest > emptyInput() FAILED
    org.opentest4j.AssertionFailedError at WindowTest.java:21
5 tests completed, 1 failed
"""

DOTNET_VSTEST = "Failed!  - Failed:     1, Passed:     2, Skipped:     0, Total:     3, Duration: 12 ms - App.Tests.dll (net9.0)"
DOTNET_MTP = "Test run summary: Failed!\n  total: 3\n  failed: 1\n  succeeded: 2\n  skipped: 0\n"


@pytest.mark.parametrize("output, expected", [
    (GO, (2, 1)),
    (CARGO, (3, 1)),
    (MAVEN, (2, 2)),   # 5 run, 1 failure + 1 error, 1 skipped
    (GRADLE, (4, 1)),
    (DOTNET_VSTEST, (2, 1)),
    (DOTNET_MTP, (2, 1)),
    ("===== 3 passed, 1 failed in 0.12s =====", (3, 1)),                # pytest
    ("Tests:       1 failed, 3 passed, 4 total", (3, 1)),              # jest
    ("75% tests passed, 1 tests failed out of 4", (3, 1)),             # ctest
    ("test_a ... ok\nFAIL: test_b\n----\nRan 4 tests in 0.002s\n\nFAILED (failures=1, errors=1)", (2, 2)),  # unittest
    ("Ran 3 tests in 0.001s\n\nOK", (3, 0)),                                                # unittest, green
    ("# tests 4\n# suites 0\n# pass 3\n# fail 1", (3, 1)),                                  # node --test (TAP)
    ("ℹ tests 4\nℹ pass 4\nℹ fail 0", (4, 0)),                                             # node --test (spec)
    ("nothing useful here", (0, 0)),
])
def test_counts_passes_and_failures(output, expected):
    assert _counts(output) == expected


def test_go_failure_signature_ignores_timing():
    a = failure_signature("--- FAIL: TestWindow (0.00s)")
    b = failure_signature("--- FAIL: TestWindow (0.13s)")
    assert a == b and "TestWindow" in a


def test_counts_cpp_checks_across_test_programs():
    from mockinterviewer.workspace.tests import _counts
    out = ("1: 3/5 checks passed\n2: 4/4 checks passed\n"
           "50% tests passed, 1 tests failed out of 2\n")
    assert _counts(out) == (7, 2)


def test_counts_a_cpp_program_that_crashed_before_its_summary():
    from mockinterviewer.workspace.tests import _counts
    out = "1: 4/4 checks passed\n2: Segmentation fault\n50% tests passed, 1 tests failed out of 2\n"
    assert _counts(out) == (4, 1)
