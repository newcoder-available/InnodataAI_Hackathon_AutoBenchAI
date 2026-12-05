"""Agent 6 (Packaging): Harbor 0.25.x Task Package Generator with strict TaskConfig validation."""

from __future__ import annotations

import importlib.metadata
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

import tomli_w
from harbor.models.task.config import TaskConfig
from pydantic import BaseModel, Field

from app.core.errors import ValidationFailureError
from app.track1.approved_repos import ApprovedRepositorySpec


class Track1TaskSpec(BaseModel):
    task_id: str  # e.g. task_001
    slug: str
    title: str
    feature_category: str
    complexity: str  # low | medium | high
    problem_statement: str
    user_facing_purpose: str
    behaviour_introduced: str
    affected_api: str
    functional_requirements: List[str]
    expected_behaviour: List[str]
    public_interfaces: List[str]
    acceptance_criteria: List[str]
    edge_cases: List[str]
    constraints: List[str]
    compatibility_expectations: List[str]
    target_files: List[str]
    upstream_check_symbols: List[str] = Field(default_factory=list)
    novelty_rationale: str = ""
    diversity_dimension: str = ""


class HarborPackageArtifact(BaseModel):
    task_id: str
    slug: str
    task_dir: str
    base_commit: str
    harbor_version: str
    files: List[str]
    fail_to_pass_tests: List[str]
    pass_to_pass_tests: List[str]
    task_toml_valid: bool


def get_harbor_version() -> str:
    try:
        return importlib.metadata.version("harbor")
    except Exception:
        return "0.25.0"


