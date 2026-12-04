"""Isolated code execution sandbox: hardened Docker executor + explicit local_dev fallback."""

from __future__ import annotations

import re
import subprocess
import sys
import time
import uuid
from abc import ABC, abstractmethod
from pathlib import Path
from typing import List, Optional, Tuple

from app.core.config import Settings, get_settings
from app.core.errors import SandboxExecutionError
from app.core.logging import get_logger
from app.core.security import build_sanitized_subprocess_env
from app.schemas.agents import SandboxExecutionRecord

logger = get_logger(__name__)


def parse_pytest_counts(output: str) -> Tuple[int, int, int]:
    """Extract (passed, failed, errors) counts from pytest stdout/stderr."""
    passed = failed = errors = 0
    # Match pytest summary lines like "5 passed, 1 failed, 2 errors in 0.12s"
    m_pass = re.search(r"(\d+)\s+passed", output)
    m_fail = re.search(r"(\d+)\s+failed", output)
    m_err = re.search(r"(\d+)\s+error", output)
    if m_pass:
        passed = int(m_pass.group(1))
    if m_fail:
        failed = int(m_fail.group(1))
    if m_err:
        errors = int(m_err.group(1))
    return passed, failed, errors


class BaseSandboxExecutor(ABC):
    """Abstract sandbox executor for untrusted repository code and pytest runs."""

    backend_name: str = "base"
    is_fully_isolated: bool = False

    @abstractmethod
    def run_pytest(
        self,
        work_dir: Path,
        test_targets: List[str],
        phase: str,
        timeout_seconds: Optional[int] = None,
    ) -> SandboxExecutionRecord:
        """Execute pytest targets inside the workspace and return structured evidence."""


