# AutoBench AI — Track 1 End-to-End Walkthrough Demo

This walkthrough demonstrates the complete **Track 1 Coding Task Factory** operating end-to-end against **`pallets/click`** at verified release commit **`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`** with **Harbor 0.25.0** and **Docker**.

---

## 1. Launch AutoBench AI (Backend + 6-Screen Track 1 Dashboard)

```powershell
# Terminal 1 — Start FastAPI Backend
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001

# Terminal 2 — Start React + TypeScript Dashboard
cd frontend
npm run dev:local
```
Open **http://127.0.0.1:5173** (and OpenAPI docs at **http://127.0.0.1:5173/docs**).

---

## 2. Live 12-Step Demo Flow

1. **Screen 1 — Repository Configuration:** Select **`pallets/click`** from the three official Track 1 starter repositories (`pallets/click`, `colinhacks/zod`, `open-source-parsers/jsoncpp`). Click **"Discover Stable Tags"** to view verified 40-char SHAs (`8.5.1` → `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`).
2. **Baseline Integrity Check:** Click **"Run Docker Baseline Integrity Check"** to verify clean working tree, `pip install -e .`, and **2,434 passed, 0 failed** inside Docker (`validation_evidence/baseline/`).
3. **Trigger Automated 5-Task Factory (or CLI):** Click **"Execute Complete 5-Task Factory & Harbor Validation"** (or run `.\backend\.venv\Scripts\python.exe .\scripts\run_track1_factory.py --repo pallets/click` in terminal to watch live output).
4. **Screen 2 — Repository Intelligence:** Inspect the AST module & symbol map of Click 8.5.1 and review Agent 2's **Feature Discovery Filter** — showing **5 novel features accepted** and **2 invalid candidates rejected** (1 bug-fix + 1 upstream-existing `to_info_dict` symbol).
5. **Screen 3 — 5-Task Generation & Diversity Gate:** Review all 5 substantively distinct tasks spanning 5 unique feature categories (`option_validation_rules`, `cli_routing_and_help`, `parsing_and_types`, `serialization_and_introspection`, `configuration_resolution`), 5 unique API surfaces, and max pairwise similarity `0.1587`.
6. **Screen 4 — Reference Implementation & Blinded Tests:** Inspect each task's minimal unified `patch.diff` (`git apply --check = TRUE`) alongside Agent 5's blinded independent `test_feature_*.py` suite (`BLINDED_FROM_PATCH = TRUE`) and upstream `pass_to_pass.json` regression suites.
7. **Screen 5 — Harbor 0.25.0 Docker Validation:** Review live Docker trial results for all 5 tasks:
   - **Validation A (`nop`):** Reward `0.0` (baseline regression tests pass; new feature tests fail)
   - **Validation B (`oracle`):** Reward `1.0` (all new feature tests + all upstream regression tests pass)
   - **Docker Mutation Testing:** `FAULT CAUGHT` on all 5 tasks
   - Optionally click **"Re-run Harbor"** on any task to watch live Harbor `nop` + `oracle` execution on demand.
8. **Screen 6 — Final Submission & Package Browser:** Browse every file inside `harbor_tasks/task_001/` … `task_005/` (`instruction.md`, `task.toml`, `environment/Dockerfile`, `solution/patch.diff`, `solution/solve.sh`, `tests/test.sh`, `tests/fail_to_pass.json`, `tests/pass_to_pass.json`, `tests/test_feature_*.py`) and review `validation_evidence/comparison_report.md`.
