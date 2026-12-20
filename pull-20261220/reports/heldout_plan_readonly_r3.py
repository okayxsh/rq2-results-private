#!/usr/bin/env python3
# READ-ONLY. Computes the held-out plan hash for runtime/exp-r3 in memory.
# Mirrors the three inputs of Experiment.plan("heldout") (records, tasks, catalog) and calls the same
# P.build_plan, but never calls ex.plan(), never creates a directory and never writes a file.
# StateStore.__init__ is bypassed because it creates states/ and staging/ under the store.
# Run with python -B so no bytecode is written.
import hashlib
import json
import os
import re
import sys
from pathlib import Path

WS = Path("/home/researcher/rq2-staging/deploy-amend/rq2-workspace")
ROOT_REL = "runtime/exp-r3"
EXP_CFG = "runtime/approved-configs/experiment.json"
HEX64 = re.compile(r"[0-9a-f]{64}")

sys.path.insert(0, str(WS / "scripts" / "m7e"))
import rq2ctl as R  # noqa: E402  module level defines constants and functions only (__main__ guard)

R.D.hermes_path()
from corpus import library_state as LS  # noqa: E402
from corpus.condition_builder import StateStore  # noqa: E402
from experiment.controller_e import ExperimentConfigE, ExperimentE  # noqa: E402
from production import protocol_freeze as PF  # noqa: E402
from evaluation import plan as P  # noqa: E402


def sha_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


reg, rerr = PF.read_register(WS)
if rerr:
    raise SystemExit(f"register unusable: {rerr[:4]}")
cfg = ExperimentConfigE(json.loads((WS / EXP_CFG).read_text(encoding="utf-8")), reg)
deploy = json.loads((WS / "deploy.json").read_text(encoding="utf-8"))
corpus = LS.Corpus.load(WS)
root = (WS / ROOT_REL).resolve()
store = StateStore.__new__(StateStore)  # bypass __init__ (it mkdirs)
store.root = (root / "m7a" / "store").resolve()
store.corpus = corpus


class _Builder:
    pass


builder = _Builder()
builder.store = store
ex = ExperimentE(WS, root, cfg, builder=builder, native=None, corpus=corpus, register=reg, deploy=deploy)

# the three inputs of plan("heldout"), in the same order
recs = ex.records()
tasks = ex._tasks("heldout")
catalog = ex.catalog("heldout")
plan = P.build_plan(ex.hcfg, tasks, catalog, recs)

hfile = cfg.tasks["heldout"]["file"]
task_sha = sha_file(WS / hfile)
deploy_ident = json.loads((WS / "deploy.json").read_text(encoding="utf-8"))["alfworld"]["expected_heldout_index_identity"]
stage_dir = ex.dir / "stages" / "heldout"

print("== computed in memory (not written anywhere)")
print("plan_sha256:", plan["plan_sha256"])
print("planned_units:", len(plan["units"]))
print("task_file:", hfile)
print("task_file_sha256:", task_sha)
print("deploy expected_heldout_index_identity:", deploy_ident)
print("heldout stage dir exists:", os.path.exists(stage_dir))

print("== stale A9 entries -12 and -13 (text printed verbatim)")
for entry in reg.get("approvals", []):
    if entry.get("id") in ("APPROVAL-20261218-12", "APPROVAL-20261218-13"):
        dec = entry.get("decision", "")
        print(entry["id"], "area:", entry.get("area"), "date:", entry.get("date"))
        print("  decision:", dec)
        print("  64-hex tokens in decision:", HEX64.findall(dec))
        print("  plan_sha256 match:", plan["plan_sha256"] in dec,
              "| task_file match:", task_sha in dec,
              "| identity match:", deploy_ident in dec)
