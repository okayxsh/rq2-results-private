#!/usr/bin/env python3
"""rq2-confirmatory-1 (exp-r3) analysis driver, version r3c. NOT RUN BY THE AUTHOR; review before use.

Mirrors ExperimentE.export_results (src/experiment/controller_e.py:201-259) step by step, with these differences:
  1. RA.analyse also receives lineage_errors=require_experimental_lineage(...) (rq2_analysis.py:181 calls it per plan).
  2. The calls in export_results that write into the workspace are omitted (listed in OMISSIONS below).
  3. Every write goes to OUT. Nothing is written under stages/, states/ or the FREEZE.json stamp.
  4. r3b: the experiment is built with deploy="deploy.json" (resolved against the workspace by rq2ctl._deploy).
  5. r3c: rq2_analysis.cr is wrapped at run time. Only a call that passes strata (the floorplan-stratified
     sensitivity, rq2_analysis.py:640) that raises AnalysisError "spans several strata" is answered with a
     placeholder dict {estimate: None, ci: None, note: ...}. Every other call, and every stratified call that does
     not raise, goes to the original function unchanged. Each substitution is recorded in driver_notes.json in OUT.

A write guard stays installed for the whole run. It refuses any write outside OUT, and allows
mkdir/makedirs only on directories that already exist (a no-op). StateBuilder -> StateStore.__init__ needs that.
"""
import argparse
import builtins
import csv
import importlib.util
import io
import json
import os
import pathlib
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # no __pycache__ anywhere, same as rq2ctl.py

HOME = Path.home()
WS = HOME / "rq2-staging/deploy-amend/rq2-workspace"
OUT = HOME / "rq2-staging/analysis-r3c-driver-out"
EXP_JSON = "runtime/approved-configs/experiment.json"  # the --experiment argument rq2ctl takes
ROOT_REL = "runtime/exp-r3"                             # experiment root; ExperimentE dir = root/experiments/<id>
RQ2CTL = WS / "scripts/m7e/rq2ctl.py"

OMISSIONS = [
    "controller_e.py:228  d = self._sdir('analysis')             (stages/analysis path, not needed)",
    "controller_e.py:229  d.mkdir(parents=True, exist_ok=True)   (creates stages/analysis)",
    "controller_e.py:230-231 atomic_write(d / PF.STAMP, ...)     (writes FREEZE.json into stages/analysis)",
    "controller_e.py:248-249 archival-report.json                (cmd_export passes no archival argument)",
    "controller_e.py:258-259 return {'dir': ...}                  (replaced by OUT)",
]

# ---------------------------------------------------------------- write guard (installed before any workspace import)
WRITE_MODES = set("wax+")
_REAL = {"makedirs": os.makedirs, "mkdir": pathlib.Path.mkdir, "replace": os.replace, "open": builtins.open}


def _inside(p, base):
    try:
        Path(os.path.abspath(p)).relative_to(base)
        return True
    except ValueError:
        return False


def _refuse(what, p):
    raise RuntimeError(f"driver write guard refused {what}: {p}")


def _mkdir_allowed(p):
    return _inside(p, OUT) or Path(os.path.abspath(p)).is_dir()


def _g_makedirs(name, mode=0o777, exist_ok=False):
    if not _mkdir_allowed(name):
        _refuse("makedirs", name)
    return _REAL["makedirs"](name, mode, exist_ok)


def _g_mkdir(self, mode=0o777, parents=False, exist_ok=False):
    if not _mkdir_allowed(self):
        _refuse("mkdir", self)
    return _REAL["mkdir"](self, mode, parents, exist_ok)


def _g_replace(src, dst, *a, **k):
    if not _inside(dst, OUT):
        _refuse("replace", dst)
    return _REAL["replace"](src, dst, *a, **k)


def _g_open(file, mode="r", *a, **k):
    if set(str(mode)) & WRITE_MODES and not _inside(file, OUT):
        _refuse("open for write", file)
    return _REAL["open"](file, mode, *a, **k)


os.makedirs = _g_makedirs
pathlib.Path.mkdir = _g_mkdir
os.replace = _g_replace
builtins.open = _g_open
io.open = _g_open

# ---------------------------------------------------------------- imports (the workspace is read, never written)
sys.path[:0] = [str(WS / "src"), str(WS)]
from analysis import rq2_analysis as RA  # noqa: E402
from analysis.rq2_analysis import load_committed  # noqa: E402
from corpus.state_manifest import canonical_bytes, sha256_bytes  # noqa: E402
from evaluation import export as EX  # noqa: E402
from evaluation.provenance import require_experimental_lineage  # noqa: E402
from experiment.controller import STAGES, ExperimentError  # noqa: E402
from experiment.controller_e import BANNER, _svg, _tables  # noqa: E402
from production import protocol_freeze as PF  # noqa: E402
from streams.checkpoints import atomic_write, dumps  # noqa: E402

# ---------------------------------------------------------------- r3c: skip only the stratified call that cannot nest
_ORIG_CR = RA.cr
SKIPPED = []


def _cr_guarded(diffs, w, **kw):
    if kw.get("strata") is None:
        return _ORIG_CR(diffs, w, **kw)
    try:
        return _ORIG_CR(diffs, w, **kw)
    except RA.AnalysisError as e:
        msg = str(e)
        if "spans several strata" not in msg:
            raise
        SKIPPED.append({"strata": kw.get("strata"), "alpha": kw.get("alpha"), "kind": kw.get("kind", "CR1"),
                        "tasks": len(diffs), "error": msg})
        return {"estimate": None, "ci": None,
                "note": "SKIPPED by driver r3c: " + msg + ". Not computed; no stratified estimate exists for this contrast."}


