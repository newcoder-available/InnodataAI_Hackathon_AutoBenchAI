# AutoBench AI — Track 1 Coding Task Factory (Harbor 0.25.x + Docker)

**Innodata AI Hackathon — Track 1: Automated Coding Task Factory**

AutoBench AI is a reproducible, multi-agent Coding Task Factory that transforms an officially approved open-source starter repository into **five substantively different, independently testable, Harbor 0.25.x-compliant feature-development task packages**, verified inside isolated Docker containers using both Harbor `nop` and `oracle` agents plus Docker mutation testing.

---

## Verified Track 1 Submission Summary (`pallets/click` @ `8.5.1`)

- **Approved Target Repository:** `pallets/click` (`https://github.com/pallets/click.git`, Python, `pytest`, BSD-3-Clause)
- **Full 40-Character Base Commit:** `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- **Baseline Integrity (Docker):** **2,434 passed, 0 failed**, clean working tree verified
- **Harbor Version:** `0.25.0` (`TaskConfig` `schema_version = "1.4"`)
- **Feature Discovery Gate:** 5 novel features accepted; 2 invalid proposals (bug-fix + upstream-existing `to_info_dict`) rejected deterministically
- **Substantive Diversity Gate:** 5 unique feature categories, 5 unique API surfaces, max pairwise similarity `0.1587`

| Task ID | Feature | Category | Harbor `nop` | Harbor `oracle` | Docker Mutation | Status |
|---|---|---|---:|---:|---|---|
| `task_001` | Declarative Mutually Exclusive CLI Options | `option_validation_rules` | `0.0` | `1.0` | Caught (`True`) | **PASS** |
| `task_002` | First-Class Command Aliases on `click.Group` | `cli_routing_and_help` | `0.0` | `1.0` | Caught (`True`) | **PASS** |
| `task_003` | Human-Readable `click.Duration` / `DURATION` Type | `parsing_and_types` | `0.0` | `1.0` | Caught (`True`) | **PASS** |
| `task_004` | Structured JSON CLI Schema (`to_schema` & `--help-json`) | `serialization_and_introspection` | `0.0` | `1.0` | Caught (`True`) | **PASS** |
| `task_005` | Envvar Prefix Separators & Case-Insensitive Lookup | `configuration_resolution` | `0.0` | `1.0` | Caught (`True`) | **PASS** |

---

## Submission Deliverables Map

| Deliverable | Location |
|---|---|
| **Baseline Codebase Assessment** | [BASELINE_ASSESSMENT.md](BASELINE_ASSESSMENT.md) |
| **Technical Explanation & Model/Tool Declarations** | [docs/TECHNICAL_REPORT.md](docs/TECHNICAL_REPORT.md) |
| **Five Harbor 0.25.x Task Packages** | `harbor_tasks/task_001/` … `harbor_tasks/task_005/` |
| **5-Task Comparison & Validation Report** | [validation_evidence/comparison_report.md](validation_evidence/comparison_report.md) |
| **Complete Traceable Run Record** | [validation_evidence/run_record.json](validation_evidence/run_record.json) |
| **Baseline, NOP & Oracle Logs** | `validation_evidence/baseline/`, `validation_evidence/harbor_trials/` |
| **Walkthrough Demo Guide** | [docs/DEMO_WALKTHROUGH.md](docs/DEMO_WALKTHROUGH.md) |
| **Architecture & Security Docs** | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), [docs/SECURITY.md](docs/SECURITY.md) |

---

## Approved Target Repositories Supported

The factory supports selecting exactly one of the three official Track 1 starter repositories per run (`backend/app/track1/approved_repos.py`):

1. **`pallets/click`** — Python / `pytest` / `pip install -e .` *(default validated target)*
2. **`colinhacks/zod`** — TypeScript / `vitest` / `pnpm install && pnpm build`
3. **`open-source-parsers/jsoncpp`** — C++ / CMake & `ctest`

Non-approved repositories are rejected by the Track 1 registry.

---

## Setup & Reproduction Guide

### Prerequisites
- Python 3.12+ (with `uv` or `venv`)
- Docker Desktop / Docker Engine running
- Git installed on PATH
- Node.js 20+ (for the React + TypeScript dashboard)

### 1. Install Backend & Harbor 0.25.x
```bash
cp .env.example .env
cd backend
uv sync --all-extras
# Or with pip inside a virtual environment:
# python -m venv .venv && .venv/bin/pip install -r requirements.txt
```
Verify Harbor 0.25.x:
```bash
.venv/Scripts/python.exe -c "import importlib.metadata; print(importlib.metadata.version('harbor'))"
# Output: 0.25.0
```

### 2. Run the Complete Track 1 Factory End-to-End (CLI)
```bash
# Runs Baseline Docker Validation -> Repo Intel -> Feature Discovery -> 5-Task Generation
# -> Isolated Ref Patches -> Blinded Independent Tests -> Harbor 0.25.x Packaging
# -> Live Harbor NOP & Oracle Docker Trials -> Docker Mutation Testing -> Comparison Report
./backend/.venv/Scripts/python.exe ./scripts/run_track1_factory.py --repo pallets/click --base-ref cf19179e8e2fd54c601378cec9e0d21bb12b6fb1

