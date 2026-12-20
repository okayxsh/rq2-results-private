#!/usr/bin/env python3
"""Disclosed Python 3.14 compatibility patch for installed TextWorld 1.7.0.

textworld/envs/pddl/textgen/__init__.py EvalSymbol.derive does:
    locals().update(context["variables"])
    value = eval(self.expression)
On Python 3.14, locals() update no longer affects eval name lookup, so grammar
evaluation raises NameError (e.g. name 'r' is not defined) on every ALFWorld reset.
Patch: evaluate with the variables as explicit locals mapping.
"""
import hashlib, importlib.util, shutil, sys
from pathlib import Path

REPORTS = Path("/home/researcher/rq2-staging/reports")
spec = importlib.util.find_spec("textworld")
if spec is None or not spec.origin:
    raise SystemExit("textworld not importable")
root = Path(spec.origin).parent
p = root / "envs" / "pddl" / "textgen" / "__init__.py"
if not p.is_file():
    raise SystemExit(f"missing {p}")
raw = p.read_text(encoding="utf-8")
orig_hash = hashlib.sha256(p.read_bytes()).hexdigest()
old = '        locals().update(context["variables"])\n        value = eval(self.expression)\n'
new = '        value = eval(self.expression, {}, dict(context["variables"]))\n'
if new in raw and old not in raw:
    print("already patched; sha256", orig_hash)
    sys.exit(0)
if old not in raw:
    raise SystemExit("expected TextWorld lines not found; aborting without changes")
REPORTS.mkdir(parents=True, exist_ok=True)
shutil.copyfile(p, REPORTS / "textworld_textgen_init.orig.py")
p.write_text(raw.replace(old, new, 1), encoding="utf-8")
new_hash = hashlib.sha256(p.read_bytes()).hexdigest()
note = f"""RQ2 TextWorld Python 3.14 compatibility patch, 2026-12-17 (Yash, researcher).

The ALFWorld adapter start failed on every pilot episode with NameError name 'r' is not defined.
Traceback: textworld/envs/pddl/textgen/__init__.py line 97, EvalSymbol.derive:
    locals().update(context["variables"])
    value = eval(self.expression)
On Python 3.14 locals().update() no longer affects eval() name lookup. The frozen deploy archive is unchanged.
Patch applied to the installed venv copy of TextWorld 1.7.0 ({p}):
    value = eval(self.expression, {{}}, dict(context["variables"]))
Original file sha256: {orig_hash}
Patched file sha256:  {new_hash}
Original copy kept at {REPORTS / 'textworld_textgen_init.orig.py'} (sha256 {orig_hash}).
This is an environment compatibility amendment (like python-dotenv/psutil) and must be disclosed.
"""
note_p = REPORTS / "TEXTWORLD_PY314_PATCH_DECISION_2026-12-17.txt"
note_p.write_text(note, encoding="utf-8")
print("patched:", p)
print("original sha256:", orig_hash)
print("patched  sha256:", new_hash)
print("note sha256:", hashlib.sha256(note_p.read_bytes()).hexdigest())