RA.cr = _cr_guarded


def make_out():
    if OUT.exists():
        sys.exit(f"refusing to run: {OUT} already exists")
    _REAL["mkdir"](OUT, 0o777, True, False)


def build_experiment():
    spec = importlib.util.spec_from_file_location("rq2ctl_m7e", RQ2CTL)
    C = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(C)
    a = argparse.Namespace(experiment=EXP_JSON, root=ROOT_REL, deploy="deploy.json")
    return C._experiment(a)  # the same construction rq2ctl cmd_export uses


def lineage_fn(ex):
    # valuation plans use vcfg, heldout plans use hcfg (controller_e.py:180 eval_runner; :162 authorize_heldout)
    cfg_for = {"valuation": ex.vcfg, "heldout": ex.hcfg}
    recs = ex.records()

    def lineage(plan):
        return require_experimental_lineage(plan=plan, cfg=cfg_for[plan["kind"]], store=ex.b.store,
                                            records=recs, register=ex.register, main_factory=None)
    return lineage


def export(ex, analysis_cfg):
    att = ex._verify_freeze("analysis")                                   # controller_e.py:209
    st = ex.status()                                                      # controller_e.py:210
    pend = [s for s in STAGES if s != "analysis" and st["stages"][s]["status"] != "complete"]   # :211-212
    if pend:
        raise ExperimentError(f"export refused: stages not verified complete: {pend}")
    plans, rows = [], []
    for kind in ("valuation", "heldout"):                                 # controller_e.py:215
        plan = json.loads((ex._sdir(kind) / "plan.json").read_bytes())    # :216
        com = {r["unit_key"]: r for r in load_committed(ex._sdir(kind) / "run", plan)}   # :217
        if att is not None:                                               # :218
            rerr = PF.record_errors(com.values(), att)                    # :219
            if rerr:
                raise PF.FreezeRefused(f"export refused ({kind}): {rerr[0]}")   # :221
        plans.append(plan)                                                # :222
        rows += EX.rows(plan, com)["rows"]                                # :223
    rep = RA.analyse(rows, plans, analysis_cfg, register=ex.register,
                     lineage_errors=lineage_fn(ex))                       # :224 + lineage (driver addition)
    rep["inputs_sha256"] = ex.analysis_inputs_sha256()                    # :225
    rep["protocol_freeze"] = att                                          # :226
    synthetic = analysis_cfg.designation != "experimental"                # :227
    files = {}

    def put(name, data: bytes):                                           # :234-236, but into OUT
        atomic_write(OUT / name, data)
        files[name] = sha256_bytes(data)

    put("rows.jsonl", "".join(json.dumps(r, sort_keys=True, default=str) + "\n" for r in rows).encode("utf-8"))  # :237
    keys = ["plan_kind", "unit_id", "pair_id", "task_id", "family", "template", "floorplan", "seed",            # :238-239
            "condition_label", "replicate", "draw", "y", "outcome_class"]
    buf = io.StringIO(newline="")                                         # :240
    w = csv.writer(buf, lineterminator="\n")                              # :241
    w.writerow(keys + ["designation"])                                    # :242
    for r in rows:                                                        # :243
        w.writerow([r.get(k) for k in keys] + ["synthetic" if synthetic else "experimental"])   # :244
    put("rows.csv", buf.getvalue().encode("utf-8"))                       # :245
    put("tables.md", _tables(rep, synthetic).encode("utf-8"))             # :246
    put("figure-primary-contrasts.svg", _svg(rep, synthetic).encode("utf-8"))   # :247
    put("report.json", (json.dumps(rep, indent=1, default=str) + "\n").encode("utf-8"))   # :250
    comp = {"schema": "rq2-evidence-completeness-v1", "banner": BANNER if synthetic else None,           # :251-256
            "stages": {s: {k: v for k, v in st["stages"][s].items() if k in ("status", "done", "total")} for s in STAGES},
            "rows": len(rows), "committed_units": {p["kind"]: len(p["units"]) for p in plans},
            "missing_rows": sum(1 for r in RA.with_uncommitted(rows, plans) if r.get("y") is None),
            "inputs_sha256": rep["inputs_sha256"], "files": files, "protocol_freeze": att,
            "binding_sha256": sha256_bytes(canonical_bytes(ex.binding()))}
    put("COMPLETENESS.json", (json.dumps(comp, indent=1) + "\n").encode("utf-8"))                         # :257
    return {"dir": str(OUT), "files": files, "contrasts": sorted(rep["contrasts"]),
            "status_after": ex.stage_status("analysis")["status"]}        # :258-259; reflects the workspace (no stamp written)


def refused(msg):
    print(json.dumps({"refused": msg}, indent=1))
    return 3


def main():
    make_out()
    ex = build_experiment()
    try:
        cfg = RA.AnalysisConfig(json.loads((WS / ex.cfg.configs["analysis"]).read_text(encoding="utf-8")), ex.register)
        if cfg.designation != ex.cfg.designation:
            return refused("analysis configuration designation differs from the experiment's")
        r = export(ex, cfg)
    except (ExperimentError, RA.AnalysisError) as e:
        return refused(str(e)[:800])
    notes = {"driver": "analysis_driver_r3c.py", "omissions": OMISSIONS, "skipped_stratified_calls": SKIPPED,
             "skipped_count": len(SKIPPED)}
    atomic_write(OUT / "driver_notes.json", (json.dumps(notes, indent=1) + "\n").encode("utf-8"))
    r["driver_notes_skipped_count"] = len(SKIPPED)
    print(json.dumps(r, indent=1, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
