# Mock Interviewer

[![VS Code Marketplace](https://img.shields.io/visual-studio-marketplace/v/kritikarag.mock-interviewer?label=VS%20Code%20Marketplace&color=6d3df5)](https://marketplace.visualstudio.com/items?itemName=kritikarag.mock-interviewer)

**Practise real technical interviews inside VS Code.** Pick any kind of interview, or bring your own project. An AI interviewer writes a fresh question, talks it through with you out loud, watches you work in your own editor, and grades you at the end with evidence from what you did.

![Choosing a round, answering by voice, the project summary, and two scorecards](extension/images/features.png)

> **Which version has what:** this page describes version 0.5.1, the code in this repository. As of 24 December 2026 the Marketplace still has 0.2.4, so features marked **New** aren't in the Marketplace version yet. To try them now, [build the extension from source](#development).

## What you get

- **Every kind of interview.** **New** Ten interview types, from software engineering to cybersecurity, plus any other role you describe in your own words.
- **Grill me on my project.** **New** The interviewer reads your code, asks why you built it that way, and checks what you say against what the code does.
- **A spoken interview.** **New** The interviewer asks out loud, listens, and sends your answer when you pause. You can type instead at any time.
- **Real interview mode.** **New** A short problem you have to ask about, a clock that ends the round, and a hire decision.
- **Hidden tests.** **New** Extra tests you never see run on your final code, as on real interview platforms.
- **Questions that are checked first.** Code questions are run against a reference solution before you see them. They come in seven languages.
- **Hints in small steps**, only when you need them.
- **Pause, or save and finish later**, even after closing VS Code.
- **A scorecard with evidence**, and a next question aimed at your weakest spot.

## Why use it

Practice sites test whether your code passes. Real interviews also test how you get there: whether you ask the right questions, plan before you code, test your own work, and explain your thinking under time pressure. Mock Interviewer practises all of that, in the editor you already use.

## What you can practise

First pick an **interview type**, then a **round**:

| Interview type | Rounds |
| --- | --- |
| Software engineering | Practical coding, Algorithms, Debugging, Code review, Concepts deep dive, Behavioural, Grill me on my project |
| Frontend | Practical coding, Debugging, Concepts deep dive, Behavioural, Grill me on my project |
| Machine learning / AI | ML coding, Concepts deep dive, Behavioural, Grill me on my project |
| Data engineering | Pipeline coding, Concepts deep dive, Behavioural, Grill me on my project |
| Cybersecurity | Secure code review, Concepts deep dive, Behavioural, Grill me on my project |
| Data science | Concepts deep dive, Behavioural, Grill me on my project |
| DevOps / SRE | Concepts deep dive, Behavioural, Grill me on my project |
| System design | Concepts deep dive, Grill me on my project |
| Behavioural | Behavioural, Grill me on my project |
| Any other role, in your own words | Practical coding, Concepts deep dive, Behavioural, Grill me on my project |

What each round asks of you:

| Round | What you do |
| --- | --- |
| **Practical coding** | Build a small, realistic feature against tests |
| **Algorithms** | Solve a data structures problem, with complexity in focus |
| **Debugging** | Find and fix a bug planted in a small codebase |
| **Code review** | Review a pull request and find the planted issues |
| **Secure code review** **New** | Find the security vulnerabilities planted in a pull request |
| **ML coding** **New** | Implement an ML algorithm or metric from scratch in plain Python |
| **Pipeline coding** **New** | Clean, validate and combine messy records in Python |
| **Concepts deep dive** **New** | Answer questions one at a time, with follow-ups, like a phone screen. No code |
| **Behavioural** **New** | Tell three real stories about your work, with follow-ups. No code |
| **Grill me on my project** **New** | Explain and defend code you wrote yourself |

Pick up to three **topics** for your field, or describe your own. Code rounds also ask for a **language**: Python, TypeScript, JavaScript, Go, Rust, Java or C++. Some rounds limit the choice; for example, ML coding is always Python. Then set the **difficulty** (easy, medium, hard), the **length** (30, 45 or 60 minutes) and a **strict or friendly** interviewer.

## How it works

1. **A question written for you, and checked.** The AI writes the problem with worked examples, starter code, tests and a hidden reference solution. In rounds where you write code, the tests must fail on the starter code and pass on the reference before you see the question. If they don't, it goes back to be fixed.
2. **A timed interview in your editor.** The problem opens beside your code. The panel shows the current stage, its goal and its clock. In practice mode, going over time is flagged but never cuts you off.
3. **An interviewer that follows up.** It asks questions, pushes back on weak reasoning, and stays quiet while you code. Switch to **Think aloud** to leave notes it reads as you work.
4. **Hints only when you need them.** It offers one after 10 minutes without progress, or when the same test failure comes up three times. Hints go one step at a time: a nudge, the concept, the approach, and only then the exact line.
5. **Pause any time.** The clock stops, the interviewer goes quiet, and your question files close so a pause can't become extra thinking time. **Save and finish later** keeps the whole interview.
6. **A scorecard with evidence.** A separate grading step scores each part of the round from 1 to 4 and backs every score with what you did. It remembers your weak spots across sessions, and **Practise this gap** writes your next question to target the weakest one.

### Grill me on my project **New**

Use the folder open in VS Code (private projects work) or paste a public GitHub link, and say which part you built. The interviewer reads the code and shows you **what it understood**, so you can correct it before you start.

The round covers your pitch, the architecture, your decisions, a code walk-through, what breaks, and what you'd change. When the interviewer asks about code, that file opens with the lines highlighted. If you say "every request has a timeout", it looks. The scorecard lists **what you said vs what the code shows**. Your project files are never changed.

### Talking to the interviewer **New**

Every round starts in **Talk** mode, like a call. The interviewer asks out loud, the mic opens when it finishes, and your answer sends when you pause. A short countdown shows first, with **Wait, I'm not done** if you were only thinking. **Skip** and **Repeat** work while it talks, and you can change its speed and voice.

Listening uses Microsoft's free VS Code Speech extension, and the panel offers to install it. Prefer to read and type? Choose **Type** under **How you'll answer**.

### Real interview mode **New**

Practice is the default. For **Algorithms** and **Practical coding** you can choose **Real interview** under **How should it run?**

- You get the problem in a sentence or two, and the interviewer holds back the details until you ask.
- The clock ends the round: 5 minutes of introductions, then coding, then 5 minutes for your questions.
- There's no hint button. The interviewer nudges you if you go quiet.
- You choose whether you can run your code. Either way you get no tests.
- The scorecard gives a hire decision and shows which hidden details you asked about or missed.

### Hidden tests **New**

Each question where you write code comes with 4 to 6 tests you never see, covering other edge cases and large inputs. They run on your final code when you finish. The scorecard shows which passed, what each one checked, and what your code returned when it failed. Code review rounds don't have them.

## Getting started

1. Install the extension, and make sure you have Python 3.10+ and a language model in VS Code (see [Requirements](#requirements)).
2. Open **Mock Interviewer** in the activity bar, or run **Mock Interviewer: New interview** from the Command Palette.
3. Choose the interview type, the round and your settings, then click **Generate question** (or **Read my project**).
4. Check the preview and click **Start interview**. If a folder is open, code questions are created in `mock-interviews/` inside it; otherwise in `~/.mock-interviewer/workspaces/`.
5. Work as you would in a real interview. Click **Done: go to …** after each stage, and **Finish and grade** at the end.

## Install

Search for **Mock Interviewer** in the VS Code Extensions view, or install it from the [VS Code Marketplace](https://marketplace.visualstudio.com/items?itemName=kritikarag.mock-interviewer).

## Requirements

- **VS Code 1.104 or newer.**
- **Python 3.10 or newer.** The interviewer's logic runs in Python. The extension uses the interpreter selected in the Python extension, or `python3` / `python` on your PATH. You can also set **Mock Interviewer: Python Path**.
- **The language's tools, to run tests.** Python works with the interpreter above. TypeScript and JavaScript need Node (22.18+ for TypeScript), Go needs `go`, Rust needs `cargo`, Java needs `mvn`, and C++ needs `cmake` and a compiler. Languages without their tools are greyed out on the setup screen.
- **For talking, the free VS Code Speech extension.** Only needed if you want to answer by voice.
- **For a public project link, Git.**
- **A language model in VS Code.** GitHub Copilot works out of the box. You can also add your own model (an API key for Anthropic, OpenAI, Gemini and others, a custom endpoint, or a local model) via **Chat: Manage Language Models**, then choose it with **Mock Interviewer: Choose model**. You can use a different model for the interviewer and for the grader, which also writes the questions.

## Commands and shortcuts

| Command | Shortcut |
| --- | --- |
| Mock Interviewer: New interview | |
| Mock Interviewer: Pause or resume | Ctrl+Alt+P (Cmd+Alt+P) |
| Mock Interviewer: Run tests | Ctrl+Alt+T (Cmd+Alt+T) |
| Mock Interviewer: End session and grade | |
| Mock Interviewer: Choose model | |

## Settings

| Setting | Default | What it does |
| --- | --- | --- |
| `mockInterviewer.pythonPath` | (auto) | Python 3.10+ to run the interviewer |
| `mockInterviewer.testCommand` | (from the question) | Overrides the command that runs a question's tests |
| `mockInterviewer.stuckMinutes` | `10` | Minutes without progress before a hint is offered |
| `mockInterviewer.style` | `strict` | `strict` or `friendly` interviewer |
| `mockInterviewer.voice.sendAfterPause` | `3` | In Talk mode, seconds of quiet before your answer sends. `0` sends only when you click the mic |
| `mockInterviewer.talkBack.enabled` | `false` | Read replies aloud outside Talk mode too. Turns on the first time you use the mic there |
| `mockInterviewer.talkBack.handsFree` | `false` | Start listening when the interviewer finishes, outside Talk mode too |
| `mockInterviewer.talkBack.rate` | `1` | How fast the interviewer talks, from 0.5 to 2 |
| `mockInterviewer.talkBack.voice` | (system default) | Name of the voice to use |
| `mockInterviewer.talkBack.engine` | `auto` | Where the voice comes from: `auto`, `panel` or `system` |

## Privacy

The extension has no server and no telemetry. These things go to the language model you chose, and nowhere else:

- **To write the question:** your settings, and your weak spot if you use **Practise this gap**.
- **During a session:** the question's code and problem statement, your changes, your test output, your notes and messages, and the reference solution.
- **For Grill me on my project:** the main files of your project, its recent commit messages, and any other file the interviewer opens during the round. Dependencies, build output, binaries and secret files such as `.env` are skipped, and values that look like passwords or tokens are blanked out first. That check looks for common patterns, so don't rely on it for a project with real secrets in the code.

A public project link is downloaded from the site that hosts it. The interviewer's voice comes from your computer, and VS Code Speech turns your voice into text on your computer.

Scorecards, your weak spots and the reference solutions are saved in `~/.mock-interviewer/`, outside your repo, so they're never committed by accident.

## How it's built

![Architecture](docs/images/architecture.png)

An agentic mock interviewer. The Python core (`core/`) holds all the agent logic: the question generator, the interviewer's agent loop and tools, the hint ladder, the struggle detector, the spoiler guard and the grader. `extension/` is a thin VS Code shell that shows the panel and passes model calls to whichever model you picked in VS Code.

| Part | Where |
| --- | --- |
| Question generator (draft, test, repair) | `core/mockinterviewer/content/generator.py` |
| Hidden tests | `core/mockinterviewer/content/hidden.py` |
| Project reader (picks files, skips secrets) | `core/mockinterviewer/content/project.py` |
| Interview types, rounds, stages and rubrics | `core/mockinterviewer/formats/` |
| Real interview mode | `core/mockinterviewer/formats/realistic.py` |
| Session, pause and save for later | `core/mockinterviewer/session.py`, `core/mockinterviewer/saved.py` |
| Interviewer agent loop and tools | `core/mockinterviewer/agent/` |
| VS Code panel, commands and voice | `extension/src/` |

How the first version was built, step by step: [docs/LEARNING-LOG.md](docs/LEARNING-LOG.md). What changed in each version: [extension/CHANGELOG.md](extension/CHANGELOG.md).

## Development

- Tests: `cd core && python -m pytest -q`
- Terminal mode (runs a bug-hunt repo): `cd core && pip install -e ".[anthropic]" && mock-interviewer <bug-hunt-repo>`
- Build the extension: `cd extension && npm install && npx vsce package`, then install the `.vsix` (Extensions view → … → Install from VSIX).
- Release: bump `version` in `extension/package.json`, then push a tag such as `v0.5.1`. The release workflow tests, builds, publishes to the Marketplace and attaches the `.vsix` to a GitHub release.