# Resume/rerun only failed stages without altering base_commit:
./backend/.venv/Scripts/python.exe ./scripts/run_track1_factory.py --resume
```

### 3. Validate Any Generated Harbor Package Manually
```bash
harbor run -p harbor_tasks/task_001 -a nop -k 1 -o validation_evidence/manual_nop --no-delete -y
harbor run -p harbor_tasks/task_001 -a oracle -k 1 -o validation_evidence/manual_oracle --no-delete -y
```

### 4. Launch the 6-Screen Track 1 Dashboard & API
```bash
# Terminal 1 — FastAPI Backend (OpenAPI docs at http://127.0.0.1:8001/docs)
cd backend
./.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001

# Terminal 2 — React + TypeScript Dashboard (http://127.0.0.1:5173)
cd frontend
npm install
npm run dev:local    # or `npm run dev` on Linux/macOS/unrestricted Windows
```

### 5. Run Automated Platform Tests
```bash
cd backend
./.venv/Scripts/python.exe -m pytest -v
```

---

## Harbor 0.25.x Task Package Structure

Every package in `harbor_tasks/task_001` … `harbor_tasks/task_005` contains:

```text
task_001/
├── instruction.md              # Implementation-independent feature specification (visible to evaluated agent)
├── solution/
│   ├── patch.diff              # Clean unified Git diff verified with `git apply --check`
│   └── solve.sh                # Oracle script applying patch.diff against /app
├── tests/
│   ├── test_feature_*.py       # Blinded independent feature, edge-case & negative pytest suite
│   ├── fail_to_pass.json       # Exact new feature pytest nodeids (FAIL on baseline, PASS on oracle)
│   ├── pass_to_pass.json       # Existing upstream regression pytest suites (PASS on both)
│   └── test.sh                 # Harbor verifier script computing reward & writing /logs/verifier/reward.txt
├── environment/
│   └── Dockerfile              # Reproducible Docker image pinned to exact 40-char base_commit
└── task.toml                   # Harbor 0.25.0 TaskConfig-validated metadata including base_commit
```

---

## Track 1 REST API Endpoints (`/api/v1/track1/*`)

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/v1/track1/repositories` | List the 3 official approved repositories & Harbor version |
| `GET` | `/api/v1/track1/commits?repo_key=...` | Discover stable release tags & 40-char commit SHAs |
| `POST` | `/api/v1/track1/baseline/validate` | Run Docker baseline integrity check on clean commit |
| `POST` | `/api/v1/track1/runs` | Execute full 5-task Track 1 Harbor Factory pipeline |
| `GET` | `/api/v1/track1/runs/latest` | Retrieve latest `run_record.json` & 5-task comparison report |
| `POST` | `/api/v1/track1/tasks/{task_id}/validate` | Re-run live Harbor `nop` & `oracle` Docker trials on a task |
| `GET` | `/api/v1/track1/tasks/{task_id}/files` | Inspect all files inside a Harbor 0.25.x package |

All 18 original AutoBench AI `/api/v1/*` endpoints remain preserved and fully tested.
