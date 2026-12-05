# AutoBench AI — Baseline Codebase Assessment

## 1. Repository & Git Metadata (Verified)

| Field | Value |
|---|---|
| **Development Repository URL** | `https://github.com/newcoder-available/InnodataAI_Hackathon_AutoBenchAI.git` |
| **Active Branch** | `main` |
| **Remote Default Branch** | `origin/main` (`remotes/origin/HEAD -> origin/main`) |
| **Full 40-Character HEAD Commit** | `439d91756f8ce27248c49e566cd35d8e0235996c` |
| **Working Tree Status** | Clean (before Track 1 upgrade; `harbor==0.25.0` and `tomli-w` subsequently added via `uv`) |
| **Docker Runtime Verified** | Docker Desktop 4.101.0 / Docker Engine 29.10.1 (`linux/amd64`, daemon running & reachable) |
| **Harbor Version Verified** | `harbor==0.25.0` (installed in `backend/.venv`, CLI entry point `harbor.cli.main:app`) |

---

## 2. Discovered Technology Stack & Dependency Versions

### Backend (`backend/`)
- **Runtime:** Python 3.14.2 managed via `uv` (`backend/.venv`)
- **Web / API:** FastAPI `0.165.1`, Uvicorn `0.55.0`, Pydantic `2.14.4`, Pydantic-Settings `2.16.4`
- **Persistence:** SQLAlchemy `2.1.9`, Alembic `1.20.1`, Psycopg `3.3.9` (PostgreSQL prod / SQLite dev)
- **Validation & Tooling:** `harbor==0.25.0`, `pytest==8.4.2`, `ruff==0.17.6`, `httpx==0.28.1`, `tomli-w==1.2.0`

### Frontend (`frontend/`)
- **Runtime:** Node.js `v24.14.1`, npm `11.19.0`
- **Framework:** React `19.0.0`, TypeScript `5.7.2`, Vite `6.0.6`, Tailwind CSS `3.4.17`, Recharts `2.15.4`, Lucide React `0.468.0`
- **Local Dev Adapter:** `frontend/dev_wasm_server.mjs` (`esbuild-wasm` + pure-JS Tailwind/PostCSS) for environments with strict Windows Application Control policies.

---

## 3. Existing Application Capabilities & Test Results

### Existing Modules Preserved
- **13-entity SQLAlchemy ORM** (`backend/app/db/models.py`) + Alembic migration (`0001_initial_schema.py`)
- **Provider-independent LLM layer** (`backend/app/llm/provider.py`: OpenAI, Gemini, Anthropic, explicit `local_dev`)
- **BaseAgent framework** (`backend/app/agents/base.py`: retries with backoff, timeouts, JSON logging, correlation IDs, audit trail)
- **Security controls** (`backend/app/core/security.py`: URL allowlisting, safe git refs, zip-slip protection, sanitized subprocess env, `X-Team-ID` isolation)
- **Git snapshot service** (`backend/app/services/git_service.py`: isolated copies, unified diff generation, `git apply --check`)
- **7-dimension Quality Scoring Engine** (`backend/app/services/scoring.py`) & **Diversity/Deduplication Agent** (`backend/app/agents/diversity_quality.py`)
- **FastAPI `/api/v1` REST API** (18 endpoints) & **React/TypeScript Dashboard** (all existing views intact)

### Baseline Verification Results (Pre-Upgrade)
- `backend/tests/` (4 test suites, 14 tests): **14 passed, 0 failed**
- `demo_repo/tests/test_orderflow.py`: **6 passed, 0 failed**
- `frontend` `tsc --noEmit`: **0 TypeScript errors**

---

## 4. Gap Analysis Against Official Innodata Track 1 Specifications

