# Mock Interviewer

![Architecture](docs/images/architecture.png)

Agentic mock interviewer. Python core (`core/`) holds all agent logic; `extension/` is a thin VS Code shell.

- Tests: `cd core && python -m pytest -q`
- Terminal: `cd core && pip install -e ".[anthropic]" && mock-interviewer <bug-hunt-repo>`
- VS Code: build with `cd extension && npm install && npx vsce package`, install the `.vsix` (Extensions view → … → Install from VSIX), open your bug-hunt repo, and run "Mock Interviewer: Start bug hunt round"

The full build write-up, step by step: [docs/LEARNING-LOG.md](docs/LEARNING-LOG.md).
