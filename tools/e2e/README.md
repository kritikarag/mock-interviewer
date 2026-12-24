# End-to-end tests with a real model

The unit tests in `core/tests` use a scripted model. These scripts run the real
app with a **real** model and real toolchains, the way a user does.

The model answers through a folder (the "bridge"): the app writes each model
request to `req-NNNN.json` and waits for `resp-NNNN.json`. Anything that can
read a file and write one can be the model: a person, a script that calls an
API, or an AI agent following `MODEL_BRIEF.md`. `view.py BRIDGE` prints the
next request in readable form.

| Script | What it runs |
| --- | --- |
| `gen.py OUT LANGUAGE KIND TOPIC DIFFICULTY MINUTES [ROUND FIELD]` | Generates one question through the real Python core (JSON-RPC, like the extension does). |
| `verify.py RUNS_DIR` | Re-checks every generated question on its own: the tests fail on the starter and pass with the reference. |
| `session.py OUT LANGUAGE KIND TOPIC` | A whole interview: generate, chat, notes, hint, stages, run tests, pause, resume, save and finish later, restart, grade, scorecard, "practise this gap". Writes `report.json`. |
| `conversation.py OUT ROUND FIELD TOPIC [ROLE]` | A whole conversation round (concepts deep dive or behavioural): catalog, question plan, chat, hint, pause, save and resume after a restart, grade, "practise this gap". Also checks the brief never leaks a question and the interviewer never reads out a model answer. `canned_conversation.py` is a scripted model for the same flow (used by CI on every OS). |
| `ui_rounds.js` | The interview-type picker and conversation rounds in real VS Code: fields, rounds, Coming soon, language rules, an ML concepts round, a behavioural round for "any other role", and a secure code review. Same setup as `ui.js`. |
| `project.py OUT [LINK]` | "Grill me on my project" through the real core: writes a small job-queue service with a git history, secrets and a planted weakness, then runs a whole round with a real model, including a claim the code contradicts. With a public GitHub LINK it clones the repo and checks only the question plan. |
| `ui_project.js` | The same round in real VS Code: the setup choices, the link check, the "What I understood" preview with a correction, files opening with lines highlighted, and the scorecard's claims. Open code-server on a project folder (WS). |
| `realistic.py OUT [Python\|JavaScript]` | A whole real interview (short problem, details on request, clock, nudge, part 2, break, save and resume, hire decision) with a scripted model. `jump_clock.py` moves the core's clock, so it takes seconds. Used by CI on every OS. |
| `ui.js` | The real extension in real VS Code (code-server) in Chromium: every screen, button, command and shortcut. Needs `bridge-lm/` installed as an extension (it adds a "Bridge" language model that answers through the bridge folder). Set `OUT` and `WS`; start code-server with `BRIDGE=$OUT/bridge` and `HOME=$OUT/home`. |
| `hidden_check.py` | Hidden grading tests on this machine's toolchains, every language, no model needed: real-model questions saved in `hidden_fixtures/` go through the generator's checks, then the end-of-interview run on solved, flawed and renamed candidate code. Runs on Windows, macOS and Linux in `.github/workflows/hidden-tests.yml`. |
| `question_screens.js` | The building and ready screens in real VS Code: one progress bar, no internal steps or files, a title that does not name the bug, and the question still opens on start. Setup as for `ui.js`. |
| `hidden_ui.js` | Hidden tests in real VS Code: the building step, the preview and interview counts, and the scorecard's hidden-test block after a real model grades. Setup as for `ui.js`, plus `FLAWED_FILE` and `FLAWED_PATH` (the candidate's code to write). |

Results of the last full run are in the pull request that added this folder.

`voice_first.js` checks Talk mode ("How you'll answer") in real VS Code: the interviewer talks from the first question, the VS Code Speech check and install button, the mic opening after each question, sending after a pause with a countdown, "Wait, I'm not done", Skip, Repeat, and pausing. Set `ROUND` and `FIELD` (for example `Concepts deep dive` and `Machine learning`) to run it on a conversation round with a real model. Same setup as `talkback.js`.

`voice.js` checks the mic button the same way, with `canned_model.py` answering (it tests the plumbing, not the model). It types into the "Speak here" editor in place of real speech, because a browser test has no microphone.