def _write_lf(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    normalized = text.replace("\r\n", "\n")
    if not normalized.endswith("\n"):
        normalized += "\n"
    path.write_bytes(normalized.encode("utf-8"))


class HarborTaskPackager:
    """Builds schema-validated Harbor 0.25.x task directories for Track 1."""

    def build_instruction_md(self, spec: Track1TaskSpec, repo: ApprovedRepositorySpec, base_commit: str) -> str:
        lines = [
            f"# {spec.title}",
            "",
            "## Problem Statement",
            spec.problem_statement,
            "",
            "## User-Facing Purpose",
            spec.user_facing_purpose,
            "",
            "## Target Repository Context",
            f"- **Repository:** `{repo.full_name}` (`{repo.language}` — {repo.domain})",
            f"- **Base Commit:** `{base_commit}`",
            f"- **Primary Public Surface:** `{spec.affected_api}`",
            "",
            "## Functional Requirements",
            *[f"- {r}" for r in spec.functional_requirements],
            "",
            "## Expected Behaviour",
            *[f"- {b}" for b in spec.expected_behaviour],
            "",
            "## Relevant Public Interfaces",
            *[f"- `{iface}`" for iface in spec.public_interfaces],
            "",
            "## Acceptance Criteria",
            *[f"{i}. {ac}" for i, ac in enumerate(spec.acceptance_criteria, start=1)],
            "",
            "## Edge Cases",
            *[f"- {e}" for e in spec.edge_cases],
            "",
            "## Constraints",
            *[f"- {c}" for c in spec.constraints],
            "- Do not depend on external network access or credentials.",
            "- Follow the repository's existing code style, typing annotations, and module structure.",
            "",
            "## Compatibility Expectations",
            *[f"- {c}" for c in spec.compatibility_expectations],
            f"- All existing `{repo.test_runner}` regression tests must continue to pass without modification.",
            "",
        ]
        return "\n".join(lines)

    def build_dockerfile(self, repo: ApprovedRepositorySpec, base_commit: str) -> str:
        if repo.repo_key == "pallets/click":
            return (
                f"FROM {repo.docker_base_image}\n\n"
                "ENV PYTHONDONTWRITEBYTECODE=1 \\\n"
                "    PYTHONUNBUFFERED=1 \\\n"
                "    PIP_NO_CACHE_DIR=1\n\n"
                "RUN apt-get update && \\\n"
                "    apt-get install -y --no-install-recommends git less && \\\n"
                "    rm -rf /var/lib/apt/lists/*\n\n"
                "WORKDIR /app\n\n"
                f"RUN git clone --no-tags {repo.url} /app && \\\n"
                "    git config core.autocrlf false && \\\n"
                f"    git checkout --detach {base_commit} && \\\n"
                "    python -m pip install --no-cache-dir pytest && \\\n"
                "    python -m pip install --no-cache-dir -e .\n"
            )
        if repo.repo_key == "colinhacks/zod":
            return (
                f"FROM {repo.docker_base_image}\n\n"
                "RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*\n"
                "RUN corepack enable\n"
                "WORKDIR /app\n"
                f"RUN git clone --no-tags {repo.url} /app && \\\n"
                f"    git checkout --detach {base_commit} && \\\n"
                "    pnpm install --frozen-lockfile && pnpm build\n"
            )
        # open-source-parsers/jsoncpp
        return (
            f"FROM {repo.docker_base_image}\n\n"
            "RUN apt-get update && apt-get install -y --no-install-recommends git cmake && rm -rf /var/lib/apt/lists/*\n"
            "WORKDIR /app\n"
            f"RUN git clone --no-tags {repo.url} /app && \\\n"
            f"    git checkout --detach {base_commit} && \\\n"
            "    cmake -B build -DCMAKE_BUILD_TYPE=Release -DJSONCPP_WITH_TESTS=ON && \\\n"
            "    cmake --build build -j\n"
        )

    def build_solve_sh(self, repo: ApprovedRepositorySpec) -> str:
        if repo.repo_key == "pallets/click":
            return (
                "#!/usr/bin/env bash\n"
                "set -euo pipefail\n"
                "cd /app\n"
                "git apply --whitespace=nowarn /solution/patch.diff\n"
            )
        if repo.repo_key == "colinhacks/zod":
            return (
                "#!/usr/bin/env bash\n"
                "set -euo pipefail\n"
                "cd /app\n"
                "git apply --whitespace=nowarn /solution/patch.diff\n"
                "pnpm build\n"
            )
        return (
            "#!/usr/bin/env bash\n"
            "set -euo pipefail\n"
            "cd /app\n"
            "git apply --whitespace=nowarn /solution/patch.diff\n"
            "cmake --build build -j\n"
        )

    def build_python_test_sh(self) -> str:
        return r'''#!/usr/bin/env bash
set -u
mkdir -p /logs/verifier
cd /app

# Copy independent feature tests into /app/tests without overwriting baseline tests
cp /tests/test_feature_*.py /app/tests/ 2>/dev/null || true

python - <<'PY'
import json, pathlib, re, subprocess, sys

log_dir = pathlib.Path("/logs/verifier")
log_dir.mkdir(parents=True, exist_ok=True)

f2p = json.loads(pathlib.Path("/tests/fail_to_pass.json").read_text(encoding="utf-8"))
p2p = json.loads(pathlib.Path("/tests/pass_to_pass.json").read_text(encoding="utf-8"))

f2p_targets = f2p.get("tests", [])
p2p_targets = p2p.get("tests", [])

def run_pytest(targets, log_file):
    if not targets:
        return {"exit_code": 0, "passed": 0, "failed": 0, "errors": 0, "output_tail": ""}
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-v", "--tb=short", *targets],
        cwd="/app",
        capture_output=True,
        text=True,
    )
    out = (proc.stdout or "") + "\n" + (proc.stderr or "")
    (log_dir / log_file).write_text(out, encoding="utf-8")
    m_p = re.search(r"(\d+)\s+passed", out)
    m_f = re.search(r"(\d+)\s+failed", out)
    m_e = re.search(r"(\d+)\s+error", out)
    passed = int(m_p.group(1)) if m_p else 0
    failed = int(m_f.group(1)) if m_f else 0
    errors = int(m_e.group(1)) if m_e else 0
    return {
        "exit_code": proc.returncode,
        "passed": passed,
        "failed": failed,
        "errors": errors,
        "output_tail": out[-4000:],
    }

reg = run_pytest(p2p_targets, "regression_pytest.log")
feat = run_pytest(f2p_targets, "feature_pytest.log")

reg_ok = (reg["exit_code"] == 0 and reg["failed"] == 0 and reg["errors"] == 0)
feat_total = max(len(f2p_targets), feat["passed"] + feat["failed"] + feat["errors"])

# Official Track 1 Reward Policy:
# - If any regression test fails -> 0.0
# - If all feature tests pass and regression tests pass -> 1.0
# - Otherwise -> share of passing feature tests
if not reg_ok:
    reward = 0.0
elif feat["exit_code"] == 0 and feat["passed"] > 0 and feat["failed"] == 0 and feat["errors"] == 0:
    reward = 1.0
elif feat_total > 0 and feat["passed"] > 0:
    reward = round(feat["passed"] / feat_total, 4)
else:
    reward = 0.0

(log_dir / "reward.txt").write_text(f"{reward}\n", encoding="utf-8")
(log_dir / "autobench_results.json").write_text(
    json.dumps(
        {
            "reward": reward,
            "regression_passed": reg_ok,
            "regression": reg,
            "feature": feat,
            "fail_to_pass_count": len(f2p_targets),
            "pass_to_pass_count": len(p2p_targets),
        },
        indent=2,
    ),
    encoding="utf-8",
)
print(f"[AutoBench Verifier] regression_ok={reg_ok} feature={feat['passed']}P/{feat['failed']}F/{feat['errors']}E reward={reward}")
PY
exit 0
'''

    def build_task_toml(
        self,
        spec: Track1TaskSpec,
        repo: ApprovedRepositorySpec,
        base_commit: str,
    ) -> str:
        harbor_ver = get_harbor_version()
        data: Dict[str, Any] = {
            "schema_version": "1.4",
            "task": {
                "name": f"autobench/{spec.task_id}-{spec.slug}".replace("_", "-")[:64],
                "version": "1.0.0",
                "description": spec.title,
                "authors": [{"name": "AutoBench AI Track 1 Coding Task Factory"}],
                "keywords": [repo.language.lower(), repo.repo_key, spec.feature_category, spec.complexity],
            },
            "metadata": {
                "task_id": spec.task_id,
                "slug": spec.slug,
                "repository": repo.full_name,
                "source_repository_url": repo.url,
                "base_commit": base_commit,
                "language": repo.language,
                "license": repo.license_spdx,
                "test_runner": repo.test_runner,
                "feature_category": spec.feature_category,
                "complexity": spec.complexity,
                "harbor_version": harbor_ver,
                "generator": "AutoBench AI",
            },
            "verifier": {
                "timeout_sec": 300.0,
            },
            "agent": {
                "timeout_sec": 300.0,
            },
            "environment": {
                "build_timeout_sec": 600.0,
                "cpus": 2,
                "memory_mb": 2048,
                "storage_mb": 4096,
                "workdir": "/app",
                "allow_internet": False,
            },
        }
        # Strictly validate against installed Harbor 0.25.x TaskConfig schema!
        try:
            TaskConfig.model_validate(data)
        except Exception as exc:
            raise ValidationFailureError(f"Generated task.toml failed Harbor TaskConfig validation: {exc}") from exc

        return tomli_w.dumps(data)

    def package_task(
        self,
        *,
        output_root: Path,
        spec: Track1TaskSpec,
        repo: ApprovedRepositorySpec,
        base_commit: str,
        patch_diff: str,
        feature_test_files: Dict[str, str],
        fail_to_pass_nodeids: List[str],
        pass_to_pass_targets: List[str],
    ) -> HarborPackageArtifact:
        """Write a complete, Harbor 0.25.x compliant task directory."""
        if len(base_commit) != 40:
            raise ValidationFailureError(f"base_commit must be a 40-char SHA, got '{base_commit}'.")

        task_dir = (output_root / spec.task_id).resolve()
        task_dir.mkdir(parents=True, exist_ok=True)

        # 1. instruction.md
        _write_lf(task_dir / "instruction.md", self.build_instruction_md(spec, repo, base_commit))

        # 2. solution/
        _write_lf(task_dir / "solution" / "patch.diff", patch_diff)
        _write_lf(task_dir / "solution" / "solve.sh", self.build_solve_sh(repo))

        # 3. tests/
        for fname, code in feature_test_files.items():
            clean_name = Path(fname).name
            _write_lf(task_dir / "tests" / clean_name, code)
        _write_lf(
            task_dir / "tests" / "fail_to_pass.json",
            json.dumps(
                {
                    "task_id": spec.task_id,
                    "base_commit": base_commit,
                    "description": "Independent feature tests expected to FAIL on untouched baseline and PASS with reference solution.",
                    "tests": fail_to_pass_nodeids,
                },
                indent=2,
            ),
        )
        _write_lf(
            task_dir / "tests" / "pass_to_pass.json",
            json.dumps(
                {
                    "task_id": spec.task_id,
                    "base_commit": base_commit,
                    "description": "Existing upstream regression tests expected to PASS on both baseline and patched repository.",
                    "tests": pass_to_pass_targets,
                },
                indent=2,
            ),
        )
        _write_lf(task_dir / "tests" / "test.sh", self.build_python_test_sh())

        # 4. environment/Dockerfile
        _write_lf(task_dir / "environment" / "Dockerfile", self.build_dockerfile(repo, base_commit))

        # 5. task.toml (schema-validated against Harbor 0.25.x TaskConfig)
        toml_str = self.build_task_toml(spec, repo, base_commit)
        _write_lf(task_dir / "task.toml", toml_str)

        all_files = sorted(
            p.relative_to(task_dir).as_posix() for p in task_dir.rglob("*") if p.is_file()
        )
        return HarborPackageArtifact(
            task_id=spec.task_id,
            slug=spec.slug,
            task_dir=str(task_dir),
            base_commit=base_commit,
            harbor_version=get_harbor_version(),
            files=all_files,
            fail_to_pass_tests=fail_to_pass_nodeids,
            pass_to_pass_tests=pass_to_pass_targets,
            task_toml_valid=True,
        )
