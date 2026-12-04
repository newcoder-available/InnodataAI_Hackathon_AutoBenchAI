# AutoBench AI — Implementation Plan

## Delivery Strategy

We build a **working vertical slice first** and expand incrementally across six disciplined phases, running automated tests after every phase.

---

## Phase 1 — Foundation (Priority: P0)
**Goal:** Runnable backend skeleton, database layer, security primitives, Git snapshot manager, and deterministic demo repository.
- [ ] Initialize `backend/` with `pyproject.toml`, `requirements.txt`, virtual environment, `.env.example`.
- [ ] Implement `app/core/config.py`, `app/core/logging.py` (structured JSON + correlation IDs), `app/core/security.py` (URL validation, zip-slip protection, safe git ref checks).
- [ ] Implement SQLAlchemy 2.0 models for all 13 entities + Alembic setup + DB initialization.
- [ ] Implement `app/services/git_service.py` (safe clone, zip upload extraction, baseline commit pinning, isolated copy cloning, unified diff generation).
- [ ] Build `demo_repo/` (`orderflow` — a realistic Python e-commerce pricing, inventory & order fulfillment library with existing unit tests and real Git commit history).
- [ ] Expose Repository Onboarding API (`POST/GET /api/v1/repositories`, `/upload`) and verify with Phase 1 unit/integration tests.

## Phase 2 — AI Intelligence (Priority: P0)
**Goal:** Provider-independent LLM abstraction, Agent framework, Agents 1, 2, and 6.
- [ ] Implement `app/llm/provider.py` (`BaseLLMProvider`, `OpenAIProvider`, `GeminiProvider`, `AnthropicProvider`, clearly-labeled `LocalDevProvider`).
- [ ] Implement `app/prompts/registry.py` (versioned prompts for all agents).
- [ ] Implement `app/agents/base.py` (retries with exponential backoff, timeout enforcement, execution logging, `AgentExecution` + `AuditEvent` persistence).
- [ ] Implement **Agent 1: `RepositoryIntelligenceAgent`** (AST module parser, dependency scanner, test inventory, README-vs-code verification, baseline health).
- [ ] Implement **Agent 2: `CodingTaskGenerationAgent`** (realistic multi-category, multi-complexity feature tasks anchored to baseline commit).
- [ ] Implement **Agent 6: `TaskDiversityQualityAgent`** (TF-IDF semantic similarity + structural requirement/module/category/complexity comparison + ambiguity check).
- [ ] Verify with Phase 2 contract & intelligence tests.

## Phase 3 — Code Engineering & Isolated Sandbox (Priority: P0)
**Goal:** Agents 3 and 4 with strict information barrier + hardened execution sandbox.
- [ ] Implement **Agent 3: `ReferenceImplementationAgent`** (isolated baseline copy, real code edits, `git diff` generation, file change audit).
- [ ] Implement **Agent 4: `TestGenerationAgent`** (strictly blinded from reference patch; generates positive, negative, boundary, edge, and regression tests with `AC-*` traceability).
- [ ] Implement `app/services/sandbox.py`:
  - `DockerSandboxExecutor` (`--network=none`, CPU/memory/PID limits, non-root, `--cap-drop=ALL`, timeout, guaranteed cleanup).
  - Explicit `LocalDevSubprocessExecutor` fallback (clearly marked `is_fully_isolated=False`, sanitized env, timeout, temp workspace cleanup).
- [ ] Build `docker/Dockerfile.sandbox` (minimal non-root Python 3.12 + pytest + ruff sandbox image).
- [ ] Verify with Phase 3 code engineering & sandbox security tests.

## Phase 4 — Independent Validation, Scoring, Packaging & Orchestration (Priority: P0)
**Goal:** Complete end-to-end 10-step autonomous factory pipeline with deterministic quality gates.
- [ ] Implement **Agent 5: `IndependentValidationAgent`**:
  - Phase A: Baseline existing tests pass (verifies reproducible baseline).
  - Phase B: Independent new feature tests **FAIL** on unpatched baseline (proves tests aren't vacuous).
  - Phase C: Patch applies cleanly (`git apply --check` & apply).
  - Phase D: Independent feature tests **PASS** on patched repo.
  - Phase E: Existing regression tests **PASS** on patched repo.
  - Phase F: Static AST/syntax/import hygiene check.
  - Phase G: Negative / mutation verification (broken implementation fails independent tests!).
- [ ] Implement `app/services/scoring.py` (7 configurable dimensions + mandatory hard-fail overrides).
- [ ] Implement **Agent 7: `TaskPackagingAgent`** (generates ZIP with all 9 required artifacts + SHA-256 manifest).
- [ ] Implement `app/orchestration/workflow.py` (10-step pipeline, task-level retry & recovery, event stream).
- [ ] Complete all `/api/v1/*` endpoints (tasks, validate, retry, report, download, workflows, events, analytics, config).
- [ ] Verify full pipeline with positive AND intentionally broken negative tests.

## Phase 5 — Enterprise Dashboard Frontend (Priority: P1)
**Goal:** Professional React + TypeScript + Tailwind CSS developer platform connected to real APIs.
- [ ] Scaffold `frontend/` with Vite, React, TypeScript, Tailwind CSS, Recharts, Lucide icons.
- [ ] Implement API client & TypeScript types matching backend OpenAPI schemas.
- [ ] Build all 11 dashboard views:
  1. Dashboard Overview
  2. Repository Onboarding (Git URL, ZIP upload, 1-click Demo Repo)
  3. Repository Analysis (AST map, dependencies, README check, opportunities)
  4. Task Generation Workspace
  5. Agent Execution Monitor
  6. Generated Task Explorer
  7. Code & Patch Viewer (unified diff viewer)
  8. Test Execution Console (live logs, phase breakdown, custom broken-patch negative test runner!)
  9. Validation Reports (7-dimension scores, hard gates, evidence)
  10. Evaluation Analytics (interactive charts)
  11. System Configuration (LLM/sandbox status, editable scoring policy, security disclosures)
- [ ] Verify production TypeScript compile & Vite build.

## Phase 6 — Hackathon Readiness & Verification (Priority: P1)
**Goal:** Production polish, comprehensive test suite, Docker Compose stack, sample artifacts, documentation.
- [ ] Run full test suite covering all 9 required test categories.
- [ ] Run live end-to-end factory script against `demo_repo/` and generate sample validated task packages in `samples/`.
- [ ] Create `docker/Dockerfile.backend`, `docker/Dockerfile.frontend`, `docker-compose.yml`.
- [ ] Write comprehensive `README.md`, `docs/SECURITY.md`, `docs/DEMO_WALKTHROUGH.md`, and finalize `docs/DEVELOPMENT_PROGRESS.md`.
