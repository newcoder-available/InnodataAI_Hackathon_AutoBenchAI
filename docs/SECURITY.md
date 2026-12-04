# AutoBench AI — Security Architecture & Limitations

AutoBench AI executes untrusted code from third-party Git repositories and archives. All repository onboarding, patch application, and automated test execution are designed under a **zero-trust untrusted-code threat model**.

---

## 1. Enforced Security Controls

| Control Area | Implementation | Location |
|---|---|---|
| **Isolated Container Execution** | `DockerSandboxExecutor` launches ephemeral (`--rm`) non-root (`--user 1000:1000`) containers with `--network=none`, `--cpus=1.0`, `--memory=512m`, `--pids-limit=128`, `--cap-drop=ALL`, `--security-opt=no-new-privileges`, and hard timeout + `docker rm -f` cleanup. | `backend/app/services/sandbox.py`, `docker/Dockerfile.sandbox` |
| **URL & Protocol Validation** | Rejects `file://`, `ssh://`, `git://`, `ext::`, leading-dash Git flag injection, embedded credentials (`user:pass@`), and SSRF loopback/private/link-local/cloud-metadata IP addresses (`127.0.0.1`, `169.254.169.254`, etc.). | `backend/app/core/security.py` |
| **Safe Git Ref Validation** | Strict regex allowlist rejecting `--upload-pack`, `..`, and shell metacharacters in branch/commit parameters. | `backend/app/core/security.py` |
| **Archive Extraction Guard** | Defends `.zip` uploads against zip-slip (`../`), absolute paths, embedded symlinks (Unix mode `0o120000`), excessive file count (>5,000), and uncompressed size bombs (>100 MB). Strips untrusted `.git` directories (blocking malicious Git hooks). | `backend/app/core/security.py`, `backend/app/services/git_service.py` |
| **Secret Isolation** | LLM API keys (`OPENAI_API_KEY`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`) are loaded strictly from backend environment variables and NEVER passed into sandbox containers or subprocess environments (`build_sanitized_subprocess_env()`). | `backend/app/core/config.py`, `backend/app/core/security.py` |
| **Immutable Baseline Snapshots** | Agents 3 & 5 operate exclusively on ephemeral copies (`workspaces/ephemeral/`) that are deleted in `finally` blocks. Original repositories and baseline snapshots are never mutated. | `backend/app/services/git_service.py` |
| **Static Hygiene Gate** | Agent 5 parses all modified Python files via AST and blocks `eval()`, `exec()`, `__import__()`, and `os.system()`. | `backend/app/agents/independent_validation.py` |
| **Multi-Team Tenant Isolation** | Repositories, workflows, coding tasks, audit events, and downloadable ZIP artifacts are strictly scoped by `X-Team-ID`. Cross-team reads return HTTP 404. | `backend/app/api/v1/router.py` |
| **Append-Only Audit Trail** | Every onboarding, agent invocation, failure, custom patch rejection, retry, and workflow completion is persisted in `audit_events` with correlation IDs. | `backend/app/db/models.py` |

---

## 2. Documented Security Limitations

AutoBench AI is transparent about its isolation boundaries and **never claims full sandbox isolation unless Docker enforces it**:

1. **Local Development Fallback (`local_dev_subprocess`)**:
   - When `EXECUTION_BACKEND=docker` is configured in `APP_ENV=development` and the local Docker daemon is unavailable, or when an operator explicitly sets `EXECUTION_BACKEND=local_dev_subprocess`, repository tests run in a sanitized OS subprocess on the host rather than inside a Docker container.
   - This mode does **not** enforce kernel namespace, filesystem, or network isolation.
   - To prevent false assurance, every `TestExecution`, `ValidationReport`, `metadata.json`, and UI banner explicitly records `is_fully_isolated: false` and `sandbox_backend: "local_dev_subprocess"`. Outside `APP_ENV=development`, `EXECUTION_BACKEND=docker` fails closed with HTTP `503 SANDBOX_ERROR` if Docker is unreachable.
2. **Shared Host Kernel in Standard Docker**:
   - Standard `runc` containers share the host Linux kernel. For adversarial public multi-tenant execution, deploy with gVisor (`--runtime=runsc`) or Firecracker microVMs and avoid mounting `/var/run/docker.sock` directly into untrusted containers (use a dedicated rootless DinD or sidecar executor service).
3. **Header-Based Team Isolation**:
   - Team scoping currently uses the `X-Team-ID` header (validated against `^[A-Za-z0-9_\-]{1,64}$`) for hackathon/internal VPC usage. Production multi-tenant deployments should terminate OAuth2/OIDC JWTs at an API gateway and derive `team_id` from signed claims.
4. **Windows Application Control Policies**:
   - Some enterprise Windows workstations block unsigned native binaries (e.g., `.venv/Scripts/pytest.exe`, `@rollup/rollup-win32-x64-msvc.node`). Backend commands invoke signed `python -m pytest`, and production builds run cleanly inside Linux Docker containers (`docker-compose up --build`).
