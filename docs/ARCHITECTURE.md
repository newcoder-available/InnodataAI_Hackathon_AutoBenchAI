# AutoBench AI — System Architecture

## 1. Architectural Vision

**AutoBench AI** is an enterprise-grade **Autonomous Coding Task Factory** designed to transform existing Git repositories into trustworthy, diverse, reproducible, and independently validated software engineering evaluation tasks.

Core competitive invariant:
> **Repository Intelligence + Autonomous Task Generation + Independent Testing + Deterministic Validation + Reproducible Evaluation**

An agent is **never** permitted to self-certify its own output. Code generation, test generation, and validation operate across explicit information boundaries, and every task must pass deterministic execution and hard quality gates before receiving `APPROVED` status.

---

## 2. High-Level System Architecture

```mermaid
flowchart TB
    subgraph Frontend["Frontend Layer (React + TypeScript + Tailwind CSS)"]
        UI_Dash["Dashboard & Analytics"]
        UI_Onboard["Repo Onboarding & Analysis"]
        UI_Work["Task Factory & Agent Monitor"]
        UI_Inspect["Task Explorer, Patch & Test Console"]
        UI_Config["System Config & Scoring Policy"]
    end

    subgraph API["Backend API Layer (FastAPI /api/v1)"]
        R_Repo["Repositories API"]
        R_Task["Tasks API"]
        R_Wf["Workflows & Events API"]
        R_Ana["Analytics & Config API"]
    end

    subgraph Orch["AI Orchestration Layer"]
        Engine["WorkflowOrchestrator\n(State Machine, Retries, Correlation IDs)"]
        LLM["LLMProvider Abstraction\n(OpenAI | Gemini/Vertex | Anthropic | LocalDev)"]
        Prompts["Versioned Prompt Registry"]
    end

    subgraph Agents["Specialised Multi-Agent System"]
        A1["1. Repository Intelligence Agent"]
        A2["2. Coding Task Generation Agent"]
        A6["6. Task Diversity & Quality Agent"]
        A3["3. Reference Implementation Agent"]
        A4["4. Test Generation Agent\n(Blinded from Reference Patch)"]
        A5["5. Independent Validation Agent"]
        A7["7. Task Packaging Agent"]
    end

    subgraph Exec["Isolated Execution & Security Layer"]
        Sec["Security Guard\n(URL Allowlist, Archive Guard, Tenant Isolation)"]
        Git["Git Snapshot Manager\n(Isolated Clones, Baseline SHA)"]
        Sandbox["DockerSandboxExecutor\n(Non-root, --network=none, CPU/RAM/Timeout)"]
        Scorer["Explainable Quality Scoring Engine\n(7 Dimensions + Mandatory Hard Gates)"]
    end

    subgraph Storage["Persistence & Artifacts"]
        DB["SQLAlchemy ORM\n(PostgreSQL prod / SQLite local dev)"]
        FS["Artifact Store\n(Task ZIP Packages, Patches, Logs)"]
    end

    Frontend -->|REST JSON| API
    API --> Engine
    API --> DB
    Engine --> Agents
    Agents --> LLM
    LLM --> Prompts
    A1 --> Git
    A3 --> Git
    A5 --> Sandbox
    A5 --> Scorer
    A7 --> FS
    Git --> Sec
    Engine --> DB
```

---

## 3. Component Boundaries (Modular Monolith)

The backend is structured as a **modular monolith** under `backend/app/` with strict package boundaries so any domain can be extracted into a microservice without rewriting business logic:

