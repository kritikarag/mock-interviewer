"""For the model: wait for the next unanswered request in a bridge folder and print it readably.
usage: python3 view.py BRIDGE_DIR [--timeout SECONDS]   (prints NONE if nothing arrives in time; DONE if driver finished)"""
import json, sys, time
from pathlib import Path
b = Path(sys.argv[1]); timeout = float(sys.argv[sys.argv.index("--timeout") + 1]) if "--timeout" in sys.argv else 240
t = time.time()
while True:
    open_reqs = [r for r in sorted(b.glob("req-*.json")) if not (b / r.name.replace("req-", "resp-")).exists()]
    if open_reqs: break
    if (b / "DONE").exists(): print("DONE"); sys.exit()
    if time.time() - t > timeout: print("NONE"); sys.exit()
    time.sleep(1)
r = open_reqs[0]; d = json.loads(r.read_text(encoding="utf-8"))
print(f"=== REQUEST {r.name}  (answer by writing {r.name.replace('req-', 'resp-')})  role={d.get('role')}")
print("=== SYSTEM PROMPT\n" + d["system"])
if d.get("tools"):
    print("=== TOOLS YOU MAY CALL")
    for t_ in d["tools"]: print(f"- {t_['name']}: {t_['description']}\n  input schema: {json.dumps(t_['inputSchema'])}")
print("=== CONVERSATION")
for m in d["messages"]:
    if m["role"] == "user": print(f"[user]\n{m['text']}")
    elif m["role"] == "assistant":
        print(f"[assistant]\n{m['text']}")
        for c in m.get("toolCalls", []): print(f"  -> tool call {c['id']} {c['name']} {json.dumps(c['input'])}")
    else:
        for x in m["results"]: print(f"[tool result for {x['id']}]\n{x['content']}")
print("=== END")
