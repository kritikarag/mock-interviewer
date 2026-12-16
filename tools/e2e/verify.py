import json, shutil, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "core"))
from mockinterviewer.content.generator import LANGUAGES
from mockinterviewer.workspace.tests import run_tests
for d in sorted(Path(sys.argv[1] if len(sys.argv) > 1 else "runs").iterdir()):
    r = json.loads((d / "result.json").read_text())
    if not r.get("ok") or r["kind"] == "review": continue
    ws = Path(r["preview"]["folder"]); cmd = LANGUAGES[r["language"]]["test_command"]
    ref = next((d / "home/.mock-interviewer/generated").glob("*/reference"))
    with tempfile.TemporaryDirectory() as t:
        t = Path(t) / "w"; shutil.copytree(ws, t)
        a = run_tests(t, cmd, 300)
        shutil.copytree(ref, t, dirs_exist_ok=True, copy_function=shutil.copyfile)
        b = run_tests(t, cmd, 300)
    print(f"{r['language']:10} stub: {a.passed} pass/{a.failed} fail exit={a.exit_code} | reference: {b.passed} pass/{b.failed} fail exit={b.exit_code}")
