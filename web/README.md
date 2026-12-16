# Mock Interviewer website

The same interviewer as the VS Code extension, in the browser. It reuses the Python core in `../core`, so questions,
stages, hints, tests and grading behave the same. It's built for a small private group: everyone signs in with a
shared invite code and their name, and each person's interviews, saved sessions and gap profile are kept apart.

## Run it on your computer

You need Python 3.10+, Node 22.18+, and the toolchains for the languages you want (Go, Rust, Java 17 with Maven,
a C++ compiler with CMake). `python web/check_toolchains.py` tells you which ones work.

```bash
pip install fastapi "uvicorn[standard]" anthropic
cd web/frontend && npm ci && node build.mjs && cd ../..
export PYTHONPATH=core:web/server
export MI_ACCESS_CODE=pick-an-invite-code MI_SECRET=$(python -c "import secrets;print(secrets.token_hex(32))")
export ANTHROPIC_API_KEY=...   # your Claude API key
export MI_SECURE_COOKIE=0      # only for plain http://localhost
python -m mockweb              # http://localhost:8000
```

## Run it with Docker

The image has all 7 languages and runs interview code as a non-root user.

```bash
docker build -f web/Dockerfile -t mock-interviewer-web .
docker run -p 8080:8080 -v mi-data:/data \
  -e MI_ACCESS_CODE=... -e MI_SECRET=... -e ANTHROPIC_API_KEY=... mock-interviewer-web
```

## Put it online for friends (Fly.io)

`fly.toml` runs one 2 GB machine with a 1 GB volume for everyone's data, and stops the machine when nobody is using
it. From the repository root:

```bash
fly apps create <a-unique-name>          # and put the name in web/fly.toml
fly volumes create mi_data --size 1 --config web/fly.toml
fly secrets set MI_ACCESS_CODE=... MI_SECRET=... ANTHROPIC_API_KEY=... --config web/fly.toml
fly deploy . --config web/fly.toml --dockerfile web/Dockerfile
```

Share the `https://<a-unique-name>.fly.dev` link and the invite code with your friends.

## Settings

| Variable | What it does |
| --- | --- |
| `MI_ACCESS_CODE` | Invite code everyone signs in with. Required. |
| `MI_SECRET` | 16+ random characters used to sign the sign-in cookie. Required. Changing it signs everyone out. |
| `ANTHROPIC_API_KEY` | Claude API key. |
| `MI_MODEL` | Model, default `claude-sonnet-5-5`. `claude-haiku-5-5` is much cheaper. |
| `MI_PROVIDER` | `anthropic` (default) or `openai` for any OpenAI-compatible API (Groq, OpenRouter, Gemini, Ollama) with `OPENAI_BASE_URL`, `OPENAI_API_KEY` and `MI_MODEL`. |
| `MI_MONTHLY_LIMIT` | Questions each person can generate per month. Default 30, `0` for no limit. |
| `MI_MAX_JOBS` | Question generations and test runs at the same time, across everyone. Default 2. |
| `MI_DATA_DIR` | Where interviews and saved sessions are kept. `/data` in Docker. |
| `MI_SECURE_COOKIE` | `1` (default) sends the cookie over HTTPS only. Set `0` for plain http://localhost. |

## Tests

```bash
PYTHONPATH=core:web/server python -m pytest web/tests
```

`tools/e2e/web_ui.js` drives every screen in a real browser, and `tools/e2e/web_gen.py` generates a question in
each language through the running server.
