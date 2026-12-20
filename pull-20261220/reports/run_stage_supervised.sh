#!/usr/bin/env bash
# RQ2 supervised stage worker loop (operational tooling, outside the frozen archive).
# Usage: run_stage_supervised.sh <stage> <worker-id>
# Required env: RQ2_ROOT (run root, e.g. a NEW root), RQ2_TAG (log name tag)
# Optional env: RQ2_WS, RQ2_REPORTS, RQ2_CMD, RQ2_EXPERIMENT, RQ2_PYTHON, RQ2_MAX_DUP
# Behaviour per worker invocation (always --max-units 1):
#   exit 0, executed a unit      -> loop again
#   exit 0, nothing executed     -> stop, marker loop_done
#   exit 1 with DuplicateResult  -> log a D1 event, next call uses --recover (only after this
#                                   loop's own process died), loop again
#   exit 1 otherwise, exit 4, any other code -> stop, marker worker_exit_<code>. Never retried.
set -u
STAGE="${1:?stage}"; WID="${2:?worker id}"
: "${RQ2_ROOT:?set RQ2_ROOT explicitly}"; : "${RQ2_TAG:?set RQ2_TAG}"
WS="${RQ2_WS:-$HOME/rq2-staging/deploy-amend/rq2-workspace}"
REPORTS="${RQ2_REPORTS:-$HOME/rq2-staging/reports}"
R="${RQ2_CMD:-sh scripts/m7e/rq2.sh}"
EXPCFG="${RQ2_EXPERIMENT:-runtime/approved-configs/experiment.json}"
PY="${RQ2_PYTHON:-$HOME/rq2-staging/rq2-venv-uv/bin/python}"
MAXDUP="${RQ2_MAX_DUP:-200}"
export PATH="$HOME/rq2-staging/bin:$HOME/rq2-staging/rq2-venv-uv/bin:$PATH"
cd "$WS" || { echo "cannot cd $WS" >&2; exit 9; }
LOG="$REPORTS/${RQ2_TAG}-${WID}.log"; ERR="$REPORTS/${RQ2_TAG}-${WID}.err"
EXIT="$REPORTS/${RQ2_TAG}-${WID}.exit"; EVENTS="$REPORTS/${RQ2_TAG}-d1-events.log"
if [ -e "$EXIT" ]; then echo "exit marker $EXIT already exists; refusing to start" >&2; exit 8; fi
recover=""; dups=0
while true; do
  tmp="$(mktemp)"
  # shellcheck disable=SC2086
  out="$($R worker "$STAGE" --experiment "$EXPCFG" --root "$RQ2_ROOT" --workers workers.json --deploy deploy.json --worker "$WID" --max-units 1 $recover 2>"$tmp")"
  code=$?
  cat "$tmp" >> "$ERR"
  printf '%s\n' "$out" >> "$LOG"
  recover=""
  case "$code" in
    0)
      printf '%s\n' "$out" | "$PY" -c 'import sys,json; d=json.loads(sys.stdin.read()); r=d.get("result") or {}; sys.exit(0 if r.get("executed") else 3)' >/dev/null 2>&1
      rc=$?
      if [ "$rc" -ne 0 ]; then echo "loop_done_$rc" > "$EXIT"; rm -f "$tmp"; exit 0; fi
      ;;
    1)
      if grep -q 'DuplicateResult' "$tmp"; then
        dups=$((dups+1))
        printf '%s stage=%s worker=%s duplicate#%s %s\n' "$(date -Is)" "$STAGE" "$WID" "$dups" "$(grep -m1 'DuplicateResult' "$tmp" | tr -d '\r')" >> "$EVENTS"
        if [ "$dups" -gt "$MAXDUP" ]; then echo "too_many_duplicates_$dups" > "$EXIT"; rm -f "$tmp"; exit 0; fi
        recover="--recover"
      else
        echo "worker_exit_1" > "$EXIT"; rm -f "$tmp"; exit 0
      fi
      ;;
    *)
      echo "worker_exit_$code" > "$EXIT"; rm -f "$tmp"; exit 0
      ;;
  esac
  rm -f "$tmp"
done
