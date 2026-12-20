# RQ2 staging read-only check: summary (2026-12-15, 11:10 +04)

Nothing was started, loaded, installed, deleted or edited. No Ollama server was contacted, and no RQ1 folder, environment, tmux session or port was touched.

| Item | Result |
|---|---|
| Host | DESKTOP-AIPC-02 (WSL2), user `researcher` |
| GPU count | 4 × NVIDIA RTX 5000 Ada Generation, 32760 MiB each, driver 581.42 |
| Free memory per GPU | GPU0 32054 MiB · GPU1 32077 MiB · GPU2 31887 MiB · GPU3 32014 MiB |
| GPUs in use | Memory used: GPU0 24 MiB, GPU1 0 MiB, GPU2 191 MiB, GPU3 64 MiB. The only GPU process listed is `/Xwayland` (PID 26, graphics, not compute) on all four GPUs. No compute process is listed. |
| Ollama | v0.40.13 installed. Model store is `/usr/share/ollama/.ollama/models`. `~/.ollama/models` exists but has no manifests. |
| gemma4:12b manifest | **Present** (`registry.ollama.ai/library/gemma4/12b`). Also present: `nomic-embed-text:latest`, `qwen2.5:latest`. |
| Python 3.14 | **Present**: Python 3.14.4 (`python3`) and `/usr/bin/python3.14`. `py` is not present. |
| uv | **Present**: uv 0.13.6 at `~/.local/bin/uv` |
| Free disk (home filesystem) | 913 GB available of 1007 GB (5% used) |
| RAM | 503 GiB total, 452 GiB free |
| Clone hash match | **Yes.** `rq2/main` HEAD = `a30063cf2f83a2150e90283d77c3d8b7cedcad61`. Tag `rq2-prep-2026-12-15` resolves to the same commit. |
| Archive hash | **Archive not yet copied.** No `rq2-deploy-*.zip` in `~/rq2-staging/`. No checksum was computed. |

## Unexpected or needs a look

1. **No RQ1 compute process is visible on the GPUs.** You said RQ1 is running until about 16 Dec. `nvidia-smi` shows no CUDA compute process and only about 215 MiB used across all GPUs. It may be running in a different context (for example a different host, a container namespace that hides PIDs, or CPU-only). Please confirm before anything is scheduled on these GPUs.
2. **Two Ollama store locations.** The models are under `/usr/share/ollama/.ollama/models`, not `~/.ollama/models`. Any RQ2 step should point at the correct one.
3. **Archive missing.** The `rq2-deploy-*.zip` has not been copied to `~/rq2-staging/`, so its checksum cannot be checked yet.

Nothing has been built. I'm waiting for your go-ahead before any environment is built.

## Files saved in ~/rq2-staging/reports/
- 01-host.txt
- 02-nvidia-smi-full.txt, 02-gpu-query.csv, 02-gpu-apps.csv
- 03-ollama-readonly.txt, 03-ollama-manifests.txt
- 04-python.txt
- 07-summary.md

The clone is at `~/rq2-staging/repo`.
