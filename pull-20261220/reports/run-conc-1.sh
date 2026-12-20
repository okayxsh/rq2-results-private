#!/bin/sh
cd /home/researcher/rq2-staging/deploy/rq2-workspace
export PATH=/home/researcher/rq2-staging/rq2-venv-uv/bin:$PATH
export RQ2_PYTHON=/home/researcher/rq2-staging/rq2-venv-uv/bin/python
nice -n 19 "$RQ2_PYTHON" -E -B tools/m6_concurrency_harness.py run --workers workers.json --deploy deploy.json --pilot-config runtime/pilot-configs/university-pilot.json --run-id conc-20261217-1 --stages 1,2,4 > /home/researcher/rq2-staging/reports/conc-20261217-1.log 2>&1
echo "HARNESS_EXIT $?" >> /home/researcher/rq2-staging/reports/conc-20261217-1.log
