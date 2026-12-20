#!/usr/bin/env python3
"""Run U3 concurrency stages 1, 2, 4 with fresh RQ2 Ollama servers before each stage."""
import json, os, signal, subprocess, sys, time, urllib.request
from pathlib import Path

HOME = Path("/home/researcher")
STAGING = HOME / "rq2-staging"
WS = STAGING / "deploy" / "rq2-workspace"
REPORTS = STAGING / "reports"
VENV = STAGING / "rq2-venv-uv"
WRAP = STAGING / "bin"
MODELS = STAGING / "models"
HARNESS = WS / "tools" / "m6_concurrency_harness_wsl.py"
WORKERS = [
    ("g0", "GPU-abcef0b3-26d3-76e3-803d-3b02f302378f", 11601),
    ("g1", "GPU-001d5ed1-f005-1dcc-4b7a-da592a4f6739", 11602),
    ("g2", "GPU-0a794a6f-f689-5523-376f-5c9fe552d1df", 11603),
    ("g3", "GPU-92ff4f48-1718-ebfd-6c66-5bf5c9e90bde", 11604),
]


def listener_pids(port):
    inodes = set()
    for fn in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            for ln in Path(fn).read_text().splitlines()[1:]:
                parts = ln.split()
                if len(parts) > 9 and parts[3] == "0A" and int(parts[1].rsplit(":", 1)[1], 16) == port:
                    inodes.add(parts[9])
        except OSError:
            pass
    pids = set()
    if not inodes:
        return pids
    for d in Path("/proc").iterdir():
        if not d.name.isdigit():
            continue
        try:
            for fd in (d / "fd").iterdir():
                link = os.readlink(fd)
                if link.startswith("socket:[") and link[8:-1] in inodes:
                    pids.add(int(d.name))
                    break
        except OSError:
            pass
    return pids


def descendants(pid):
    kids = {}
    for d in Path("/proc").iterdir():
        if d.name.isdigit():
            try:
                ppid = int((d / "stat").read_text().rsplit(")", 1)[1].split()[1])
                kids.setdefault(ppid, []).append(int(d.name))
            except (OSError, ValueError, IndexError):
                pass
    out, todo = [], [pid]
    while todo:
        x = todo.pop()
        out.append(x)
        todo += kids.get(x, [])
    return out