| Package | Responsibility | External Dependencies |
|---|---|---|
| `app/core/` | Settings (env-based), structured JSON logging, correlation ID context, security validators, error taxonomy | Pydantic Settings |
| `app/db/` | SQLAlchemy 2.0 models (13 entities), session management, Alembic migrations | PostgreSQL / SQLite |
| `app/schemas/` | Typed Pydantic v2 request/response/agent contract DTOs | Pydantic |
| `app/llm/` | Provider-independent `LLMProvider` interface + OpenAI, Gemini/Vertex, Anthropic, and clearly-labeled `LocalDevProvider` | `httpx`, provider SDKs |
| `app/prompts/` | Versioned, immutable prompt templates (`v1.0.0`) with strict schema contracts | None |
| `app/services/git_service.py` | Safe Git cloning, archive extraction with zip-slip protection, commit pinning, isolated copy creation, unified diff extraction | Native `git`, `zipfile`/`tarfile` |
| `app/services/sandbox.py` | Untrusted code execution in hardened Docker containers (`--network=none`, `--cpus`, `--memory`, `--user`, timeout, cleanup) + opt-in local dev fallback | Docker CLI/daemon |
| `app/services/scoring.py` | Configurable 7-dimension explainable Quality Scoring Engine with mandatory hard-fail overrides | None |
| `app/agents/` | 7 specialised agent classes inheriting from `BaseAgent` (retries, exponential backoff, timeouts, telemetry, audit events) | `app/llm`, `app/services` |
| `app/orchestration/` | End-to-end 10-step `WorkflowOrchestrator` with task-level retry, failure recovery, and event emission | `app/agents`, `app/db` |
| `app/api/v1/` | Versioned REST endpoints, pagination, idempotency keys, OpenAPI specs | FastAPI |

---

## 4. Multi-Agent Responsibilities & Isolation Boundaries

| # | Agent | Inputs | Outputs | Strict Boundary |
|---|---|---|---|---|
| 1 | **Repository Intelligence Agent** | Isolated baseline clone | `RepoIntelligenceReport` (metadata, AST module map, dependencies, test inventory, README-vs-code discrepancies, baseline health, opportunities) | Verifies README claims directly against AST & filesystem; never trusts docs blindly |
| 2 | **Coding Task Generation Agent** | `RepoIntelligenceReport`, complexity & count preferences | List of structured `CandidateTaskSpec` anchored to exact `baseline_commit_sha` | Must reference real repository modules and avoid trivial edits |
| 6 | **Task Diversity & Quality Agent** | Candidate tasks + previously accepted tasks | `DiversityReviewResult` (TF-IDF semantic similarity + structural requirement/module/category/complexity overlap + ambiguity checks) | Rejects weak/duplicate tasks before expensive implementation |
| 3 | **Reference Implementation Agent** | Isolated clone of baseline commit + approved `CandidateTaskSpec` | Unified `git diff` patch, modified files list, implementation rationale | Never mutates original repo; never modifies task requirements; never self-approves |
| 4 | **Test Generation Agent** | Baseline repo snapshot + `CandidateTaskSpec` + public interfaces **ONLY** | Independent pytest suite + `requirement_to_test_map` (positive, negative, boundary, edge, regression) | **Information barrier**: NEVER receives Reference Implementation patch or rationale |
| 5 | **Independent Validation Agent** | Baseline clone + `reference_solution.patch` + independent test suite + existing repo tests | `ValidationEvidence` (baseline fail proof, patch apply check, feature tests pass, regression tests pass, AST/static check, mutation/negative check, determinism) | Deterministic execution only; never relies on LLM opinion alone |
| 7 | **Task Packaging Agent** | Approved task + patch + tests + validation report + logs + metadata | Reproducible downloadable `.zip` containing all 9 required files | Only packages tasks that pass mandatory quality gates |

---

## 5. End-to-End 10-Step Workflow Sequence

