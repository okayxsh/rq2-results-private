#!/bin/sh
cd /home/researcher/rq2-staging/deploy/rq2-workspace
export PATH=/home/researcher/rq2-staging/bin:/home/researcher/rq2-staging/rq2-venv-uv/bin:$PATH
export RQ2_PYTHON=/home/researcher/rq2-staging/rq2-venv-uv/bin/python
sh scripts/m7e/rq2.sh pilot runtime/pilot-configs/university-pilot.json G4 > /home/researcher/rq2-staging/reports/rq2-pilot-g4.log 2>&1
echo "G4_EXIT $?" >> /home/researcher/rq2-staging/reports/rq2-pilot-g4.log