| # | Official Track 1 Requirement | Current State | Gap / Action Required |
|---|---|---|---|
| 1 | **Approved Target Repositories** (`pallets/click`, `colinhacks/zod`, `open-source-parsers/jsoncpp`) — exactly 1 per run | Currently defaults to bundled `demo_repo/orderflow` | Add first-class `ApprovedRepositoryRegistry` supporting all 3 official starter repos (with `pallets/click` as default runnable Python target), commit/tag discovery, and enforcement against non-approved targets in Track 1 runs. |
| 2 | **Starting Commit & Baseline Integrity Engine** (clone, discover stable tags/commits, check clean working tree, install deps, build, run official tests, record 40-char `base_commit`, block generation on failure) | `GitService` clones & runs pytest, but lacks release-tag discovery, clean-tree check, repo-specific install/build commands (`pip install -e .`, `pnpm install && pnpm build`, CMake), and upstream-feature-existence checks | Build dedicated `BaselineIntegrityEngine` (`backend/app/services/baseline_engine.py`) with tag/commit discovery, clean working-tree verification, full install/build/test execution, log archival, and strict gating. |
| 3 | **7-Agent Track 1 Pipeline** including explicit **Feature Discovery Agent** (reject bug fixes, reject upstream-existing features, rank by novelty/value/feasibility) & generating **exactly 5 substantively different tasks** | Currently lacks standalone `FeatureDiscoveryAgent` and generates 1–5 generic/orderflow tasks | Add `FeatureDiscoveryAgent` (Agent 2) with bug-fix & upstream-existence rejection + substantive 5-task variation engine for `pallets/click` (plus LLM-driven support for `zod` & `jsoncpp`). |
| 4 | **Harbor 0.25.x Task Package Structure** (`task_001/` with `instruction.md`, `solution/solve.sh` + `patch.diff`, `tests/test.sh` + `fail_to_pass.json` + `pass_to_pass.json` + feature tests, `environment/Dockerfile`, schema-validated `task.toml` with `base_commit`) | Currently exports custom ZIP format (`task.json`, `requirements.md`, etc.) — NOT Harbor 0.25.x directory layout | Build `HarborPackagingAgent` generating exact Harbor 0.25.0 task directories validated against `harbor.models.task.config.TaskConfig` (`schema_version = "1.4"`). |
| 5 | **Automated Harbor Docker Validation (`nop` & `oracle`)** executing real `harbor run -p <task_dir> -a nop/oracle -k 1 -o <out_dir> --no-delete -y` inside Docker with real rewards (`0.0` vs `1.0`), crash vs failure classification (`PASS`, `FAIL`, `ENVIRONMENT ERROR`, `QUALITY REJECTED`) | Currently uses custom `DockerSandboxExecutor` / subprocess `pytest` — does NOT execute Harbor 0.25.0 `nop`/`oracle` trials | Build `HarborValidationEngine` (`backend/app/services/harbor_validator.py`) executing real Harbor 0.25.0 `nop` & `oracle` Docker trials, parsing rewards & logs, classifying outcomes accurately, and recording mutation test evidence. |
| 6 | **6-Screen Track 1 Dashboard & Comparison Report** (Repo Config, Repo Intel, 5-Task Generation + Comparison Matrix, Reference Impl, Harbor NOP/Oracle Validation, Final Submission) | Dashboard covers generic repo onboarding & custom ZIPs, lacking official 3-repo selector, commit picker, Harbor NOP/Oracle reward views, and 5-task comparison matrix | Extend existing React/TypeScript dashboard with a dedicated Track 1 Factory workflow covering all 6 required screens backed by real `/api/v1/track1/*` APIs. |
| 7 | **Deliverables** (5 real validated Harbor task packages from `pallets/click` at a single 40-char `base_commit`, full baseline/NOP/Oracle/mutation logs, comparison report, model/tool declarations, end-to-end demo script) | Only `orderflow` samples exist | Run the real automated Track 1 factory end-to-end against `pallets/click` inside Docker with Harbor 0.25.0, save all 5 validated packages under `harbor_tasks/` and evidence under `validation_evidence/`, and document all models/tools. |

---

## 5. Recommended Implementation Plan

1. **Phase 2 (`approved_repos.py`, `baseline_engine.py`)**: Registry for `pallets/click`, `colinhacks/zod`, `open-source-parsers/jsoncpp`; commit/tag discovery; clean working tree check; build/install/test baseline runner & persistent baseline report.
2. **Phase 3 (`feature_discovery.py`, `track1_pipeline.py`)**: Standalone `FeatureDiscoveryAgent` (rejects bug fixes & upstream-existing features using live AST + symbol/codebase search), 5-task specification generator, and substantive behavioural diversity gate.
3. **Phase 4 (`track1_implementer.py`, `track1_test_generator.py`)**: Isolated baseline implementation generator (producing clean `git diff` patches against `pallets/click` base commit) + blinded independent feature/edge/negative test generator + real `pass_to_pass.json` & `fail_to_pass.json` manifests + mutation testing.
4. **Phase 5 (`harbor_packager.py`, `harbor_validator.py`)**: Exact Harbor 0.25.0 package builder (`TaskConfig`-validated `task.toml`, `instruction.md`, `solution/solve.sh` + `patch.diff`, `tests/test.sh` + JSON manifests + feature tests, `environment/Dockerfile`) and real Docker `harbor run` (`nop` & `oracle`) orchestrator with reward & error classification (`PASS` / `FAIL` / `ENVIRONMENT ERROR` / `QUALITY REJECTED`).
5. **Phase 6 (API + 6-Screen Dashboard)**: Add `/api/v1/track1/*` endpoints (preserving all existing `/api/v1/*` endpoints and tests) and extend the React dashboard with the 6 Track 1 screens.
6. **Phase 7 (Live Execution & Deliverables)**: Execute the complete automated factory end-to-end against `pallets/click` at a verified stable release commit (e.g. `8.5.1` / `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`), verify **all 5 tasks pass BOTH Harbor `nop` (reward `0.0`) AND `oracle` (reward `1.0`) inside Docker**, run mutation testing, save all logs & comparison reports, update docs & model/tool declarations, and run all automated tests!