```mermaid
sequenceDiagram
    actor User
    participant API as FastAPI
    participant Orch as WorkflowOrchestrator
    participant A1 as RepoIntel
    participant A2 as TaskGen
    participant A6 as DiversityQA
    participant A3 as RefImpl
    participant A4 as TestGen (Blinded)
    participant A5 as Validator (Sandbox)
    participant A7 as Packager

    User->>API: POST /api/v1/repositories (URL or ZIP)
    API->>A1: Clone/Extract & Pin Baseline SHA
    A1-->>API: Snapshot + Intelligence Report
    User->>API: POST /api/v1/tasks/generate
    API->>Orch: Start Workflow (correlation_id)
    Orch->>A2: Generate N Candidate Tasks
    Orch->>A6: Check Diversity, Ambiguity & Uniqueness
    loop For each accepted candidate
        Orch->>A3: Implement on isolated baseline copy -> Patch
        Orch->>A4: Generate independent tests (baseline + spec only)
        Orch->>A5: Run Baseline check -> Apply Patch -> Run Feature & Regression & Static & Mutation tests
        A5-->>Orch: Deterministic Validation Evidence + 7-Dim Score + Gate Decision
        alt Gate Approved
            Orch->>A7: Build Reproducible ZIP Package
        else Gate Rejected
            Orch-->>Orch: Mark VALIDATION_FAILED / REJECTED (Retryable per-task)
        end
    end
    Orch-->>API: Workflow Complete + Audit Trail
```

---

## 6. Database Schema (13 Core Entities)

1. `repositories` — Onboarded repos, tenant/team scope, URL/upload source, default branch, language, framework, status.
2. `repository_snapshots` — Exact baseline commit SHA, local bare/archive path, intelligence report JSON, baseline test status, coverage metrics.
3. `workflows` — Pipeline runs with correlation ID, status, config JSON, execution mode (`llm` vs `local_dev`), timing, error summary.
4. `agent_executions` — Per-agent invocation trace (agent name, workflow/task links, attempt count, status, duration ms, input/output summaries, error category, traceback).
5. `coding_tasks` — Task specs tied to `snapshot_id` & `baseline_commit_sha`, complexity, category, lifecycle status (`GENERATED`, `UNDER_REVIEW`, `VALIDATION_FAILED`, `VALIDATION_PASSED`, `APPROVED`, `REJECTED`), diversity metrics.
6. `acceptance_criteria` — Normalized criteria rows per task with criterion code (`AC-1`), description, verification type, and test traceability.
7. `reference_implementations` — Unified `git diff` patch, modified files JSON, explanation, generation mode, apply status.
8. `test_suites` — Independent test files JSON, test case descriptions, requirement-to-test mapping, generated test count.
9. `test_executions` — Individual sandbox run records (phase: `baseline_existing`, `baseline_new_tests`, `patched_feature`, `patched_regression`, `negative_mutation`; exit code, pass/fail counts, stdout/stderr, sandbox mode, container limits).
10. `validation_reports` — Aggregated deterministic checks (patch applies cleanly, new tests fail on baseline, feature tests pass on patched, regression tests pass, static analysis clean, negative/broken implementation caught, reproducible).
11. `task_quality_scores` — 7 individual dimension scores (`requirement_clarity`, `solvability`, `testability`, `test_quality`, `regression_safety`, `diversity`, `reproducibility`), policy version, weighted overall score, mandatory override flags, final verdict.
12. `artifacts` — Packaged `.zip` metadata, SHA-256 checksum, file manifest, filesystem path, size bytes.
13. `audit_events` — Immutable append-only audit log of security checks, onboarding, agent actions, validation verdicts, and downloads with correlation IDs.

---

## 7. API Contracts (`/api/v1`)

All endpoints return consistent JSON envelopes, enforce Pydantic validation, support `Idempotency-Key` on mutation endpoints, and emit structured error bodies (`{ "error": { "code", "message", "correlation_id", "details" } }`).