def stop_servers():
    targets = set()
    for _wid, _uuid, port in WORKERS:
        for pid in listener_pids(port):
            targets.add(pid)
            try:
                targets.update(descendants(pid))
            except Exception:
                pass
    for pid in sorted(targets):
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    deadline = time.time() + 20
    while time.time() < deadline:
        alive = any(listener_pids(port) for _wid, _uuid, port in WORKERS)
        if not alive:
            break
        time.sleep(0.5)
    # any descendants that outlived the server
    for pid in sorted(targets):
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    for wid, _uuid, _port in WORKERS:
        subprocess.run(["tmux", "kill-session", "-t", f"rq2-ollama-{wid}"], capture_output=True)
    deadline = time.time() + 10
    while time.time() < deadline:
        if not any(listener_pids(port) for _wid, _uuid, port in WORKERS):
            break
        time.sleep(0.5)
    for _wid, _uuid, port in WORKERS:
        for pid in listener_pids(port):
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    # wait until GPU memory has drained back to idle before restarting (binding-and-delta needs <1 GiB before load)
    deadline = time.time() + 60
    while time.time() < deadline:
        try:
            out = subprocess.run(["/usr/lib/wsl/lib/nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                                 capture_output=True, text=True, timeout=15)
            vals = [int(x.strip()) for x in out.stdout.splitlines() if x.strip().isdigit()]
            if vals and all(v <= 1024 for v in vals):
                break
        except Exception:
            break
        time.sleep(1)
    time.sleep(1)


def get(port, path, timeout=5):
    with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def start_servers():
    for wid, uuid, port in WORKERS:
        logdir = WS / "runtime" / "workers" / wid
        logdir.mkdir(parents=True, exist_ok=True)
        cmd = (f"CUDA_VISIBLE_DEVICES={uuid} CUDA_DEVICE_ORDER=PCI_BUS_ID OLLAMA_MODELS={MODELS}/{wid} "
               f"OLLAMA_HOST=127.0.0.1:{port} OLLAMA_NUM_PARALLEL=1 OLLAMA_CONTEXT_LENGTH=65536 "
               f"OLLAMA_KEEP_ALIVE=24h OLLAMA_MAX_LOADED_MODELS=1 ollama serve > {logdir}/ollama.log 2>&1")
        subprocess.run(["tmux", "new-session", "-d", "-s", f"rq2-ollama-{wid}", cmd], check=True)
    deadline = time.time() + 90
    for wid, uuid, port in WORKERS:
        ok = False
        while time.time() < deadline:
            try:
                v = get(port, "/api/version")
                tags = get(port, "/api/tags")
                ps = get(port, "/api/ps")
                if v.get("version") and any(m.get("name") == "gemma4:12b" for m in tags.get("models", [])) and not ps.get("models"):
                    ok = True
                    break
            except Exception:
                pass
            time.sleep(1)
        if not ok:
            raise SystemExit(f"server {wid} on {port} failed to start/verify")
        print(f"server {wid} up on {port}; no model loaded", flush=True)


def main():
    os.makedirs(REPORTS, exist_ok=True)
    env = os.environ.copy()
    env["PATH"] = f"{WRAP}:{VENV / 'bin'}:{env.get('PATH', '')}"
    env["RQ2_PYTHON"] = str(VENV / "bin" / "python")
    for stage in (1, 2, 4):
        run_id = f"conc-20261217-v3-t{stage}"
        run_dir = WS / "runtime" / "m6-concurrency" / run_id
        if run_dir.exists():
            raise SystemExit(f"run dir exists: {run_dir}")
        print(f"=== resetting servers before stage {stage} ===", flush=True)
        stop_servers()
        start_servers()
        logp = REPORTS / f"{run_id}.log"
        cmd = [str(VENV / "bin" / "python"), "-E", "-B", str(HARNESS), "run",
               "--workers", "workers.json", "--deploy", "deploy.json",
               "--pilot-config", "runtime/pilot-configs/university-pilot.json",
               "--run-id", run_id, "--stages", str(stage)]
        print(f"=== running stage {stage} ({run_id}) ===", flush=True)
        with open(logp, "w", encoding="utf-8") as f:
            p = subprocess.run(cmd, cwd=WS, env=env, stdout=f, stderr=subprocess.STDOUT)
        print(f"stage {stage} exit {p.returncode}", flush=True)
        if p.returncode != 0:
            print(logp.read_text(), flush=True)
            print(f"STAGE_{stage}_FAILED", flush=True)
            raise SystemExit(p.returncode)
        vpath = run_dir / f"stage-{stage}" / "verdict.json"
        print(vpath.read_text() if vpath.exists() else "verdict.json missing", flush=True)
    # summarize timings and contention
    secs = {}
    for stage in (1, 2, 4):
        run_id = f"conc-20261217-v3-t{stage}"
        for wid, _uuid, _port in WORKERS[:stage]:
            p = WS / "runtime" / "m6-concurrency" / run_id / f"stage-{stage}" / wid / "records.jsonl"
            if not p.exists():
                continue
            for line in p.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                r = json.loads(line)
                if "task" in r and "seconds" in r:
                    secs.setdefault(stage, {}).setdefault(r["task"], []).append(r["seconds"])
    import importlib.util
    spec = importlib.util.spec_from_file_location("h", HARNESS)
    h = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(h)
    c = {str(n): h.contention(secs, n) for n in secs if n != 1 and 1 in secs}
    out = {"seconds_per_task": {str(k): {t: sum(v) / len(v) for t, v in d.items()} for k, d in secs.items()}, "contention": c}
    (REPORTS / "U3-contention-summary.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps(out, indent=1), flush=True)
    print("U3_ALL_DONE", flush=True)


if __name__ == "__main__":
    main()
