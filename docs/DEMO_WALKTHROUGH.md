# AutoBench AI — End-to-End Demo Walkthrough

This walkthrough demonstrates all judging criteria for the **Innodata Frontier AI Hackathon — Track 1** using real Git repositories, real AST inspection, blinded independent test generation, deterministic pytest execution, and downloadable challenge packages.

---

## Option A: Instant CLI End-to-End Verification (Recommended First Check)

```powershell
# From repo root
.\backend\.venv\Scripts\python.exe .\scripts\run_demo_factory.py
```

What you will observe:
1. **Onboarding & Agent 1 Analysis**: Clones `demo_repo/` (`orderflow`) into an isolated workspace, pins a real 40-char Git baseline commit SHA, verifies all 6 baseline tests pass, parses every Python AST module, and **flags the README-vs-Code discrepancy** (README lists planned loyalty/multi-currency features not present in AST).
2. **Agent 2 + Agent 6 Diversity Gate**: Generates 3 distinct feature-level tasks spanning multiple categories (`pricing_logic`, `analytics_reporting`, `error_recovery`) and complexity levels (`low`, `medium`, `high`).
3. **Agent 3 (RefImpl) + Agent 4 (Blinded TestGen)**: Produces unified `git diff` patches on isolated copies while Agent 4 generates independent `pytest` suites strictly from baseline interfaces + specification (with zero access to the reference patch).
4. **Agent 5 (Independent Validation)**: Runs 5 deterministic verification phases per task:
   - `baseline_existing` — PASS (6/6 baseline tests pass)
   - `baseline_new_tests` — FAIL as expected (proves new tests are non-vacuous!)
   - `patched_feature` — PASS (100% of independent feature tests pass)
   - `patched_regression` — PASS (6/6 existing tests still pass — zero regressions)
   - `negative_mutation` — FAIL as expected (proves tests catch injected faults)
5. **7-Dimension Quality Gate + Agent 7 Packaging**: Scores every task across all 7 dimensions and exports reproducible `.zip` challenge packages into `samples/`.
6. **Negative Validation Proof**: Intentionally corrupts a reference patch (`CustomerTier.GOLD: 0.10` → `0.99`), submits it to Agent 5, and confirms deterministic **REJECTION** (`samples/negative_validation_proof.json`).

---

## Option B: Live Full-Stack Enterprise Dashboard Demo

### 1. Start the Backend API
```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```
Open Swagger / OpenAPI docs at `http://127.0.0.1:8000/docs`.

### 2. Start the Frontend Dashboard
```powershell
cd frontend
npm run dev
```
*(Or via Docker Compose: `docker compose up --build`, then open `http://localhost:5173`.)*

### 3. Live Judge Walkthrough (5 Minutes)
1. **Dashboard Overview**: Click **"Run 1-Click OrderFlow Demo"** (or onboard any public HTTPS GitHub URL or `.zip` archive in **Repository Onboarding**).
2. **Repository Analysis**: Inspect the pinned baseline commit SHA, AST module map, verified vs unimplemented README claims, and discovered task opportunities.
3. **Agent Execution Monitor**: View every agent's invocation status, duration (ms), attempts, output summary JSON, and correlation-ID audit event stream.
4. **Code & Patch Viewer**: Inspect a generated task's business scenario, acceptance criteria with test traceability, and GitHub-style syntax-colored unified Git diff.
5. **Test Execution Console**:
   - Inspect Agent 4's blinded test suite (`BLINDED_FROM_REFERENCE_PATCH = TRUE`).
   - Review raw `pytest` stdout/stderr logs for every phase (`baseline_existing`, `baseline_new_tests`, `patched_feature`, `patched_regression`, `negative_mutation`).
   - Click **"Submit Intentionally Broken Patch"** to prove live that AutoBench AI catches and rejects faulty implementations! Then click **"Retry Task"** to demonstrate task-level recovery without restarting the full workflow.
6. **Validation Reports**: Inspect the 7-dimension radar chart, per-dimension explanations, mandatory gate checks, and click **"Download Reproducible Package (.zip)"**.
7. **Evaluation Analytics & System Configuration**: View real database-backed charts, adjust quality gate thresholds live, and test `X-Team-ID` tenant isolation.
