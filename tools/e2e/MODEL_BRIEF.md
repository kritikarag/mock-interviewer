You are playing the AI model inside an app called Mock Interviewer, so its developers can test the app with a real model.
The app sends you requests through a folder (the "bridge"). You answer each one exactly as the model would.

Loop:
1. Run: python3 tools/e2e/view.py BRIDGE --timeout 240
   It prints the next request: a system prompt, maybe a list of tools, and a conversation. Or it prints NONE
   (nothing yet: run it again) or DONE (the app finished: stop the loop).
2. Write your reply as JSON to the resp file it names (same folder), for example with a Python one-liner or heredoc:
   {"text": "<your reply text>", "toolCalls": [{"id": "call_1", "name": "<tool>", "input": {...}}]}
   toolCalls is optional; use only tools listed in that request, with a unique id per call.
   If the system prompt asks for a JSON object, put that JSON object (as a string) in "text".
   Make sure the file you write is valid JSON (write it from Python with json.dump to get the escaping right),
   and write it in one go: write to a .tmp file first and then rename it to the resp name. Never rewrite a resp file.
3. Go back to step 1.

Rules, so the test is honest:
- Answer only from what the request shows, like a model in a single reply. Do NOT run, compile or test any code you
  write before answering, and do NOT read the app's source code, its other files or other bridge folders.
- Follow the system prompt and the request faithfully; don't deliberately make mistakes, and don't work around the app.
- Don't edit anything except the resp files.
When you see DONE, read OUTDIR/result.json and report back: whether it succeeded, how many requests you answered,
and, for every request after the first, what the app complained about (quote the key lines).
