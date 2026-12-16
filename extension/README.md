# Mock Interviewer

Practise debugging interviews inside VS Code with an AI interviewer that watches you work.

- **Timed stages.** Understand, hypothesize, fix, explain. Each stage has a budget. Going over is flagged, never cut off.
- **Think aloud.** Type your reasoning in the notes box; the interviewer reads it and pushes back like a real one.
- **Hints when you're stuck.** After 10 minutes without progress, or the same test failure three times, it asks if you want a hint. Hints go one level at a time: a nudge, then the concept, then the approach, then the exact line.
- **A graded scorecard.** At the end, a separate model scores you on 8 dimensions with evidence for each, and tracks recurring gaps across sessions.

## Getting started

1. Open a repo of debugging challenges: one folder per challenge, each with failing tests. Optional: put the fixes on an `answer-key` branch so the interviewer can calibrate hints and check your fix.
2. Run **Mock Interviewer: Start bug hunt round** and pick a challenge.
3. Work as you normally would. Use the panel to talk, think aloud, run tests, and move between stages.
4. Click **End and grade**. The scorecard opens beside your editor.

## Requirements

- **VS Code 1.104 or newer.**
- **Python 3.10 or newer.** The interviewer's logic runs in Python. The extension uses the interpreter selected in the Python extension, or `python3` / `python` on your PATH. You can also set **Mock Interviewer: Python Path**.
- **A language model in VS Code.** GitHub Copilot works out of the box. You can also add your own model (an API key for Anthropic, OpenAI, Gemini and others, a custom endpoint, or a local model) via **Chat: Manage Language Models**, then choose it with **Mock Interviewer: Choose model**. You can use a different model for the interviewer and the grader.

## Privacy

During a session, the extension sends the following to the language model you chose: the challenge's code and problem statement, your changes (as a diff), your test output, your notes and chat messages, and, if present, the answer-key diff. Nothing is sent anywhere else. The extension has no server and no telemetry.

Scorecards and your gap profile are saved on your machine in `~/.mock-interviewer/`, outside your repo, so they're never committed by accident.

## Settings

| Setting | Default | What it does |
| --- | --- | --- |
| `mockInterviewer.pythonPath` | (auto) | Python 3.10+ to run the agent core |
| `mockInterviewer.testCommand` | (auto-detect) | Command that runs a challenge's tests. Auto-detects make, npm, Go, Cargo, Maven, Gradle, dotnet, pytest and CMake |
| `mockInterviewer.answerKeyBranch` | `answer-key` | Branch holding the fixes |
| `mockInterviewer.stuckMinutes` | `10` | Minutes without progress before a hint is offered |
| `mockInterviewer.style` | `strict` | `strict` or `friendly` interviewer |

## How it's built

The interview logic is an open-source Python agent; this extension is a thin shell around it. Source and a step-by-step write-up: [github.com/kritikarag/mock-interviewer](https://github.com/kritikarag/mock-interviewer).
