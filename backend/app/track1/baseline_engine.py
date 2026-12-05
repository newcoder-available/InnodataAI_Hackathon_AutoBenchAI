"""Starting Commit and Baseline Integrity Engine for Track 1 approved repositories."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.core.config import Settings, get_settings
from app.core.errors import AutoBenchError, ValidationFailureError
from app.core.security import build_sanitized_subprocess_env, validate_git_ref
from app.services.git_service import safe_rmtree
from app.track1.approved_repos import ApprovedRepositorySpec, get_approved_repository


class CommitCandidate(BaseModel):
    tag: Optional[str] = None
    commit_sha: str
    subject: str = ""
    commit_date: str = ""


class BaselineValidationReport(BaseModel):
    repo_key: str
    repo_url: str
    language: str
    base_commit: str
    selected_ref: str
    working_tree_clean: bool
    checkout_path: str
    install_command: str
    build_command: str
    test_command: str
    install_exit_code: int
    build_exit_code: int
    test_exit_code: int
    passed_tests: int = 0
    failed_tests: int = 0
    skipped_tests: int = 0
    existing_test_nodeids: List[str] = Field(default_factory=list)
    existing_test_files: List[str] = Field(default_factory=list)
    validated_in_docker: bool = False
    baseline_passed: bool = False
    error_message: Optional[str] = None
    install_log: str = ""
    build_log: str = ""
    test_log: str = ""
    duration_ms: int = 0
    validated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class BaselineIntegrityEngine:
    """Clones approved repositories, discovers stable commits, enforces clean working tree,
    and runs official build + test commands before task generation is permitted.
    """

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()
        self.cache_root = (self.settings.data_path / "track1_repos").resolve()
        self.cache_root.mkdir(parents=True, exist_ok=True)

    def _run(
        self,
        cmd: List[str],
        cwd: Path,
        timeout: int = 300,
        env_overrides: Optional[Dict[str, str]] = None,
    ) -> subprocess.CompletedProcess[str]:
        env = build_sanitized_subprocess_env()
        env["GIT_TERMINAL_PROMPT"] = "0"
        if env_overrides:
            env.update(env_overrides)
        return subprocess.run(
            cmd,
            cwd=str(cwd),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )

    def ensure_mirror(self, repo_key: str) -> Path:
        spec = get_approved_repository(repo_key)
        safe_slug = spec.repo_key.replace("/", "__")
        mirror_dir = self.cache_root / f"{safe_slug}.git"
        if mirror_dir.exists():
            # Refresh tags/refs cleanly without touching any working tree
            self._run(["git", "fetch", "--tags", "--prune", "origin"], cwd=mirror_dir, timeout=120)
            return mirror_dir

        proc = self._run(
            ["git", "clone", "--mirror", spec.url, str(mirror_dir)],
            cwd=self.cache_root,
            timeout=180,
        )
        if proc.returncode != 0:
            safe_rmtree(mirror_dir)
            raise AutoBenchError(
                message=f"Failed to clone approved repository '{spec.url}': {proc.stderr.strip()}",
                code="GIT_CLONE_FAILED",
                status_code=502,
            )
        return mirror_dir

    def discover_stable_commits(self, repo_key: str, limit: int = 8) -> List[CommitCandidate]:
        """List recent stable release tags and their full 40-character commit SHAs."""
        mirror = self.ensure_mirror(repo_key)
        # List tags sorted by creator date descending
        proc = self._run(
            [
                "git",
                "for-each-ref",
                "--sort=-creatordate",
                f"--count={limit * 2}",
                "--format=%(refname:short)|%(objectname)|%(*objectname)|%(creatordate:iso-strict)|%(contents:subject)",
                "refs/tags",
            ],
            cwd=mirror,
        )
        candidates: List[CommitCandidate] = []
        if proc.returncode == 0:
            for line in proc.stdout.splitlines():
                parts = line.split("|", 4)
                if len(parts) < 5:
                    continue
                tag, obj_sha, peeled_sha, dt, subj = parts
                # Skip pre-release alpha/beta/rc tags
                if re.search(r"(alpha|beta|rc|dev)", tag, re.I):
                    continue
                sha = peeled_sha.strip() or obj_sha.strip()
                if len(sha) == 40:
                    candidates.append(
                        CommitCandidate(tag=tag.strip(), commit_sha=sha, subject=subj.strip(), commit_date=dt.strip())
                    )
                if len(candidates) >= limit:
                    break

        if not candidates:
            # Fallback to recent commits on HEAD
            log_proc = self._run(
                ["git", "log", f"-n{limit}", "--format=%H|%cI|%s"],
                cwd=mirror,
            )
            for line in log_proc.stdout.splitlines():
                parts = line.split("|", 2)
                if len(parts) == 3 and len(parts[0]) == 40:
                    candidates.append(
                        CommitCandidate(commit_sha=parts[0], commit_date=parts[1], subject=parts[2])
                    )
        return candidates

    def checkout_clean_baseline(
        self,
        repo_key: str,
        ref: Optional[str] = None,
        dest_dir: Optional[Path] = None,
    ) -> tuple[ApprovedRepositorySpec, Path, str, str]:
        """Clone an isolated working tree at an exact commit SHA and verify it is 100% clean."""
        spec = get_approved_repository(repo_key)
        mirror = self.ensure_mirror(repo_key)
        selected_ref = validate_git_ref(ref) or spec.default_base_commit or spec.default_stable_tag

        safe_slug = spec.repo_key.replace("/", "__")
        target = (dest_dir or (self.cache_root / "checkouts" / f"{safe_slug}_{selected_ref[:12]}")).resolve()
        if target.exists():
            safe_rmtree(target)
        target.parent.mkdir(parents=True, exist_ok=True)

        clone_proc = self._run(
            ["git", "clone", "-c", "core.autocrlf=false", "--no-checkout", str(mirror), str(target)],
            cwd=target.parent,
            timeout=120,
        )
        if clone_proc.returncode != 0:
            raise AutoBenchError(
                message=f"Local clone from mirror failed: {clone_proc.stderr.strip()}",
                code="GIT_CHECKOUT_FAILED",
                status_code=500,
            )

        co_proc = self._run(["git", "checkout", "--detach", selected_ref], cwd=target)
        if co_proc.returncode != 0:
            raise ValidationFailureError(
                f"Invalid commit or tag '{selected_ref}' for {spec.repo_key}: {co_proc.stderr.strip()}"
            )

        sha = self._run(["git", "rev-parse", "HEAD"], cwd=target).stdout.strip()
        if len(sha) != 40:
            raise AutoBenchError(f"Expected 40-char commit SHA, got '{sha}'.", code="INVALID_COMMIT")

        status = self._run(["git", "status", "--porcelain"], cwd=target).stdout.strip()
        if status:
            raise ValidationFailureError(f"Working tree is dirty after checkout: {status}")

        return spec, target, sha, selected_ref

    def validate_baseline(
        self,
        repo_key: str,
        ref: Optional[str] = None,
        use_docker: bool = True,
        save_logs_dir: Optional[Path] = None,
    ) -> BaselineValidationReport:
        """Full baseline integrity check: clean checkout, install, build, and official test suite."""
        t0 = time.perf_counter()
        spec, checkout_dir, commit_sha, selected_ref = self.checkout_clean_baseline(repo_key, ref=ref)

        # Verify working tree is strictly clean before running build/test
        dirty_check = self._run(["git", "status", "--porcelain"], cwd=checkout_dir).stdout.strip()
        if dirty_check:
            raise ValidationFailureError(f"Refusing baseline validation on dirty working tree: {dirty_check}")

        if spec.repo_key == "pallets/click":
            report = self._validate_python_click_baseline(
                spec=spec,
                checkout_dir=checkout_dir,
                commit_sha=commit_sha,
                selected_ref=selected_ref,
                use_docker=use_docker,
                t0=t0,
            )
        else:
            report = self._validate_generic_docker_baseline(
                spec=spec,
                checkout_dir=checkout_dir,
                commit_sha=commit_sha,
                selected_ref=selected_ref,
                t0=t0,
            )

        if save_logs_dir is not None:
            save_logs_dir.mkdir(parents=True, exist_ok=True)
            (save_logs_dir / "baseline_validation.json").write_text(
                report.model_dump_json(indent=2), encoding="utf-8"
            )
            (save_logs_dir / "baseline_install.log").write_text(report.install_log, encoding="utf-8")
            (save_logs_dir / "baseline_tests.log").write_text(report.test_log, encoding="utf-8")

        return report

    def _validate_python_click_baseline(
        self,
        *,
        spec: ApprovedRepositorySpec,
        checkout_dir: Path,
        commit_sha: str,
        selected_ref: str,
        use_docker: bool,
        t0: float,
    ) -> BaselineValidationReport:
        existing_test_files = sorted(
            p.relative_to(checkout_dir).as_posix()
            for p in (checkout_dir / "tests").rglob("test_*.py")
        )

        # Run inside an isolated Docker container (never mutates host or checkout_dir)
        docker_script = (
            "set -euo pipefail; "
            "apt-get update -qq && apt-get install -y -qq --no-install-recommends less > /dev/null; "
            "cp -r /src /tmp/repo && cd /tmp/repo; "
            "python -m pip install --no-cache-dir -q pytest && "
            "python -m pip install --no-cache-dir -e . && "
            "echo '===AUTOBENCH_INSTALL_OK===' && "
            "pytest --collect-only -q > /tmp/collected.txt && "
            "pytest -q"
        )

        if use_docker:
            cmd = [
                "docker",
                "run",
                "--rm",
                "-v",
                f"{checkout_dir.resolve()}:/src:ro",
                spec.docker_base_image,
                "bash",
                "-c",
                docker_script,
            ]
            proc = self._run(cmd, cwd=checkout_dir, timeout=300)
            combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
            install_part, _, test_part = combined.partition("===AUTOBENCH_INSTALL_OK===")
            install_ok = "===AUTOBENCH_INSTALL_OK===" in combined
            install_rc = 0 if install_ok else (proc.returncode or 1)
            test_rc = proc.returncode if install_ok else 1
            validated_in_docker = True
        else:
            # Isolated local venv fallback (strictly inside temp dir)
            venv_dir = checkout_dir.parent / f"venv_{commit_sha[:10]}"
            safe_rmtree(venv_dir)
            import sys

            self._run([sys.executable, "-m", "venv", str(venv_dir)], cwd=checkout_dir, timeout=60)
            vpy = venv_dir / ("Scripts/python.exe" if (venv_dir / "Scripts/python.exe").exists() else "bin/python")
            inst = self._run([str(vpy), "-m", "pip", "install", "-q", "pytest", "-e", "."], cwd=checkout_dir, timeout=180)
            install_part = inst.stdout + "\n" + inst.stderr
            install_rc = inst.returncode
            if install_rc == 0:
                tst = self._run([str(vpy), "-m", "pytest", "-q"], cwd=checkout_dir, timeout=180)
                test_part = tst.stdout + "\n" + tst.stderr
                test_rc = tst.returncode
            else:
                test_part = ""
                test_rc = 1
            safe_rmtree(venv_dir)
            validated_in_docker = False

        passed = failed = skipped = 0
        m_p = re.search(r"(\d+)\s+passed", test_part)
        m_f = re.search(r"(\d+)\s+failed", test_part)
        m_s = re.search(r"(\d+)\s+skipped", test_part)
        if m_p:
            passed = int(m_p.group(1))
        if m_f:
            failed = int(m_f.group(1))
        if m_s:
            skipped = int(m_s.group(1))

        # Re-verify checkout_dir stayed completely untouched & clean
        clean_after = self._run(["git", "status", "--porcelain"], cwd=checkout_dir).stdout.strip() == ""
        baseline_ok = install_rc == 0 and test_rc == 0 and passed > 0 and failed == 0 and clean_after

        return BaselineValidationReport(
            repo_key=spec.repo_key,
            repo_url=spec.url,
            language=spec.language,
            base_commit=commit_sha,
            selected_ref=selected_ref,
            working_tree_clean=clean_after,
            checkout_path=str(checkout_dir),
            install_command=spec.install_command,
            build_command=spec.build_command,
            test_command=spec.test_command,
            install_exit_code=install_rc,
            build_exit_code=install_rc,
            test_exit_code=test_rc,
            passed_tests=passed,
            failed_tests=failed,
            skipped_tests=skipped,
            existing_test_files=existing_test_files,
            validated_in_docker=validated_in_docker,
            baseline_passed=baseline_ok,
            error_message=None if baseline_ok else f"Baseline validation failed (install={install_rc}, test={test_rc}).",
            install_log=install_part[-10000:],
            build_log=install_part[-5000:],
            test_log=test_part[-15000:],
            duration_ms=int((time.perf_counter() - t0) * 1000),
        )

    def _validate_generic_docker_baseline(
        self,
        *,
        spec: ApprovedRepositorySpec,
        checkout_dir: Path,
        commit_sha: str,
        selected_ref: str,
        t0: float,
    ) -> BaselineValidationReport:
        if spec.repo_key == "colinhacks/zod":
            script = (
                "set -euo pipefail; cp -r /src /tmp/repo && cd /tmp/repo; "
                "corepack enable && pnpm install --frozen-lockfile && pnpm build && "
                "echo '===AUTOBENCH_INSTALL_OK===' && pnpm test"
            )
        else:
            # open-source-parsers/jsoncpp
            script = (
                "set -euo pipefail; apt-get update -qq && apt-get install -y -qq cmake > /dev/null; "
                "cp -r /src /tmp/repo && cd /tmp/repo; "
                "cmake -B build -DCMAKE_BUILD_TYPE=Release -DJSONCPP_WITH_TESTS=ON && cmake --build build -j && "
                "echo '===AUTOBENCH_INSTALL_OK===' && ctest --test-dir build --output-on-failure"
            )

        proc = self._run(
            [
                "docker",
                "run",
                "--rm",
                "-v",
                f"{checkout_dir.resolve()}:/src:ro",
                spec.docker_base_image,
                "bash",
                "-c",
                script,
            ],
            cwd=checkout_dir,
            timeout=420,
        )
        combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
        install_part, _, test_part = combined.partition("===AUTOBENCH_INSTALL_OK===")
        install_ok = "===AUTOBENCH_INSTALL_OK===" in combined
        install_rc = 0 if install_ok else (proc.returncode or 1)
        test_rc = proc.returncode if install_ok else 1
        clean_after = self._run(["git", "status", "--porcelain"], cwd=checkout_dir).stdout.strip() == ""
        baseline_ok = install_rc == 0 and test_rc == 0 and clean_after

        return BaselineValidationReport(
            repo_key=spec.repo_key,
            repo_url=spec.url,
            language=spec.language,
            base_commit=commit_sha,
            selected_ref=selected_ref,
            working_tree_clean=clean_after,
            checkout_path=str(checkout_dir),
            install_command=spec.install_command,
            build_command=spec.build_command,
            test_command=spec.test_command,
            install_exit_code=install_rc,
            build_exit_code=install_rc,
            test_exit_code=test_rc,
            validated_in_docker=True,
            baseline_passed=baseline_ok,
            error_message=None if baseline_ok else f"Baseline validation failed (install={install_rc}, test={test_rc}).",
            install_log=install_part[-10000:],
            build_log=install_part[-5000:],
            test_log=test_part[-15000:],
            duration_ms=int((time.perf_counter() - t0) * 1000),
        )
