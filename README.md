# Mock Interviewer

[![VS Code Marketplace](https://img.shields.io/visual-studio-marketplace/v/kritikarag.mock-interviewer?label=VS%20Code%20Marketplace&color=6d3df5)](https://marketplace.visualstudio.com/items?itemName=kritikarag.mock-interviewer)

**Practise real technical interviews inside VS Code.** Pick what you want to practise, and an AI interviewer writes a fresh question for you, runs a timed interview while you code in your own editor, gives hints only when you're stuck, and grades you at the end with specific, evidence-based feedback.

![Setup, question preview, interview, pause and scorecard](extension/images/flow.png)

## Why use it

Practice sites test whether your code passes. Real interviews also test how you get there: whether you ask the right questions, plan before you code, test your own work, and explain your thinking under time pressure. Mock Interviewer practises all of that, in the editor you'll actually use.

## What you can practise

First pick an **interview type**: software engineering, system design, machine learning / AI, data engineering, cybersecurity, data science, frontend, DevOps / SRE, behavioural, or **any other role** described in your own words. Then pick a **round**:

| Round | What you do | Offered for |
| --- | --- | --- |
| **Practical coding** | Build a small, realistic feature against tests | Software engineering, frontend, any role |
| **Algorithms** | Solve a data structures problem, with complexity in focus | Software engineering |
| **Debugging** | Find and fix a bug planted in a small codebase | Software engineering, frontend |
| **Code review** | Review a pull request and find the planted issues | Software engineering |
| **Secure code review** | Find the security vulnerabilities planted in a pull request | Cybersecurity |
| **ML coding** | Implement an ML algorithm or metric from scratch in Python | Machine learning / AI |
| **Pipeline coding** | Clean, validate and aggregate messy records in Python | Data engineering |
| **Concepts deep dive** | Answer questions one at a time, with follow-ups, like a phone screen. No code | Every field |
| **Behavioural** | Tell real stories about your work (situation, task, action, result) | Every field |
| **Grill me on my project** | Bring your own repo (the folder open in VS Code, or a public GitHub link). The interviewer reads the code first, opens files as it asks about them, and checks what you say against what the code does | Every field |

System design, ML system design, data modelling and threat modelling (on a built-in whiteboard), SQL, ML practical and incident investigation rounds are listed as **Coming soon**.

Choose up to three **topics** from the ones for your field, or describe your own. Code rounds also ask for a **language** (Python, TypeScript, JavaScript, Go, Rust, Java, C++; some rounds fix it, for example ML coding is Python). Then pick the **difficulty** and **length** (30, 45 or 60 minutes).

## How it works

1. **A question written for you, and checked.** The AI writes the problem, starter code, tests and a hidden reference solution. Before you see anything, the tests are run: they must fail on the starter code and pass on the reference. If they don't, the question is sent back and fixed automatically.
2. **A timed interview in your editor.** `PROBLEM.md` and the starter file open in VS Code. The panel shows the current stage, its goal and its clock. Going over time is flagged, never cut off.
3. **An interviewer you talk to.** By default the round runs like a call: the interviewer asks out loud, the mic opens when it finishes, and your answer sends when you pause (with a short countdown and **Wait, I'm not done**). **Skip** and **Repeat** work while it talks. Prefer typing? Pick **Type** in setup. Listening uses the free VS Code Speech extension, which runs on your computer; the panel offers to install it. Switch to **Think aloud** for notes it reads as you work. It asks follow-up questions, pushes back on weak reasoning, and stays quiet while you code.
4. **Hints only when you need them.** After 10 minutes without progress, or the same test failure three times, it offers a hint. Hints go one step at a time: a nudge, the concept, the approach, and only then the exact line. It's never allowed to paste the answer.
5. **Pause any time.** Click pause or press **Ctrl+Alt+P** (Cmd+Alt+P on Mac). The clock stops, the interviewer goes quiet, and your files close so a pause can't become extra thinking time. **Save and finish later** keeps the whole interview, so you can resume it even after closing VS Code.
6. **A scorecard with evidence.** Hidden tests you never saw run on your final code, like on real interview platforms, and the scorecard shows which passed. A separate AI model grades each part of the round from 1 to 4 and backs every score with what you actually did. It remembers your recurring weak spots across sessions, and **Practise this gap** writes your next question to target the weakest one.

**Real interview option.** Algorithms and Practical coding can also run the way they do on the day: a short problem you have to ask about, a clock that ends the round, nudges instead of a hint button, and a hire decision at the end. Choose it under **How should it run?**

## Getting started

1. Install the extension, and make sure you have Python 3.10+ and a language model in VS Code (see Requirements).
2. Open the **Mock Interviewer** view in the activity bar, or run **Mock Interviewer: New interview** from the Command Palette.
3. Choose the interview type and round, then topics, language (for code rounds), difficulty and length, and click **Generate question**.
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

## Install

Search for **Mock Interviewer** in the VS Code Extensions view, or install it from the [VS Code Marketplace](https://marketplace.visualstudio.com/items?itemName=kritikarag.mock-interviewer).

## Requirements

- **VS Code 1.104 or newer.**
- **Python 3.10 or newer.** The interviewer's logic runs in Python. The extension uses the interpreter selected in the Python extension, or `python3` / `python` on your PATH. You can also set **Mock Interviewer: Python Path**.
- **The language's tools, to run tests.** Python works with the interpreter above. TypeScript and JavaScript need Node (22.18+ for TypeScript), Go needs `go`, Rust needs `cargo`, Java needs `mvn`, and C++ needs `cmake` and a compiler. Languages without their tools are greyed out on the setup screen.
- **A language model in VS Code.** GitHub Copilot works out of the box. You can also add your own model (an API key for Anthropic, OpenAI, Gemini and others, a custom endpoint, or a local model) via **Chat: Manage Language Models**, then choose it with **Mock Interviewer: Choose model**. You can use a different model for the interviewer and for the grader, which also writes the questions.

## Privacy

The extension sends the following to the language model you chose: your question settings (to write the question), and during a session the challenge's code and problem statement, your changes (as a diff), your test output, your notes and chat messages, and the reference solution. Nothing is sent anywhere else. The extension has no server and no telemetry.

Scorecards, your gap profile and the reference solutions of generated questions are saved on your machine in `~/.mock-interviewer/`, outside your repo, so they're never committed by accident.

## How it's built

![Architecture](docs/images/architecture.png)

An agentic mock interviewer. The Python core (`core/`) holds all the agent logic: the question generator, the interviewer's agent loop and tools, the hint ladder, the struggle detector, the spoiler guard and the grader. `extension/` is a thin VS Code shell that shows the panel and passes model calls to whichever model you picked in VS Code.

| Part | Where |
| --- | --- |
| Question generator (draft, test, repair) | `core/mockinterviewer/content/generator.py` |
| Interview formats (stages, rubrics) | `core/mockinterviewer/formats/` |
| Session, pause and save for later | `core/mockinterviewer/session.py`, `core/mockinterviewer/saved.py` |
| Interviewer agent loop and tools | `core/mockinterviewer/agent/` |
| VS Code panel and commands | `extension/src/` |

The full build write-up, step by step: [docs/LEARNING-LOG.md](docs/LEARNING-LOG.md).

## Development

- Tests: `cd core && python -m pytest -q`
- Terminal mode (runs a bug-hunt repo): `cd core && pip install -e ".[anthropic]" && mock-interviewer <bug-hunt-repo>`
- Build the extension: `cd extension && npm install && npx vsce package`, then install the `.vsix` (Extensions view → … → Install from VSIX).
- Release: bump `version` in `extension/package.json`, then push a tag such as `v0.2.1`. The release workflow tests, builds, publishes to the Marketplace and attaches the `.vsix` to a GitHub release.