- `POST /api/v1/repositories` — Onboard Git URL (validated `https://` / local demo allowlist) or upload `.zip` archive (`POST /api/v1/repositories/upload`).
- `GET /api/v1/repositories` — Paginated repository list.
- `GET /api/v1/repositories/{id}` — Repository details, latest snapshot, intelligence report.
- `POST /api/v1/repositories/{id}/analyze` — Trigger/re-run Agent 1 analysis.
- `POST /api/v1/tasks/generate` — Launch end-to-end task factory workflow (returns `workflow_id`).
- `GET /api/v1/tasks` — Paginated task explorer with search, `complexity`, `status`, `repository_id` filters.
- `GET /api/v1/tasks/{id}` — Complete task details (spec, criteria, patch, tests, executions, validation report, score, artifact).
- `POST /api/v1/tasks/{id}/validate` — Run deterministic validation (optionally accepting a custom `override_patch` to test negative/broken solutions!).
- `POST /api/v1/tasks/{id}/retry` — Retry a failed/rejected task from a specific stage without restarting the full workflow.
- `GET /api/v1/tasks/{id}/report` — Full explainable validation & quality score report.
- `GET /api/v1/tasks/{id}/download` — Download reproducible `.zip` task package (only for approved/packaged tasks).
- `GET /api/v1/workflows` & `GET /api/v1/workflows/{id}` — Workflow state & agent execution timeline.
- `GET /api/v1/workflows/{id}/events` — Chronological workflow & audit event stream.
- `GET /api/v1/analytics/overview` — Live database-computed KPIs, distributions, agent metrics, duplicate stats.
- `GET /api/v1/config` & `PUT /api/v1/config/scoring-policy` — Inspect runtime config/security posture and update scoring weights.

---

## 8. Security Boundaries & Known Limitations

### Enforced Controls
1. **Untrusted Code Isolation**: `DockerSandboxExecutor` runs repository code in ephemeral containers with `--network=none`, `--cpus=1.0`, `--memory=512m`, `--pids-limit=128`, `--user 1000:1000` (non-root), `--cap-drop=ALL`, `--security-opt=no-new-privileges`, strict timeout, and `docker rm -f` cleanup.
2. **URL & Protocol Validation**: Rejects `file://`, `ssh://`, `git://`, `ext::`, private/loopback SSRF IPs (except explicit local demo repo path when enabled), and command-injection characters in branch/commit refs.
3. **Archive Extraction Guard**: Rejects absolute paths, `..` traversal (zip-slip), symlinks pointing outside target root, and zip-bomb size/file-count limits.
4. **Secret Isolation**: API keys remain exclusively in backend environment variables; container environments receive a minimal allowlisted env (`PYTHONDONTWRITEBYTECODE=1`, `HOME=/tmp`).
5. **Tenant/Team Scoping**: Repositories, tasks, and artifacts carry `team_id` (`X-Team-ID` header, defaulting to `default`) and queries strictly filter by `team_id`.

### Documented Security Limitations
- If Docker daemon is unavailable and the operator explicitly enables `EXECUTION_BACKEND=local_dev_subprocess`, untrusted code runs in an OS subprocess without kernel namespace or network isolation. Every execution record, validation report, and UI badge explicitly flags `is_fully_isolated: false` so non-isolated runs are never misrepresented as sandboxed.
- Authentication uses header-based team isolation (`X-Team-ID`) suitable for a hackathon/internal VPC deployment; production multi-tenant deployment should place an OAuth2/OIDC JWT gateway in front of FastAPI.
- Docker container isolation shares the host Linux kernel; for adversarial multi-tenant untrusted code at public internet scale, gVisor (`runsc`) or Firecracker microVMs should be used as the OCI runtime.

---

## 9. Key Technology Decisions

| Area | Choice | Rationale |
|---|---|---|
| Backend | Python 3.12+ / FastAPI / SQLAlchemy 2.0 / Pydantic v2 | Strong typing, automatic OpenAPI docs, async-ready, clean DI |
| Database | PostgreSQL (via `DATABASE_URL`) + SQLite fallback for local dev | Enterprise production readiness with zero-friction single-command local execution |
| Frontend | React 19 + TypeScript + Vite + Tailwind CSS + Recharts + Lucide | Crisp, fast, type-safe developer platform UI |
| Execution | Docker ephemeral containers (`Dockerfile.sandbox`) | Real process/network/resource isolation for untrusted code |
| Diversity | TF-IDF cosine similarity + structural AST/requirement Jaccard | Deterministic, fast, explainable duplicate detection beyond embeddings alone |
| Validation | Multi-phase `pytest` + baseline-fail proof + negative mutation check + AST lint | Prevents tautological "LLM approves its own buggy code" failures |
