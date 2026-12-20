#!/usr/bin/env bash
set -u
WID="$1"
export PATH="$HOME/rq2-staging/bin:$HOME/rq2-staging/rq2-venv-uv/bin:$PATH"
export RQ2_PYTHON="$HOME/rq2-staging/rq2-venv-uv/bin/python"
cd "$HOME/rq2-staging/deploy-amend/rq2-workspace"
LOG="$HOME/rq2-staging/reports/val2-${WID}-20261218.log"
ERR="$HOME/rq2-staging/reports/val2-${WID}-20261218.err"
EXIT="$HOME/rq2-staging/reports/val2-${WID}-20261218.exit"
R="sh scripts/m7e/rq2.sh"
E="--experiment runtime/approved-configs/experiment.json --root runtime/exp"
while true; do
  out=$($R worker valuation $E --workers workers.json --deploy deploy.json --worker "$WID" --max-units 1 2>>"$ERR")
  code=$?
  printf '%s\n' "$out" >> "$LOG"
  if [ "$code" -ne 0 ]; then echo "worker_exit_$code" > "$EXIT"; exit 0; fi
  printf '%s\n' "$out" | $RQ2_PYTHON -c 'import sys,json; d=json.loads(sys.stdin.read()); r=d.get("result") or {}; sys.exit(0 if r.get("executed") else 3)' >/dev/null 2>&1
  rc=$?
  if [ "$rc" -ne 0 ]; then echo "loop_done_$rc" > "$EXIT"; exit 0; fi
done