class DockerSandboxExecutor(BaseSandboxExecutor):
    """Runs untrusted repository code in ephemeral, hardened Docker containers.

    Security controls enforced:
    - Ephemeral container (--rm) with guaranteed force-removal on timeout
    - Network disabled by default (--network=none)
    - CPU, memory, and PID limits (--cpus, --memory, --pids-limit)
    - Non-root user execution (--user 1000:1000)
    - All Linux capabilities dropped (--cap-drop=ALL) and no-new-privileges
    - Sanitized environment variables (zero API keys exposed)
    """

    backend_name = "docker"
    is_fully_isolated = True

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()

    def build_docker_command(
        self,
        container_name: str,
        work_dir: Path,
        test_targets: List[str],
    ) -> List[str]:
        cmd = [
            "docker",
            "run",
            "--rm",
            "--name",
            container_name,
            "--cpus",
            str(self.settings.sandbox_cpu_limit),
            "--memory",
            str(self.settings.sandbox_memory_limit),
            "--pids-limit",
            str(self.settings.sandbox_pids_limit),
            "--user",
            "1000:1000",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "-e",
            "PYTHONDONTWRITEBYTECODE=1",
            "-e",
            "HOME=/tmp",
            "-e",
            "PYTHONPATH=/workspace",
            "-v",
            f"{work_dir.resolve()}:/workspace:rw",
            "-w",
            "/workspace",
        ]
        if self.settings.sandbox_network_disabled:
            cmd.append("--network=none")
        cmd.append(self.settings.sandbox_docker_image)
        cmd.extend(["python", "-m", "pytest", "-v", "--tb=short", *test_targets])
        return cmd

    def is_docker_available(self) -> bool:
        try:
            proc = subprocess.run(
                ["docker", "info", "--format", "{{.ServerVersion}}"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            return proc.returncode == 0
        except Exception:
            return False

    def run_pytest(
        self,
        work_dir: Path,
        test_targets: List[str],
        phase: str,
        timeout_seconds: Optional[int] = None,
    ) -> SandboxExecutionRecord:
        timeout = timeout_seconds or self.settings.sandbox_timeout_seconds
        container_name = f"autobench-sbx-{uuid.uuid4().hex[:10]}"
        cmd = self.build_docker_command(container_name, work_dir, test_targets)
        t0 = time.perf_counter()
        timed_out = False

        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
                env=build_sanitized_subprocess_env(),
            )
            exit_code = proc.returncode
            stdout = proc.stdout
            stderr = proc.stderr
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            exit_code = 124
            stdout = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
            stderr = f"Sandbox execution timed out after {timeout}s."
            # Force-remove hung container
            subprocess.run(["docker", "rm", "-f", container_name], capture_output=True, timeout=10, check=False)
        except FileNotFoundError as exc:
            raise SandboxExecutionError(
                "Docker CLI is not installed. Install Docker or explicitly enable EXECUTION_BACKEND=local_dev_subprocess."
            ) from exc

        duration_ms = int((time.perf_counter() - t0) * 1000)
        passed, failed, errors = parse_pytest_counts(stdout + "\n" + stderr)
        return SandboxExecutionRecord(
            phase=phase,
            command=" ".join(["pytest", "-v", *test_targets]),
            sandbox_backend=self.backend_name,
            is_fully_isolated=True,
            exit_code=exit_code,
            passed_count=passed,
            failed_count=failed,
            error_count=errors,
            stdout=stdout[-12000:],
            stderr=stderr[-6000:],
            duration_ms=duration_ms,
            timed_out=timed_out,
        )


class LocalDevSubprocessExecutor(BaseSandboxExecutor):
    """Explicit non-isolated local development executor when Docker daemon is unavailable.

    SECURITY DISCLOSURE: Does NOT enforce kernel/network/filesystem container isolation.
    Every execution record explicitly sets `is_fully_isolated=False` so results are
    never misrepresented as fully sandboxed.
    """

    backend_name = "local_dev_subprocess"
    is_fully_isolated = False

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self.settings = settings or get_settings()

    def run_pytest(
        self,
        work_dir: Path,
        test_targets: List[str],
        phase: str,
        timeout_seconds: Optional[int] = None,
    ) -> SandboxExecutionRecord:
        timeout = timeout_seconds or self.settings.sandbox_timeout_seconds
        cmd = [sys.executable, "-m", "pytest", "-v", "--tb=short", *test_targets]
        env = build_sanitized_subprocess_env()
        env["PYTHONPATH"] = str(work_dir.resolve())

        t0 = time.perf_counter()
        timed_out = False
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(work_dir),
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
            exit_code = proc.returncode
            stdout = proc.stdout
            stderr = proc.stderr
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            exit_code = 124
            stdout = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
            stderr = f"Local dev subprocess timed out after {timeout}s."

        duration_ms = int((time.perf_counter() - t0) * 1000)
        passed, failed, errors = parse_pytest_counts(stdout + "\n" + stderr)
        return SandboxExecutionRecord(
            phase=phase,
            command=" ".join(["python", "-m", "pytest", "-v", *test_targets]),
            sandbox_backend=self.backend_name,
            is_fully_isolated=False,
            exit_code=exit_code,
            passed_count=passed,
            failed_count=failed,
            error_count=errors,
            stdout=stdout[-12000:],
            stderr=stderr[-6000:],
            duration_ms=duration_ms,
            timed_out=timed_out,
        )


def build_sandbox_executor(settings: Optional[Settings] = None) -> BaseSandboxExecutor:
    cfg = settings or get_settings()
    if cfg.execution_backend == "local_dev_subprocess":
        return LocalDevSubprocessExecutor(settings=cfg)

    docker_exec = DockerSandboxExecutor(settings=cfg)
    if docker_exec.is_docker_available():
        return docker_exec

    if cfg.app_env == "development":
        logger.warning(
            "Docker daemon unreachable in development mode; degrading to explicit non-isolated local_dev_subprocess.",
            extra={"extra_fields": {"is_fully_isolated": False}},
        )
        return LocalDevSubprocessExecutor(settings=cfg)

    raise SandboxExecutionError(
        "Docker daemon is required when EXECUTION_BACKEND=docker outside development mode."
    )
