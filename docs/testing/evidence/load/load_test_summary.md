# Load test re-run, 2 Dec 2026: `main` at 9018402, local stack, rules-only

Re-runs the Checkpoint 2 load tests (`load/reports/cp2.md`) on the final code. It also runs
`map_freshness.js` and adds rules-only timings for NFR-01 and NFR-38.

## 1. The stack

- **Machine.** Windows 11 laptop with 8 GB RAM. Docker Desktop VM with 3.65 GiB.
- **Code.** A clean checkout of `origin/main` at **9018402** (#138). The backend image was built from that tree as `rcdload-backend:9018402`. Migrations reached head `0013`.
- **API.** `uvicorn` with 2 workers, as in cp2. One Celery worker (concurrency 4) on every queue. PostgreSQL 16 + pgvector, Redis 7.
- **Changes from the repo's compose file** (in `config/compose-load-override.yml`):
  - `--timeout-worker-healthcheck 60` (see §4);
  - no `--reload`;
  - a shared volume for the embedding model cache.
- **Local-only `.env`.**
  - Model keys and CORS are blank, so the run is **rules-only**. No Gemini or Groq call was made.
  - The login rate limits are raised to 1000/min so k6 can sign in its users.
  - The production site was not load-tested.
- **k6.** k6 0.54.0 in Docker on the same network (`API_URL=http://backend:8000`), so event lags are measured on one clock.
- **Scripts.** `load/*.js` from 9018402, run by `config/run_load.sh`, one at a time on a fresh database. `map_freshness.js` was run with a one-line fix (§3).

## 2. Results against cp2

| NFR | Load | Target | cp2 (Sprint 5) | 9018402 (this run) | |
|---|---|---|---|---|---|
| NFR-24 messages | 50 members, 7 senders, 2 min | p95 < 1 s | p95 28 ms, 0 lost | **p95 27 ms** (max 1.4 s) over 12,545 deliveries; round trip p95 132 ms; 0 lost; 1 failed POST (see note) | ✅ |
| NFR-25 result card | 500 reqs, 20 members, 3 min | 90% < 60 s | p90 1.6 s | **p90 6.37 s** (max 7.69 s); 0 lost; 0 failed requests | ✅ |
| NFR-26 consequence report | 500 reqs, 7 proposers, 3 min | 90% < 90 s | p90 0.96 s | **p90 3.32 s** (max 5.1 s); 0 lost; 0 failed | ✅ |
| NFR-32 live map | 50 open maps of 500 nodes, 3 min | p95 < 2 s | p95 34 ms | **delta p95 58 ms**; poster's own map p95 514 ms; 0 lost; 0 failed | ✅ |
| Snapshot, 50 maps opening at once | `GET /graph` per viewer | NFR-02: 2 s | p95 16.0 s ❌ | **p95 1.24 s** (max 1.32 s) | ✅ |
| Stress: every map reloads every 30 s | as NFR-32 + a snapshot per viewer every 30 s | NFR-32 / NFR-02 | delta p95 3.7 s, 4 lost; snapshot p95 19.4 s ❌ | **delta p95 1.11 s, 0 lost** ✅; **snapshot p95 5.59 s** ❌ | partly |
| NFR-32 map freshness (`map_freshness.js`) | 20 open maps of the 60-requirement Demo Project, each moving a node every 3 s, 2 min | p95 < 2 s, 0 lost | not run | **p95 0.94 s** (max 2.34 s); 19,600 deltas; 0 lost; 0 failed of 984 | ✅ |

**Notes**

- **Snapshots.** The snapshot cache from #138 removes cp2's main failure when 50 maps open at once (16.0 s → 1.24 s). Under the reconnect storm the snapshot still misses NFR-02 (p95 5.59 s against 2 s), though it is much better than cp2 (19.4 s). The live deltas now stay inside NFR-32 even in the storm.
- **Slower but passing.** The result card and the consequence report are slower than in cp2 (p90 6.37 s and 3.32 s) but well inside their 60 s and 90 s targets. This run did not investigate why.
- **Messages.** One sender's `POST /messages` got no response (k6 status 0) at 13:13:26 UTC. That ended its k6 iteration, so it sent no more. No API worker restarted (0 "Child process died" lines in this run). Every message that was sent was delivered.
- **One run each.** The numbers come from one machine, so treat them as indicative, not as a capacity figure for the Azure VM.

## 3. `map_freshness.js` needed a fix

- On 9018402 its setup fails before it measures anything: `TypeError: Object has no member 'find'` (`k6_map_freshness_unpatched_setup_error.txt`).
- The script expects `GET /workspaces/{id}/projects` to return an array. The API returns a page (`{items: …}`), as `lib.js` already handles.
- The run above used a copy with only that line changed (`map_freshness_patched/patch.diff`). The repo file is unchanged and still needs this fix.

## 4. Earlier attempts that do not count, and one finding

1. **Stale image.** The first two attempts ran an old backend image whose migrations stopped at `0012a`. Every analysis task failed on `candidate_pairs.is_active`, so no measurement was made.
2. **Uvicorn health check.** The third attempt used the right image with `--workers 2` and uvicorn's default 5 s worker health check.
   - Uvicorn 0.55 killed and restarted an API worker 7 times. Seeding requests got no response, so `map`, `analysis` and `checks` failed in setup.
   - **Finding:** under the seeding burst (175 posts a minute plus analysis), an API worker went more than 5 s without answering uvicorn's health check.
   - Production runs a single uvicorn process (`docker-compose.prod.yml`), which has no such supervisor, so there the same stall would delay requests rather than drop them.
   - Raising the check to 60 s removed the restarts (0 in the counted run).

The outputs of those attempts are not part of this evidence.

## 5. NFR-01 and NFR-38: rules-only timings

These are **not** measurements of the NFRs as written:

- no model key was set, so no LLM call was made;
- the document has 60 requirements, against the NFRs' 150–300.

| | What was timed | Result |
|---|---|---|
| NFR-01 (`nfr01_upload_raw.txt`) | Upload `eval/benchmark_v2/srs_planted.docx` (60 requirements) to the Demo Project, then wait until the document is `done` and every analysis run of the project has finished | Upload answered in 1.1 s; document done at **12.9 s**; analysis finished at **16.6 s**; 5 findings (rule checks only). One run. |
| NFR-38 (`nfr38_srs_raw.txt`) | New project, same SRS imported as baseline, baseline cut, then `POST /projects/{p}/srs` and wait until no section is generating | Draft ready in **1.01 s**: 60 requirements, 15 sections (11 template, 4 system), `llm_calls=0`. One run. |

- **NFR-01.** The live model path is the expensive part and is not timed here. On the free tiers, one 60-requirement document uses about a day's Groq tokens (see `live_accuracy/`).
- **NFR-38.** The draft time without a model only shows the non-LLM part (assembly and template sections) is near-instant. The real NFR-38 cost is the ~12 narrative-section model calls, which were not made.

## 6. Files

- `k6_map.txt`, `k6_analysis.txt`, `k6_checks.txt`, `k6_messages.txt`, `k6_stress.txt`, `k6_map_freshness.txt`: full k6 output.
- `progress.txt`: start and end times with k6 exit codes. Exit 99 = a threshold was crossed (the stress snapshot).
- `k6_map_freshness_unpatched_setup_error.txt`, `map_freshness_patched/`: §3.
- `nfr01_upload_raw.txt`, `nfr38_srs_raw.txt`: §5.
- `config/`: compose override, run script, NFR-01 and NFR-38 timing scripts.
  - The scripts use only the local seed-demo accounts; their password is the public dev default from `app/cli.py`.
