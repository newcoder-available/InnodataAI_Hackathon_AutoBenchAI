# AutoBench AI — Enterprise Autonomous Coding Task Factory

**Innodata Frontier AI Hackathon — Track 1**

AutoBench AI is a modular, enterprise-grade multi-agent engineering platform that transforms existing Git repositories into **realistic, diverse, independently tested, deterministically validated, and reproducible software engineering evaluation tasks**.

> **Core Invariant:** Repository Intelligence + Autonomous Task Generation + Independent Blinded Testing + Deterministic Validation + Reproducible Evaluation.  
> No agent is ever permitted to self-certify its own output.

---

## Architecture Overview

```
React + TypeScript + Tailwind Dashboard (11 Enterprise Modules)
                         │ REST JSON (/api/v1, X-Team-ID, Idempotency-Key)
                         ▼
FastAPI Modular Monolith (13 SQLAlchemy Entities · PostgreSQL / SQLite · Alembic)
                         │
                         ▼
WorkflowOrchestrator (10-Step Pipeline · Retries · Correlation IDs · Audit Trail)
  ├── Agent 1: RepositoryIntelligenceAgent  (AST map, deps, tests, README-vs-code check)
  ├── Agent 2: CodingTaskGenerationAgent    (Multi-complexity, multi-category specs)
  ├── Agent 6: TaskDiversityQualityAgent    (TF-IDF cosine + structural overlap + ambiguity)
  ├── Agent 3: ReferenceImplementationAgent (Isolated clone -> unified Git diff patch)
  ├── Agent 4: TestGenerationAgent          (STRICTLY BLINDED from reference patch)
  ├── Agent 5: IndependentValidationAgent   (5-phase deterministic sandbox + mutation check)
  ├── TaskQualityScoringEngine              (7 configurable dimensions + mandatory hard gates)
  └── Agent 7: TaskPackagingAgent           (Reproducible 9-artifact ZIP + SHA-256)
                         │
                         ▼
Hardened Sandbox Execution (Docker: --network=none, CPU/RAM/PID limits, non-root)
```

See full architectural specifications in:
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md)
- [docs/SECURITY.md](docs/SECURITY.md)
- [docs/DEMO_WALKTHROUGH.md](docs/DEMO_WALKTHROUGH.md)
- [docs/DEVELOPMENT_PROGRESS.md](docs/DEVELOPMENT_PROGRESS.md)

---

## Project Structure

```
.
├── backend/
│   ├── app/
│   │   ├── agents/          # All 7 specialised agents + BaseAgent (retries/timeouts/audit)
│   │   ├── api/v1/          # Versioned REST endpoints (/api/v1/*)
│   │   ├── core/            # Env config, JSON structured logging, security guards, errors
│   │   ├── db/              # 13 SQLAlchemy 2.0 entities + session management
│   │   ├── llm/             # Provider-independent LLM abstraction (OpenAI/Gemini/Anthropic/local_dev)
│   │   ├── orchestration/   # 10-step WorkflowOrchestrator with task-level retry & recovery
│   │   ├── prompts/         # Versioned prompt registry (v1.0.0)
│   │   ├── schemas/         # Strict Pydantic v2 agent & API contracts
│   │   └── services/        # GitService, DockerSandboxExecutor, TaskQualityScoringEngine
│   ├── alembic/             # Database migrations
│   ├── tests/               # 9-category automated platform test suite
│   ├── pyproject.toml
│   └── requirements.txt
├── frontend/                # React + TypeScript + Vite + Tailwind + Recharts (11 modules)
├── demo_repo/               # Deterministic Python OrderFlow repository with baseline tests
├── docker/                  # Dockerfile.sandbox, Dockerfile.backend, Dockerfile.frontend, nginx.conf
├── scripts/                 # End-to-end CLI demo & sample artifact generator
├── samples/                 # Real generated ZIP packages, validation reports & negative proofs
├── docs/                    # Architecture, Security, Plan, Progress, Demo Walkthrough
├── docker-compose.yml
└── .env.example
```

---

## Quick Start

### 1. Environment Configuration
```bash
cp .env.example .env
```
Configure optional external LLM credentials in `.env`:
- `LLM_PROVIDER=openai` + `OPENAI_API_KEY=...`
- `LLM_PROVIDER=gemini` + `GEMINI_API_KEY=...`
- `LLM_PROVIDER=anthropic` + `ANTHROPIC_API_KEY=...`
- `LLM_PROVIDER=local_dev` (default when no API key is set — runs real AST analysis, real patch generation, real blinded test generation, and real `pytest` execution, transparently labeled `generation_mode: "local_dev"`).

### 2. Local Development Run

#### Backend
```bash
cd backend
# Using uv (recommended):
uv sync --all-extras
# Or using venv + pip:
# python -m venv .venv && .venv/bin/pip install -r requirements.txt

# Start FastAPI server (use .\.venv\Scripts\python.exe on Windows)
.venv/bin/python -m uvicorn app.main:app --reload --port 8000
```
API docs: `http://127.0.0.1:8000/docs` | Health: `http://127.0.0.1:8000/health`

