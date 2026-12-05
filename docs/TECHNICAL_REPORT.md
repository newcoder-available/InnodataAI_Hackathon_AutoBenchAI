# AutoBench AI — Track 1 Technical Explanation & Model/Tool Declarations

## 1. System Architecture

AutoBench AI is a modular, multi-agent Coding Task Factory built on FastAPI, SQLAlchemy 2.0, React + TypeScript, Docker, and **Harbor 0.25.0**. It extends the existing AutoBench AI platform (`https://github.com/newcoder-available/InnodataAI_Hackathon_AutoBenchAI.git`, baseline HEAD `439d91756f8ce27248c49e566cd35d8e0235996c`) with a dedicated, Harbor-compliant Track 1 pipeline (`backend/app/track1/`).

```
Approved Starter Repo (pallets/click | colinhacks/zod | open-source-parsers/jsoncpp)
         │
         ▼
BaselineIntegrityEngine (Mirror Clone -> Stable Tag/Commit -> Clean Tree -> Docker Build & Test)
         │  [Gates pipeline: blocks generation on dirty tree or baseline failure]
         ▼
Agent 1: RepositoryIntelligenceAgent (AST module/symbol map, deps, tests, extension points)
         │
         ▼
Agent 2: FeatureDiscoveryAgent (Ranks novel features; rejects bug fixes & upstream-existing symbols)
         │
         ▼
Agent 3: Track1TaskGenerator + Agent 7: Substantive Diversity Gate (5 unique categories & API surfaces)
         │
         ├──► Agent 4: Track1ReferenceImplementer (Isolated baseline copy -> verified git diff)
         └──► Agent 5: Track1IndependentTestGenerator (STRICTLY BLINDED from reference patch)
         │
         ▼
Agent 6a: HarborTaskPackager (instruction.md, solution/, tests/, environment/Dockerfile, TaskConfig-validated task.toml)
         │
         ▼
Agent 6b: HarborValidationEngine (Real Docker `harbor run -a nop` [0.0] & `harbor run -a oracle` [1.0])
         │
         ▼
Docker Mutation Testing (Injected fault in isolated copy -> proves independent tests catch bugs)
         │
         ▼
Final Acceptance Gate + 5-Task Comparison Report + Traceable Run Record
```

---

## 2. Multi-Agent Responsibilities & Isolation Boundaries

| Agent | Module | Role & Determinism Boundary |
|---|---|---|
| **Baseline Integrity Engine** | `backend/app/track1/baseline_engine.py` | 100% deterministic. Clones mirror, checks out exact 40-char `base_commit` with `core.autocrlf=false`, verifies clean `git status --porcelain`, builds & executes the official test suite inside Docker. |
| **Agent 1 — Repository Intelligence** | `backend/app/agents/repo_intelligence.py` | Deterministic AST parser extracting modules, classes, methods, imports, LOC, and test inventory (plus optional LLM architectural synthesis). |
| **Agent 2 — Feature Discovery** | `backend/app/track1/feature_discovery.py` | Evaluates feature opportunities, rejects bug-fix/refactor-only/network-dependent proposals, and runs a deterministic **upstream source scan** at `base_commit` to reject features that already exist upstream. |
| **Agent 3 — Task Generation** | `backend/app/track1/task_generator.py` | Produces exactly 5 self-contained, implementation-independent feature specifications (`instruction.md` content) anchored to the same repository and `base_commit`. |
| **Agent 4 — Reference Implementation** | `backend/app/track1/implementer.py` | Operates on an isolated temporary copy of `base_commit`, generates minimal idiomatic changes, emits a pure-LF unified `git diff`, and verifies `git apply --check` on a fresh baseline copy. |
| **Agent 5 — Independent Test Generation** | `backend/app/track1/test_generator.py` | **Information barrier:** receives ONLY task specs and existing baseline test file names (never reference patches). Produces independent feature/edge/negative tests (`fail_to_pass.json`) and maps upstream regression suites (`pass_to_pass.json`). |
| **Agent 6 — Harbor Packaging & Validation** | `backend/app/track1/harbor_packager.py`, `harbor_validator.py` | Validates every `task.toml` against `harbor.models.task.config.TaskConfig` (`schema_version = "1.4"`), builds Docker environments, executes real `harbor run -a nop` and `harbor run -a oracle` trials, and classifies outcomes (`PASS` / `FAIL` / `ENVIRONMENT ERROR` / `QUALITY REJECTED`). |
| **Agent 7 — Quality & Diversity Evaluation** | `backend/app/track1/task_generator.py`, `orchestrator.py` | Enforces 5 distinct feature categories, 5 distinct public API surfaces, low TF-IDF + structural overlap, mutation fault detection, and full regression safety. |

---

## 3. Repository & Commit Selection Strategy

- **Supported Approved Repositories (`backend/app/track1/approved_repos.py`):**
  1. `pallets/click` (Python / `pytest`) — Primary validated submission target.
  2. `colinhacks/zod` (TypeScript / `vitest`).
  3. `open-source-parsers/jsoncpp` (C++ / CMake + `ctest`).
- Non-approved repositories are rejected by `get_approved_repository()`.
- **Commit Selection:** `BaselineIntegrityEngine.discover_stable_commits()` queries release tags (filtering out alpha/beta/rc tags) and resolves full 40-character commit SHAs. For `pallets/click`, release tag `8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`) was verified in Docker (`python:3.12-slim` with `less` installed for pager tests) with **2,434 passed, 0 failed, 24 skipped**, and a verified clean working tree.

