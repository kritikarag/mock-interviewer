# Mock Interviewer

Practise coding interviews inside VS Code with an AI interviewer that writes the question, watches you work and grades you.

- **A fresh question every time.** Pick a challenge type (practical coding, algorithms, debugging or code review), up to three topics or your own, a language, difficulty and length. The agent writes the problem, starter code and tests, then checks them before you see anything: the tests must fail on the starter code and pass on a hidden reference solution.
- **Timed stages.** Clarify, plan, implement, test, explain (each type has its own). Going over budget is flagged, never cut off.
- **Pause and resume.** Pause any time from the panel, the status bar or Ctrl+Alt+P (Cmd+Alt+P on Mac). The clock stops, the interviewer goes quiet and your challenge files close until you resume. Paused time never counts. From the pause screen, **Save and finish later** keeps the whole interview (clock, chat, notes, hints) on disk; resume it from the setup screen, even after closing VS Code.
- **Think aloud.** Switch the message box to "Think aloud" to write notes the interviewer reads, or talk to it directly.
- **Hints when you're stuck.** After 10 minutes without progress, or the same test failure three times, it offers a hint. Hints go one level at a time: a nudge, the concept, the approach, then the exact line.
- **A graded scorecard.** A separate model scores you on the round's rubric with evidence for each score, tracks recurring gaps across sessions, and can write your next question to target your weakest one.

## Getting started

1. Open the **Mock Interviewer** view in the activity bar (or run **Mock Interviewer: New interview**).
2. Choose the type, topics, language, difficulty and length, then click **Generate question**.
3. Check the preview and click **Start interview**. `PROBLEM.md` and the starter file open in the editor. If a folder is open, the question goes in `mock-interviews/` inside it; otherwise in `~/.mock-interviewer/workspaces/`.
4. Work as you normally would. Use the panel to talk, think aloud, run tests, take a hint, pause, and move between stages.
5. Click **Finish and grade** on the last stage (or **End early and grade**). The scorecard shows in the panel, and the full report opens beside your editor.

## Requirements

- **VS Code 1.104 or newer.**
- **Python 3.10 or newer.** The interviewer's logic runs in Python. The extension uses the interpreter selected in the Python extension, or `python3` / `python` on your PATH. You can also set **Mock Interviewer: Python Path**.
- **The language's tools, to run tests.** Python works with the interpreter above. TypeScript and JavaScript need Node (22.18+ for TypeScript), Go needs `go`, Rust needs `cargo`, Java needs `mvn`, and C++ needs `cmake` and a compiler. Languages without their tools are greyed out on the setup screen.
- **A language model in VS Code.** GitHub Copilot works out of the box. You can also add your own model (an API key for Anthropic, OpenAI, Gemini and others, a custom endpoint, or a local model) via **Chat: Manage Language Models**, then choose it with **Mock Interviewer: Choose model**. You can use a different model for the interviewer and for the grader, which also writes the questions.

## Privacy

The extension sends the following to the language model you chose: your question settings (to write the question), and during a session the challenge's code and problem statement, your changes (as a diff), your test output, your notes and chat messages, and the reference solution. Nothing is sent anywhere else. The extension has no server and no telemetry.

Scorecards, your gap profile and the reference solutions of generated questions are saved on your machine in `~/.mock-interviewer/`, outside your repo, so they're never committed by accident.

## Settings

| Setting | Default | What it does |
| --- | --- | --- |
| `mockInterviewer.pythonPath` | (auto) | Python 3.10+ to run the agent core |
| `mockInterviewer.testCommand` | (from the question) | Overrides the command that runs a question's tests |
| `mockInterviewer.stuckMinutes` | `10` | Minutes without progress before a hint is offered |
| `mockInterviewer.style` | `strict` | `strict` or `friendly` interviewer |

## How it's built

The interview logic is an open-source Python agent; this extension is a thin shell around it. Source and a step-by-step write-up: [github.com/kritikarag/mock-interviewer](https://github.com/kritikarag/mock-interviewer).
