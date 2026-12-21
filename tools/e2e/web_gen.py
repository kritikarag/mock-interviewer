"""Generates questions through the running website, the way the page does (sign in, then the WebSocket).

Usage: python tools/e2e/web_gen.py URL CODE OUT "Language:kind:topic" ["Language:kind:topic" ...]
Each question's preview, progress events and timing go to OUT/<n>-<language>.json; a summary to OUT/gen-results.json.
The server should use MI_PROVIDER=bridge, so a real model answers (see MODEL_BRIEF.md).
"""
import asyncio
import json
import sys
import time
from pathlib import Path

import httpx
import websockets


async def run(url: str, code: str, out: Path, specs: list[str]) -> int:
    out.mkdir(parents=True, exist_ok=True)
    r = httpx.post(url + "/api/login", json={"name": "e2e", "code": code})
    r.raise_for_status()
    cookie = "; ".join(f"{k}={v}" for k, v in r.cookies.items())
    ws_url = url.replace("http", "ws", 1) + "/api/ws"
    results = []
    async with websockets.connect(ws_url, additional_headers={"Cookie": cookie}, max_size=None, ping_interval=None) as ws:
        for n, item in enumerate(specs, 1):
            language, kind, topic = item.split(":", 2)
            req = {"id": n, "method": "generate", "params": {"kind": kind, "language": language, "customTopic": topic,
                                                             "difficulty": "easy", "minutes": 30}}
            t0 = time.time()
            await ws.send(json.dumps(req))
            events, reply = [], None
            while reply is None:
                msg = json.loads(await ws.recv())
                if "event" in msg:
                    events.append(msg["event"])
                    if msg["event"].get("type") == "gen":
                        e = msg["event"]
                        print(f"  [{language}] step {e['step']} {e['status']} {e.get('detail', '')[:100]}", flush=True)
                elif msg.get("id") == n:
                    reply = msg
            # The page must never show retry or pass/fail counts: only "active"/"done", and no detail on the test checks.
            leaks = [e for e in events if e.get("type") == "gen"
                     and (e["status"] not in ("active", "done") or (e["step"] in (1, 2) and e.get("detail")))]
            ok = "result" in reply and not leaks
            res = {"language": language, "kind": kind, "topic": topic, "ok": ok, "seconds": round(time.time() - t0),
                   "drafts": sum(1 for e in events if e.get("type") == "gen" and e["step"] == 0 and e["status"] == "active"),
                   "leaks": leaks,
                   "title": reply.get("result", {}).get("title"), "error": reply.get("error")}
            (out / f"{n}-{language}.json").write_text(json.dumps({**res, "reply": reply, "events": events}, indent=1))
            print(("PASS " if ok else "FAIL ") + json.dumps(res), flush=True)
            results.append(res)
    (out / "gen-results.json").write_text(json.dumps(results, indent=1))
    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(run(sys.argv[1].rstrip("/"), sys.argv[2], Path(sys.argv[3]), sys.argv[4:])))
