"""Isolated Git repository onboarding, snapshot pinning, and diff management."""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import tempfile
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

from app.core.config import Settings, get_settings
from app.core.errors import AutoBenchError, SecurityViolationError
from app.core.logging import get_logger
from app.core.security import (
    assert_path_within,
    build_sanitized_subprocess_env,
    safe_extract_zip,
    validate_git_ref,
    validate_repository_url,
)

logger = get_logger(__name__)


def _handle_remove_readonly(func, path, _exc_info) -> None:
    """Ensure read-only .git pack files on Windows can be cleaned up cleanly."""
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except OSError:
        pass


def safe_rmtree(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path, onerror=_handle_remove_readonly)


@dataclass
class SnapshotResult:
    repo_name: str
    branch: str
    commit_sha: str
    snapshot_path: Path
    file_count: int


class GitService:
    """Manages isolated Git workspaces, baseline commits, and unified diffs.

    Never modifies the caller's original repository; every operation runs inside
    an isolated workspace directory under `settings.workspaces_path`.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.settings.ensure_directories()

    def _run_git(
        self,
        args: List[str],
        cwd: Path,
        timeout: int = 60,
        check: bool = True,
    ) -> subprocess.CompletedProcess[str]:
        cmd = ["git", *args]
        env = build_sanitized_subprocess_env()
        env["GIT_TERMINAL_PROMPT"] = "0"
        proc = subprocess.run(
            cmd,
            cwd=str(cwd),
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        if check and proc.returncode != 0:
            raise AutoBenchError(
                message=f"Git command failed ({' '.join(args[:3])}): {proc.stderr.strip() or proc.stdout.strip()}",
                code="GIT_OPERATION_FAILED",
                status_code=400,
                details={"exit_code": proc.returncode},
            )
        return proc

    def _init_git_commit(self, repo_dir: Path, branch: str = "main", message: str = "Baseline snapshot") -> Tuple[str, str]:
        """Initialize a clean git repo on an imported archive/demo directory and pin a commit SHA."""
        if not (repo_dir / ".git").exists():
            self._run_git(["init", "-b", branch], cwd=repo_dir)
            self._run_git(["config", "core.autocrlf", "false"], cwd=repo_dir)
            self._run_git(["config", "user.name", "AutoBench Snapshot"], cwd=repo_dir)
            self._run_git(["config", "user.email", "snapshot@autobench.local"], cwd=repo_dir)
            self._run_git(["add", "-A"], cwd=repo_dir)
            self._run_git(["commit", "-m", message], cwd=repo_dir)
        sha = self._run_git(["rev-parse", "HEAD"], cwd=repo_dir).stdout.strip()
        active_branch = self._run_git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=repo_dir).stdout.strip()
        return active_branch, sha

    def _count_files(self, repo_dir: Path) -> int:
        count = 0
        for root, dirs, files in os.walk(repo_dir):
            dirs[:] = [d for d in dirs if d not in {".git", "__pycache__", ".pytest_cache", "node_modules", ".venv"}]
            count += len(files)
        return count

    def onboard_from_url(
        self,
        repo_id: str,
        url: str,
        branch: Optional[str] = None,
        commit_sha: Optional[str] = None,
    ) -> SnapshotResult:
        """Clone an external HTTPS Git repo or the bundled local demo repository into an isolated snapshot."""
        safe_url = validate_repository_url(url, allow_local_demo=self.settings.allow_local_demo_repo)
        safe_branch = validate_git_ref(branch)
        safe_commit = validate_git_ref(commit_sha)

        dest = self.settings.workspaces_path / "snapshots" / f"{repo_id}_{uuid.uuid4().hex[:8]}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        assert_path_within(self.settings.workspaces_path, dest)

        if safe_url in {"demo://orderflow", "local://demo_repo"}:
            return self._create_demo_snapshot(dest=dest, branch=safe_branch or "main")

        clone_args = ["clone", "--no-tags"]
        if safe_branch and not safe_commit:
            clone_args.extend(["--branch", safe_branch, "--depth", "1"])
        clone_args.extend(["--", safe_url, str(dest)])

        self._run_git(clone_args, cwd=self.settings.workspaces_path, timeout=120)

        if safe_commit:
            self._run_git(["checkout", safe_commit], cwd=dest)

        sha = self._run_git(["rev-parse", "HEAD"], cwd=dest).stdout.strip()
        active_branch = safe_branch or self._run_git(
            ["rev-parse", "--abbrev-ref", "HEAD"], cwd=dest
        ).stdout.strip()
        repo_name = safe_url.rstrip("/").split("/")[-1].removesuffix(".git") or f"repo-{repo_id[:8]}"

        return SnapshotResult(
            repo_name=repo_name,
            branch=active_branch,
            commit_sha=sha,
            snapshot_path=dest,
            file_count=self._count_files(dest),
        )

    def _create_demo_snapshot(self, dest: Path, branch: str = "main") -> SnapshotResult:
        demo_src = self.settings.demo_repo_path
        if not demo_src.exists():
            # Also try relative to backend parent
            alt = Path(__file__).resolve().parents[3] / "demo_repo"
            if alt.exists():
                demo_src = alt
            else:
                raise AutoBenchError(
                    message=f"Demo repository not found at '{demo_src}'.",
                    code="DEMO_REPO_MISSING",
                    status_code=500,
                )

        shutil.copytree(
            demo_src,
            dest,
            ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache", "*.pyc"),
        )
        active_branch, sha = self._init_git_commit(
            dest, branch=branch, message="Baseline commit: OrderFlow v0.4.0"
        )
        return SnapshotResult(
            repo_name="orderflow",
            branch=active_branch,
            commit_sha=sha,
            snapshot_path=dest,
            file_count=self._count_files(dest),
        )

    def onboard_from_archive(
        self,
        repo_id: str,
        archive_path: Path,
        repo_name: Optional[str] = None,
        branch: str = "main",
    ) -> SnapshotResult:
        """Safely extract a ZIP upload and initialize an immutable baseline Git commit."""
        safe_branch = validate_git_ref(branch) or "main"
        extract_root = self.settings.workspaces_path / "snapshots" / f"{repo_id}_{uuid.uuid4().hex[:8]}"
        extract_root.parent.mkdir(parents=True, exist_ok=True)
        assert_path_within(self.settings.workspaces_path, extract_root)

        try:
            content_dir = safe_extract_zip(archive_path, extract_root)
            if content_dir != extract_root:
                # Flatten wrapper directory into a clean snapshot directory
                final_dir = extract_root.parent / f"{extract_root.name}_root"
                shutil.move(str(content_dir), str(final_dir))
                safe_rmtree(extract_root)
                extract_root = final_dir

            # Strip any untrusted .git directory from uploaded archive to prevent hook execution
            untrusted_git = extract_root / ".git"
            if untrusted_git.exists():
                safe_rmtree(untrusted_git)

            active_branch, sha = self._init_git_commit(
                extract_root, branch=safe_branch, message="Baseline archive snapshot"
            )
            name = (repo_name or archive_path.stem).strip() or f"archive-{repo_id[:8]}"
            return SnapshotResult(
                repo_name=name,
                branch=active_branch,
                commit_sha=sha,
                snapshot_path=extract_root,
                file_count=self._count_files(extract_root),
            )
        except Exception:
            safe_rmtree(extract_root)
            raise

    def create_isolated_copy(self, snapshot_path: Path, prefix: str = "work") -> Path:
        """Create an isolated temporary clone of the baseline snapshot for an agent or validator."""
        if not snapshot_path.exists():
            raise AutoBenchError(
                message=f"Snapshot path missing: {snapshot_path}",
                code="SNAPSHOT_MISSING",
                status_code=404,
            )
        work_root = self.settings.workspaces_path / "ephemeral"
        work_root.mkdir(parents=True, exist_ok=True)
        work_dir = Path(tempfile.mkdtemp(prefix=f"{prefix}_", dir=str(work_root)))
        shutil.copytree(
            snapshot_path,
            work_dir,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"),
        )
        return work_dir

    def generate_diff(self, work_dir: Path) -> Tuple[str, List[str]]:
        """Generate a clean unified Git diff including newly added files without mutating origin."""
        # Stage untracked files with intent-to-add so `git diff` captures new modules too
        self._run_git(["add", "-N", "."], cwd=work_dir)
        diff_proc = self._run_git(["diff", "--no-color", "--binary"], cwd=work_dir)
        status_proc = self._run_git(["status", "--porcelain"], cwd=work_dir)

        modified: List[str] = []
        for line in status_proc.stdout.splitlines():
            if len(line) >= 4:
                rel = line[3:].strip().strip('"')
                if rel and not rel.startswith("__pycache__"):
                    modified.append(rel.replace("\\", "/"))
        return diff_proc.stdout, sorted(set(modified))

    def apply_patch(self, work_dir: Path, patch_diff: str) -> Tuple[bool, str]:
        """Deterministically verify and apply a unified diff patch to an isolated workspace."""
        if not patch_diff or not patch_diff.strip():
            return False, "Patch diff is empty."

        patch_file = work_dir / ".autobench_candidate.patch"
        try:
            # Write pure LF patch bytes so Windows os.linesep never breaks git apply
            normalized = patch_diff.replace("\r\n", "\n")
            if not normalized.endswith("\n"):
                normalized += "\n"
            patch_file.write_bytes(normalized.encode("utf-8"))

            check_proc = self._run_git(
                ["apply", "--check", "--ignore-whitespace", "--whitespace=nowarn", str(patch_file)],
                cwd=work_dir,
                check=False,
            )
            if check_proc.returncode != 0:
                return False, check_proc.stderr.strip() or check_proc.stdout.strip()

            apply_proc = self._run_git(
                ["apply", "--ignore-whitespace", "--whitespace=nowarn", str(patch_file)],
                cwd=work_dir,
                check=False,
            )
            if apply_proc.returncode != 0:
                return False, apply_proc.stderr.strip() or apply_proc.stdout.strip()
            return True, "Patch applied cleanly."
        finally:
            if patch_file.exists():
                patch_file.unlink()

    def write_files_safely(self, work_dir: Path, files: dict[str, str]) -> List[str]:
        """Write relative files inside an isolated workspace with path-traversal enforcement."""
        written: List[str] = []
        for rel_path, content in files.items():
            clean_rel = rel_path.replace("\\", "/").lstrip("/")
            if ".." in Path(clean_rel).parts or clean_rel.startswith(".git"):
                raise SecurityViolationError(f"Disallowed file path '{rel_path}' in workspace write.")
            target = assert_path_within(work_dir, work_dir / clean_rel)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content.replace("\r\n", "\n").encode("utf-8"))
            written.append(clean_rel)
        return written
