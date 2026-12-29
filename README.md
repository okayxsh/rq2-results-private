# RQ2 results (private)

Saved results of RQ2, "When Should an Agent Forget?". The code is public: https://github.com/okayxsh/Hermes-Research- (branch `rq2/main`).
Do not make this repository public: it has not been fully scanned for credentials and holds other people's software.

**`main`**

| Path | What it holds |
|---|---|
| `exp-r3-analysis-20261220/` | Analysis driver output of 20 December 2026, marked provisional when saved: `rows.csv` and `rows.jsonl` (1,288 rows), `report.json`, `tables.md` |
| `exp-r3-tree.tar.gz` | Run folder of the reported experiment |
| `reports-r3.tar.gz`, `phase6-scripts.tar.gz` | Reports and scripts from that run |
| `deploy.json`, `RQ2_APPROVALS.json` | Deployment configuration and approvals register |
| `SHA256SUMS.txt` | File hashes from the 19 December backup |

**`pull-20261220`** adds the folder `pull-20261220/`, the full copy taken from the university machine: all three runs (`runtime-exp*.tar.gz`; the
reported one is `runtime-exp-r3`), logs, reports, model manifests (`extra/`) and backups.