#### Frontend
```bash
cd frontend
npm install
npm run dev
```
Dashboard: `http://localhost:5173`

### 3. Production / Isolated Docker Compose Stack
```bash
docker compose up --build
```
Starts PostgreSQL 16, Redis 7, builds `autobench-sandbox:latest` (non-root Python 3.12 + pytest), FastAPI backend (`:8000`), and Nginx/React frontend (`:5173`).

---

## Running Automated Tests & Demo Factory

### Run the Demo Repository Baseline Suite
```bash
cd demo_repo
../backend/.venv/Scripts/python.exe -m pytest -v
```

### Run the Complete Platform Test Suite (All 9 Categories)
```bash
cd backend
.venv/Scripts/python.exe -m pytest -v
```
Covers unit tests, security guards (URL/SSRF/zip-slip/git-ref/multi-team), Git snapshots, agent contracts (including Agent 4 blinding & Agent 1 README discrepancy), diversity/duplicate rejection, 7-dimension mandatory gate overrides, hardened Docker CLI security flags, positive + intentionally broken negative validation, ZIP archive upload, task-level retry, and end-to-end API workflow.

### Run the End-to-End Demo Factory CLI & Export Sample Packages
```bash
./backend/.venv/Scripts/python.exe ./scripts/run_demo_factory.py
```

---

## Reproducible Task Package Format (Agent 7)

Every `APPROVED` task exports a downloadable `.zip` package usable by any external coding agent without access to AutoBench AI:

```
<TASK_CODE>_<repo>.zip
├── task.json                   # Complete structured task specification
├── README.md                   # Baseline SHA, setup & evaluation instructions
├── requirements.md             # Problem statement, requirements, constraints, edge cases
├── acceptance_criteria.json    # Acceptance criteria + requirement-to-test traceability map
├── reference_solution.patch    # Verified unified Git diff against exact baseline commit
├── tests/                      # Blinded independent pytest suite
├── validation_report.json      # 7-gate deterministic validation + 7-dimension quality score
├── execution_logs/             # Raw pytest stdout/stderr logs for every validation phase
└── metadata.json               # Baseline SHA, environment, dependencies, commands, provenance
```

---

## REST API Summary (`/api/v1`)

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/api/v1/repositories` | Onboard GitHub HTTPS URL or `demo://orderflow` |
| `POST` | `/api/v1/repositories/upload` | Upload `.zip` repository archive safely |
| `GET` | `/api/v1/repositories` | Paginated repository list (scoped by `X-Team-ID`) |
| `GET` | `/api/v1/repositories/{id}` | Repository metadata, latest snapshot & AST intelligence |
| `POST` | `/api/v1/repositories/{id}/analyze` | Re-run Agent 1 Repository Intelligence |
| `POST` | `/api/v1/tasks/generate` | Launch 10-step task factory workflow (`Idempotency-Key` supported) |
| `GET` | `/api/v1/tasks` | Search & filter generated tasks (complexity, status, repo) |
| `GET` | `/api/v1/tasks/{id}` | Full task spec, patch diff, blinded tests, logs, report, score |
| `POST` | `/api/v1/tasks/{id}/validate` | Run deterministic validation (supports `override_patch` for negative proofs) |
| `POST` | `/api/v1/tasks/{id}/retry` | Retry individual task without restarting workflow |
| `GET` | `/api/v1/tasks/{id}/report` | Full explainable validation & quality score report |
| `GET` | `/api/v1/tasks/{id}/download` | Download approved reproducible `.zip` challenge package |
| `GET` | `/api/v1/workflows` & `/{id}` | Workflow status & per-agent execution telemetry |
| `GET` | `/api/v1/workflows/{id}/events` | Chronological audit events with correlation ID |
| `GET` | `/api/v1/analytics/overview` | Live database-computed KPIs, distributions, agent metrics |
| `GET/PUT` | `/api/v1/config` & `/scoring-policy` | Runtime posture, security disclosures & editable scoring thresholds |

---

## Troubleshooting & Known Limitations

- **Docker Daemon Offline Locally**: When `EXECUTION_BACKEND=docker` is configured in `APP_ENV=development` and Docker Desktop is stopped, AutoBench AI degrades to `local_dev_subprocess` and **explicitly tags every report and UI badge `is_fully_isolated: false`**. Start Docker Desktop and build `docker/Dockerfile.sandbox` (`docker build -f docker/Dockerfile.sandbox -t autobench-sandbox:latest .`) for full container isolation.
- **Windows Application Control Policies**: If enterprise Windows policies block unsigned `.venv/Scripts/pytest.exe` or native Rollup `.node` binaries, invoke backend Python tools via `python -m pytest` / `python -m uvicorn` and run frontend production builds inside Docker (`docker compose up --build`).
- **Security Limitations**: See [docs/SECURITY.md](docs/SECURITY.md) for full details on container kernel sharing, local fallback disclosure, and JWT gateway recommendations for production multi-tenant deployment.
