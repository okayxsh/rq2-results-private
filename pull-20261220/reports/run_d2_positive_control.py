#!/usr/bin/env python3
"""D2 positive-control diagnostic (PRE_M6_DECISION_RULES ?5). Out-of-archive diagnostic runner.

Runs at most 6 episodes (one per family) on worker g1, FULL library, same model/digest/thinking mode/
iteration cap/action limit as the pilot; only change is the approved explicit instruction appended to
the user message. Stops at first infrastructure failure or first episode without a successful skill_view.
Separate run_id d2-20261217-1, labelled DIAGNOSTIC; no scientific estimates.
"""
import hashlib, importlib.util, json, os, sys, time, traceback
from pathlib import Path

WS = Path("/home/researcher/rq2-staging/deploy/rq2-workspace")
REPORTS = Path("/home/researcher/rq2-staging/reports")
INSTR_PATH = REPORTS / "D2_POSITIVE_CONTROL_INSTRUCTION_2026-12-17.txt"
EXPECTED_INSTR_SHA = "25ac4e759ac0508a8810c13fa5386844eb140ca8c6054ecaa15a756b115196cf"
RUN_ID = "d2-20261217-1"
WORKER_ID = "g1"

sys.path.insert(0, str(WS / "src"))
from experiment import workers as W                      # noqa: E402
from pilot import isolation as ISO                       # noqa: E402
from pilot.model_adapter import CallRecorder             # noqa: E402
from production.stage_backend import StageBackend        # noqa: E402
from production.backends import ProductionBackend        # noqa: E402
from pilot.outcomes import INFRA_OUTCOMES                # noqa: E402


def main():
    instr_bytes = INSTR_PATH.read_bytes()
    ih = hashlib.sha256(instr_bytes).hexdigest()
    if ih != EXPECTED_INSTR_SHA:
        raise SystemExit(f"instruction hash mismatch: {ih} != {EXPECTED_INSTR_SHA}")
    instruction = instr_bytes.decode("utf-8").strip()
    reg_path = WS / "manifests" / "RQ2_APPROVALS.json"
    reg = json.loads(reg_path.read_text(encoding="utf-8"))
    if not any(a.get("id") == "APPROVAL-20261217-7" and a.get("area") == "pilot-positive-control-diagnostic" for a in reg.get("approvals", [])):
        raise SystemExit("APPROVAL-20261217-7 missing from register")
    wc = json.loads((WS / "workers.json").read_text(encoding="utf-8"))
    w = next(x for x in wc["workers"] if x["worker_id"] == WORKER_ID)
    deploy = json.loads((WS / "deploy.json").read_text(encoding="utf-8"))
    deploy["rq1_endpoints"] = wc["rq1"]["endpoints"]
    pilot = json.loads((WS / "runtime" / "pilot-configs" / "university-pilot.json").read_text(encoding="utf-8"))
    # g1 must be unloaded (we must not touch g0)
    port = ISO.parse_endpoint(w["endpoint"])["port"]
    import urllib.request
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ps", timeout=10) as r:
        ps = json.loads(r.read().decode("utf-8"))
    if ps.get("models"):
        raise SystemExit(f"g1 port {port} already has a model loaded; D2 needs a fresh first load")

    out = WS / "runtime" / "diagnostics" / RUN_ID
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"diagnostic out dir exists and is non-empty: {out}")
    out.mkdir(parents=True, exist_ok=True)

    be = StageBackend(WS, w, deploy, reg, stage="valuation")
    perr = be.preflight_errors()
    if perr:
        print(json.dumps({"preflight_errors": perr[:10]}, indent=1))
        raise SystemExit(3)

    spec = importlib.util.spec_from_file_location("run_gate_d2", WS / "scripts" / "pilot" / "run_gate.py")
    RG = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(RG)
    RG.RUNTIME = out / "rt"
    RG.HOME, RG.PARK, RG.CWD, RG.USER = (RG.RUNTIME / x for x in ("home", "parking", "cwd", "user"))
    cfg = {**pilot, "run_id": RUN_ID}
    RG.setup_runtime(cfg, be.endpoint)
    u = ISO.parse_endpoint(w["endpoint"])
    from pilot.model_adapter import NetworkPolicy
    NetworkPolicy([(u["host"], u["port"])], ISO.prohibited_socket_addresses({"isolation": {"prohibited_endpoints": wc["rq1"]["endpoints"]}})).install()
    st = RG.hermes_stack(out)
    # D2 approved prompt text: append the exact instruction to the native user message
    orig_umf = st.DR.user_message_for

    def d2_user_message(start):
        return orig_umf(start) + "\n" + instruction

    st.DR.user_message_for = d2_user_message
    bridge = be.bridge(out / "env-logs")
    b = pilot["budgets"]
    tasks = pilot["pilot_tasks"]
    specs = RG.episode_specs(cfg, st, "D2", tasks, action_limit=b["g4_action_limit"], max_iterations=b["g4_max_iterations"], real=True)
    if len(specs) > 6:
        raise SystemExit("more than 6 D2 episodes requested")
    ckpt = st.DR.PilotCheckpoint(out / "checkpoint.json")
    results, stop = [], None
    for sp in specs:
        perr = ProductionBackend.pre_episode_errors(be)
        if perr:
            stop = {"reason": "pre_episode_guard", "errors": perr[:5], "episode": sp.episode_id}
            break
        t0 = time.time()
        try:
            res = st.DR.run_pilot_episode(sp, bridge=bridge, conditions=st.cond, skill_usage=st.su, clock_cls=st.VirtualClock,
                                          out_dir=out / "episodes", ckpt=ckpt, cwd=str(RG.CWD), endpoint=be.endpoint,
                                          recorder=CallRecorder(), model_label=be.model_label, data_class="DIAGNOSTIC (positive control; not natural use; scientific_use prohibited)",
                                          main_factory=None, skills_root=RG.HOME / "skills", library_guard=st.guard)
        except Exception:
            traceback.print_exc()
            stop = {"reason": "exception", "episode": sp.episode_id}
            break
        wall = round(time.time() - t0, 3)
        term = res["verified_outcome"]["termination_reason"]
        viewed = res.get("skills_viewed") or []
        listed = res.get("skills_listed")
        print(json.dumps({"episode": sp.episode_id, "env_task_id": sp.env_task_id, "termination": term,
                          "success": res["verified_outcome"]["success"], "skills_listed": listed,
                          "skills_viewed": viewed, "wall_seconds": wall}, ensure_ascii=False), flush=True)
        results.append({"episode_id": sp.episode_id, "env_task_id": sp.env_task_id, "termination": term,
                        "success": res["verified_outcome"]["success"], "skills_listed": listed,
                        "skills_viewed": viewed, "wall_seconds": wall})
        if term in INFRA_OUTCOMES:
            stop = {"reason": "infrastructure_failure", "episode": sp.episode_id, "termination": term}
            break
        if not viewed:
            stop = {"reason": "no_successful_skill_view", "episode": sp.episode_id}
            break
    summary = {"run_id": RUN_ID, "diagnostic_only": True, "scientific_use": "prohibited",
               "worker": WORKER_ID, "endpoint": w["endpoint"], "gpu_uuid": w["gpu_uuid"],
               "instruction_sha256": ih, "episodes": results, "stop": stop,
               "verdict": "PASS" if (stop is None and len(results) == 6 and all(r["skills_viewed"] for r in results)) else "STOPPED"}
    (out / "D2_SUMMARY.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=1, ensure_ascii=False), flush=True)
    return 0 if summary["verdict"] == "PASS" else 2


if __name__ == "__main__":
    sys.exit(main())
