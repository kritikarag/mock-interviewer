"""usage: gen.py OUTDIR LANGUAGE KIND TOPIC DIFFICULTY MINUTES [ROUND FIELD]
ROUND and FIELD are catalogue ids (core/mockinterviewer/formats/catalog.json), e.g. ml_coding ml."""
import json, sys, time, traceback
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fakeext import Ext
out = Path(sys.argv[1]); lang, kind, topic, diff, minutes = sys.argv[2:7]
round_id, field_id = (sys.argv[7:9] + ["", ""])[:2]
out.mkdir(parents=True, exist_ok=True)
for f in out.glob("*"):
    if f.is_file(): f.unlink()
ext = Ext(out / "bridge", out / "home", out / "events.jsonl")
res = {"language": lang, "kind": kind}
try:
    langs = ext.call("languages.list"); res["available"] = [l for l in langs if l["name"] == lang]
    t = time.time()
    prev = ext.call("challenge.generate", {"kind": kind, "language": lang, "topics": [topic], "difficulty": diff,
                                           "minutes": int(minutes), "workspaceRoot": str(out / "ws"),
                                           "round": round_id, "field": field_id})
    res.update(ok=True, preview=prev, seconds=round(time.time() - t))
except Exception as e:
    res.update(ok=False, error=str(e)); traceback.print_exc()
res["requests"] = len(list((out / "bridge").glob("req-*.json")))
(out / "result.json").write_text(json.dumps(res, indent=1))
(out / "bridge" / "DONE").write_text("")
ext.close()
print(json.dumps(res, indent=1)[:1500])
