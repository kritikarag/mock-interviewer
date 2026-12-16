# Changelog

## 0.2.1

- Fixed: generating a C++ question could fail with "The tests did not run on the starter code". The extension now writes the CMake build file and a small test helper itself, so the AI only writes the code and tests. Works with Clang (macOS), GCC (Linux) and Visual Studio or MinGW (Windows).
- C++ shows as unavailable, with the reason, when CMake or a C++ compiler isn't installed.
- Windows: Python challenges work when Python is installed in a folder with spaces, and non-English text in questions no longer breaks saving files or talking to the AI.
- When a question can't be built, the message now shows the actual compiler error, and the full log is saved to `~/.mock-interviewer/generated/last-failure.log`.

## 0.2.0

- Question generator: choose a challenge type (practical coding, algorithms, debugging, code review), topics, language, difficulty and length, and the agent writes a new question. Its tests are run before you see it: they must fail on the starter code and pass on a hidden reference solution, and a draft that fails is sent back to be fixed.
- New interview panel: setup, question preview, a stage bar with the current goal, one conversation for the interviewer, hints and test results, a "Think aloud" mode, and a scorecard with "Practise this gap".
- Pause and resume, from the panel, the status bar or Ctrl+Alt+P. Paused time isn't counted and your challenge files close while paused. "Save and finish later" stores the interview so you can resume it after closing VS Code; every pause is also a save point.
- The "Start bug hunt round" command is replaced by "New interview". The bug-hunt repo flow is still available in the terminal (`mock-interviewer <repo>`).
- Challenges in Go, Rust, Java (Maven or Gradle) and C#/.NET: the test command is now detected automatically, and passing and failing tests are counted from `go test`, `cargo test`, Maven, Gradle and `dotnet test` output, so the interviewer can tell when you're making progress.

## 0.1.0

- First release: the debugging round, with timed stages, think-aloud notes, a struggle detector, a four-level hint ladder, a spoiler guard, and a graded scorecard with a cross-session gap profile.
- Works with any language model available in VS Code (Copilot, your own API key, custom endpoints, local models).