---

## 4. Five-Task Substantive Variation Strategy

All five tasks target the same repository (`pallets/click`) and exact `base_commit` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`), yet differ fundamentally in subsystem, rules, public API surface, and behavioural mechanism:

1. **`task_001` — Declarative Mutually Exclusive CLI Options** (`option_validation_rules`): Cross-parameter parse-time conflict enforcement (`Option.mutually_exclusive_with` + `Command.parse_args`), source-aware (`COMMANDLINE`/`ENVIRONMENT` vs `DEFAULT`), symmetric enforcement.
2. **`task_002` — First-Class Command Aliases on `click.Group`** (`cli_routing_and_help`): Multi-command routing, collision validation at registration time, `get_command_aliases()`, and grouped `--help` layout.
3. **`task_003` — Human-Readable `click.Duration` / `click.DURATION` Parameter Type** (`parsing_and_types`): New built-in `ParamType` parser for compound unit strings (`ms`, `s`, `m`, `h`, `d`, `w`), `timedelta` mode, and inclusive min/max range bounds.
4. **`task_004` — Structured JSON CLI Schema Export (`to_schema` & `--help-json`)** (`serialization_and_introspection`): Recursive JSON-safe CLI schema serialization on `Command`/`Group` and opt-in eager `--help-json` flag.
5. **`task_005` — Configurable Envvar Prefix Separators & Case-Insensitive Lookup** (`configuration_resolution`): Context-inherited `envvar_prefix_separator`, `envvar_case_insensitive`, and `Context.resolve_envvar_names()`.

---

## 5. Harbor 0.25.0 Integration, Docker Isolation & Reward Methodology

- Every package strictly conforms to Harbor `0.25.0` (`schema_version = "1.4"`): `instruction.md`, `solution/patch.diff` + `solution/solve.sh`, `tests/test.sh` + `fail_to_pass.json` + `pass_to_pass.json` + `test_feature_*.py`, `environment/Dockerfile`, and `task.toml` containing `base_commit`.
- All builds and test executions run inside isolated Docker containers (`allow_internet = false` at runtime).
- **Reward Policy (`tests/test.sh`):**
  - Any regression test failure in `pass_to_pass.json` → `reward = 0.0`.
  - All feature tests in `fail_to_pass.json` pass AND all regression tests pass → `reward = 1.0`.
  - Partial feature pass with clean regressions → `passed_feature / total_feature`.
  - Environmental crash (`reward is None` or `exception_info` present) → classified explicitly as `ENVIRONMENT ERROR`, never confused with a normal `FAIL`.
- **Mutation Testing:** After Harbor validation, `Track1FactoryOrchestrator` injects a controlled fault into an isolated copy inside Docker (never mutating baseline or final reference solution) and verifies that independent feature tests fail (`exit_code != 0`).

---

## 6. Model, Coding Agent & External Tool Declarations

Per Innodata AI Hackathon transparency requirements, the following tools and models were used in developing and operating AutoBench AI:

| Category | Name / Version | Role |
|---|---|---|
| **Development Coding Agent** | Antigravity (Google DeepMind) | Architecture design, codebase implementation, debugging, and automated verification |
| **Evaluation Harness** | Harbor `0.25.0` (`harbor==0.25.*`) | Standardized task package schema validation (`TaskConfig`) and `nop`/`oracle` Docker trial execution |
| **Container Runtime** | Docker Desktop `4.101.0` / Docker Engine `29.10.1` | Isolated baseline validation, Harbor task execution, and mutation testing |
| **Provider-Independent LLM Layer** | OpenAI API / Google Gemini API / Anthropic API / Explicit `local_dev` | Configurable reasoning layer (`LLM_PROVIDER` env var); deterministic `local_dev` mode runs end-to-end without external API keys and tags outputs transparently |
| **Target Open-Source Repository** | `pallets/click` `8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`, BSD-3-Clause) | Official Track 1 starter repository for task generation & validation |
| **Core Frameworks & Libraries** | Python `3.14` / `3.12` (Docker), FastAPI, SQLAlchemy 2.0, Pydantic v2, Pytest, React 19, TypeScript 5.7, Tailwind CSS, Recharts | Backend API, persistence, test runner, and 6-screen Track 1 dashboard |

---

## 7. Security Measures, Assumptions & Known Limitations

- **Zero Secrets in Code or Packages:** Model credentials come solely from environment variables and are stripped from Docker/Harbor subprocess environments (`secret_markers` filter).
- **Clean Baseline Protection:** Baseline checkouts are mounted read-only (`:ro`) during Docker validation and mutation testing; agents work strictly in ephemeral temporary directories.
- **Known Limitations:**
  - Full automated deterministic patches in `local_dev` mode are built for `pallets/click`; running `colinhacks/zod` or `open-source-parsers/jsoncpp` end-to-end requires configuring an external LLM provider (`OPENAI_API_KEY`, `GEMINI_API_KEY`, or `ANTHROPIC_API_KEY`) in `.env`.
  - Docker container builds require outbound internet access once to clone the pinned commit and install dependencies (`pip install -e .`), while runtime agent and verifier execution operates offline (`allow_internet = false`) with zero runtime network dependencies.
