"""Test only: a Python that can jump the interview clock, so a 45-minute real interview can be tested in a few minutes.
usage: python jump_clock.py DIR   makes DIR/python (use it as mockInterviewer.pythonPath). Write seconds to DIR/offset to
jump ahead: the core's time.time() is the real time plus that number."""
import os, stat, sys
from pathlib import Path
d = Path(sys.argv[1]).resolve(); (d / "site").mkdir(parents=True, exist_ok=True)
(d / "offset").write_text("0")
(d / "site" / "sitecustomize.py").write_text(
    "import time\n_real = time.time\n_f = " + repr(str(d / "offset")) + "\n"
    "def _now():\n    try: return _real() + float(open(_f).read() or 0)\n    except (OSError, ValueError): return _real()\n"
    "time.time = _now\n")
w = d / "python"
w.write_text(f'#!/bin/sh\nPYTHONPATH="{d}/site${{PYTHONPATH:+{os.pathsep}$PYTHONPATH}}" exec "{sys.executable}" "$@"\n')
w.chmod(w.stat().st_mode | stat.S_IEXEC)
print(w)
