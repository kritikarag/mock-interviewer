# Changelog

## 0.5.1

- The setup screen shows only rounds you can take now. Rounds that weren't built yet (system design, SQL, notebooks, incident investigation and others) no longer appear as "Coming soon".
- Fixed: on the project scorecard, the tick beside a claim that matched your code was invisible.

## 0.5.0

- Voice first. A new setup choice, **How you'll answer**, is set to **Talk** by default. The interviewer reads each question aloud, the mic opens when it finishes, and your answer sends by itself when you pause. A short countdown shows first, with **Wait, I'm not done** and **Send now**. Choose **Type** to read and type as before; the mic still works any time.
- Talk mode applies to that interview only and doesn't change your saved voice settings. The pause length is a setting (Mock Interviewer > Voice: Send After Pause, 3 seconds by default; 0 sends only when you click the mic).
- While the interviewer talks: **Skip** stops it and lets you answer, and **Repeat** says the question again from the start.
- Listening uses the free **VS Code Speech** extension, which runs on your computer. If it isn't installed, Talk mode offers to install it with one click, or to type instead.
- The "Speak here" editor is now plain text, so VS Code no longer opens a Markdown preview beside it.
- New round in every field: **Grill me on my project**. Pick the folder open in VS Code (private projects work) or paste a public GitHub link, and say which part you built. It reads your code first, skipping dependencies, build output, binaries and secrets (.env files, keys, and anything that looks like a password or token is blanked out before the model sees it).
- You see **What I understood** about your project before you start, and can correct it. The round goes pitch, architecture, decisions, code walk-through, what breaks, what you'd change. When the interviewer asks about code, that file opens beside the panel with the lines highlighted.
- It checks what you say against the code: say "every request has a timeout" and it looks. The scorecard adds **What you said vs what the code shows**. Your project is never changed: the round's own files are kept in the extension's folder.

## 0.4.1

- Building a question now shows one progress bar instead of every internal step, and the ready screen no longer lists files or how the question was checked. The checks still run.
- Titles and descriptions no longer give the answer away. A debugging question tells you what goes wrong, not what the bug is, and a draft that names its own bug is rewritten before you see it.

## 0.4.0

- New **Real interview** option for the Algorithms and Practical coding rounds. Practice stays the default and works as before.
- You get the problem in a sentence or two, after introductions. The interviewer holds the details until you ask, and each one you uncover is noted on the problem page.
- The clock counts down and ends the round: 5 minutes of introductions, then coding, then 5 minutes for your questions. When coding time is over your code is locked, and only what you had by then is graded.
- No hint button. The interviewer nudges you after a few minutes without progress, and gives you a second part if you finish early.
- Choose whether you can run your code. It starts as Off. When it's allowed, you get no tests and write your own.
- **Something came up** stops the clock. The break is noted on the scorecard and doesn't lower your score.
- The scorecard gives a hire decision, four scores, and which hidden details you asked about or missed.

## 0.3.0

- Every kind of interview, not just coding. The setup screen now starts with the interview type: software engineering, system design, machine learning / AI, data engineering, cybersecurity, data science, frontend, DevOps / SRE, behavioural, or any other role you describe in your own words. Each type offers its own rounds and topics.
- New **Concepts deep dive** round for every field: the interviewer asks one question at a time and follows up on your answers, like a technical phone screen. No code. The questions, follow-ups and what a strong answer covers are written fresh for your field and level, and kept hidden from you.
- New **Behavioural** round: three questions about real past work, with follow-ups until the interviewer knows what you did and what came of it.
- New code rounds: **Secure code review** (cybersecurity), **ML coding** (implement an algorithm or metric from scratch) and **Pipeline coding** (data engineering). Frontend code rounds use JavaScript or TypeScript.
- Rounds that need a new workspace (whiteboard system design, SQL, ML practical, incident investigation) are listed as Coming soon.
- Hidden grading tests, like on real interview platforms. Every new question comes with 4 to 6 extra tests you never see: other edge cases, boundaries and big inputs. They're checked before you get the question (they must pass on the reference solution) and kept out of your workspace. The preview and the interview show how many there are.
- When you finish, they run on your final code and the scorecard shows "4 of 6 passed", with what each one checked. Open a failed one to see what your code returned. If your code no longer fits the starter's interface (say a renamed function), the scorecard says so. The grader uses them as the main evidence for correctness and testing, and failed ones feed **Practise this gap**.
- Works in every language, on Windows, macOS and Linux. Code review rounds have no hidden tests.

## 0.2.5

- The interviewer talks back: it reads its replies and hints aloud, and announces each new stage. It turns on by itself the first time you use the mic; the speaker button next to Pause turns it off and sets the speed and voice.
- Hands-free: turn it on in the speaker menu and the mic starts listening as soon as the interviewer stops talking, like a real call.
- Click the mic while the interviewer is talking to cut in. Pausing stops it mid-sentence, and "Play again" under any reply reads it once more.
- Uses the voices already on your computer: nothing is sent anywhere. On macOS and Windows that's the system's voices; on Linux, espeak-ng or speech-dispatcher if the panel has no voices of its own. Code in a reply isn't read out; it says to look at the panel instead.

## 0.2.4

- Clearer questions. Every problem now follows a set layout: context, the task, the exact function signature or interface, 2 or 3 worked examples (input, output and a step-by-step explanation you can trace by hand), constraints and notes. Debugging questions read like a real bug report, with expected and actual values. Every worked example is also one of the tests, so its answer is guaranteed right.
- The problem opens rendered (headings, examples, code) beside your code, instead of as raw Markdown.

## 0.2.3

- Speak instead of typing: a mic button next to the message box. In **Talk** mode, what you say appears in the box as you speak; click the mic again to send it. In **Think aloud** mode, each pause adds what you said to your notes while you keep talking. Pausing the interview stops listening and keeps your words unsent. Uses VS Code's own dictation (on-device after a one-time download; some systems need the free "VS Code Speech" extension), shown in a small "Speak here" editor beside your code.

## 0.2.2

Every feature was tested with a real AI model and real toolchains this time (see `tools/e2e`).

- Fixed: questions in other languages could fail with "The tests did not run on the starter code". The extension now writes the project and build files for every language itself (package.json, go.mod, Cargo.toml, pom.xml, CMakeLists.txt), and the AI only writes code and tests. Common layout mistakes are caught and sent back to the AI with a clear explanation.
- Fixed: generating a code review question crashed after the question was written.
- Fixed: after "Save and finish later", the pause screen stayed on top of the setup screen and blocked every button.
- Fixed: the hint counter didn't go up when you took a hint.
- Fixed: when the interviewer said something while also looking at your code or giving a hint, those words were lost.
- Fixed: an interviewer reply could appear after the scorecard if you finished while it was still answering.
- Java and C++ test results now show how many tests pass and fail (Java showed nothing when all passed; C++ counted whole test programs instead of checks).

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
