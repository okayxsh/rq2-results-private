#!/usr/bin/env bash
set -u
export PATH="$HOME/rq2-staging/bin:$HOME/rq2-staging/rq2-venv-uv/bin:$PATH"
export RQ2_PYTHON="$HOME/rq2-staging/rq2-venv-uv/bin/python"
cd "$HOME/rq2-staging/deploy-amend/rq2-workspace"
sh scripts/m7e/rq2.sh pilot runtime/pilot-configs/university-pilot.json G6
echo $? > "$HOME/rq2-staging/reports/G6-pilot2.exit"
