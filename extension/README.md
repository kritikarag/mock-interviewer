# Mock Interviewer

**Practise real technical interviews inside VS Code.** Pick what you want to practise, and an AI interviewer writes a fresh question for you, runs a timed interview while you code in your own editor, gives hints only when you're stuck, and grades you at the end with specific, evidence-based feedback.

![Setup, question preview, interview, pause and scorecard](https://raw.githubusercontent.com/kritikarag/mock-interviewer/main/extension/images/flow.png)

## Why use it

Practice sites test whether your code passes. Real interviews also test how you get there: whether you ask the right questions, plan before you code, test your own work, and explain your thinking under time pressure. Mock Interviewer practises all of that, in the editor you'll actually use.

## What you can practise

| Challenge type | What you do | Stages |
| --- | --- | --- |
| **Practical coding** | Build a small, realistic feature against tests | Clarify, Plan, Implement, Test, Explain |
| **Algorithms** | Solve a data structures problem, with complexity in focus | Clarify, Plan, Implement, Test, Explain |
| **Debugging** | Find and fix a bug planted in a small codebase | Understand, Hypothesize, Fix, Explain |
| **Code review** | Review a pull request and find the planted issues | Read, Find issues, Suggest, Wrap up |

Choose up to three **topics** (arrays and strings, hash maps, graphs, dynamic programming, caching, concurrency, APIs and HTTP, SQL, async and queues, testing) or describe your own, then pick a **language** (Python, TypeScript, JavaScript, Go, Rust, Java, C++), **difficulty** and **length** (30, 45 or 60 minutes).

## How it works

1. **A question written for you, and checked.** The AI writes the problem, starter code, tests and a hidden reference solution. Before you see anything, the tests are run: they must fail on the starter code and pass on the reference. If they don't, the question is sent back and fixed automatically.
2. **A timed interview in your editor.** `PROBLEM.md` and the starter file open in VS Code. The panel shows the current stage, its goal and its clock. Going over time is flagged, never cut off.
3. **An interviewer that behaves like one.** Talk to it, or switch to **Think aloud** for notes it reads as you work. Type, or click the mic and just speak: VS Code’s dictation turns your voice into text. It can answer out loud too, so a session feels like a phone screen: turn on hands-free and it listens again as soon as it stops talking. It asks follow-up questions, pushes back on weak reasoning, and stays quiet while you code.
4. **Hints only when you need them.** After 10 minutes without progress, or the same test failure three times, it offers a hint. Hints go one step at a time: a nudge, the concept, the approach, and only then the exact line. It's never allowed to paste the answer.
5. **Pause any time.** Click pause or press **Ctrl+Alt+P** (Cmd+Alt+P on Mac). The clock stops, the interviewer goes quiet, and your files close so a pause can't become extra thinking time. **Save and finish later** keeps the whole interview, so you can resume it even after closing VS Code.
6. **A scorecard with evidence.** Hidden tests you never saw run on your final code, like on real interview platforms, and the scorecard shows which passed. A separate AI model grades each part of the round from 1 to 4 and backs every score with what you actually did. It remembers your recurring weak spots across sessions, and **Practise this gap** writes your next question to target the weakest one.

## Getting started

1. Install the extension, and make sure you have Python 3.10+ and a language model in VS Code (see Requirements).
2. Open the **Mock Interviewer** view in the activity bar, or run **Mock Interviewer: New interview** from the Command Palette.
3. Choose your challenge type, topics, language, difficulty and length, and click **Generate question**.
4. Check the preview and click **Start interview**. If a folder is open, the question is created in `mock-interviews/` inside it; otherwise in `~/.mock-interviewer/workspaces/`.
5. Work as you would in a real interview. Click **Done: go to …** when you finish each stage, and **Finish and grade** at the end.

## Commands and shortcuts

| Command | Shortcut |
| --- | --- |
| Mock Interviewer: New interview | |
| Mock Interviewer: Pause or resume | Ctrl+Alt+P (Cmd+Alt+P) |
| Mock Interviewer: Run tests | Ctrl+Alt+T (Cmd+Alt+T) |
| Mock Interviewer: End session and grade | |
| Mock Interviewer: Choose model | |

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
