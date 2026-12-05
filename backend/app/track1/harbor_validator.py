"""Agent 6 (Validation): Automated Harbor 0.25.x Docker NOP & Oracle Validation Engine."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from app.core.security import build_sanitized_subprocess_env
from app.track1.harbor_packager import get_harbor_version


class HarborTrialResult(BaseModel):
    agent: Literal["nop", "oracle"]
    command: str
    output_dir: str
    exit_code: int
    reward: Optional[float] = None
    regression_passed: Optional[bool] = None
    feature_passed_count: int = 0
    feature_failed_count: int = 0
    feature_error_count: int = 0
    regression_passed_count: int = 0
    regression_failed_count: int = 0
    exception_info: Optional[str] = None
    stdout_tail: str = ""
    stderr_tail: str = ""
    duration_ms: int = 0
    executed_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class HarborTaskValidationSummary(BaseModel):
    task_id: str
    task_dir: str
    harbor_version: str
    classification: Literal["PASS", "FAIL", "ENVIRONMENT ERROR", "QUALITY REJECTED"]
    nop: HarborTrialResult
    oracle: HarborTrialResult
    failure_reasons: List[str] = Field(default_factory=list)
    validated_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class HarborValidationEngine:
    """Executes real Harbor 0.25.x `nop` and `oracle` Docker trials and classifies outcomes."""

    def __init__(self, timeout_seconds: int = 420) -> None:
        self.timeout_seconds = timeout_seconds

    def _run_harbor_trial(
        self,
        *,
        task_dir: Path,
        agent: Literal["nop", "oracle"],
        output_dir: Path,
    ) -> HarborTrialResult:
        output_dir.mkdir(parents=True, exist_ok=True)
        cli_args = [
            "harbor",
            "run",
            "-p",
            str(task_dir.resolve()),
            "-a",
            agent,
            "-k",
            "1",
            "-o",
            str(output_dir.resolve()),
            "--no-delete",
            "-y",
        ]
        display_cmd = (
            f"harbor run -p {task_dir.resolve()} -a {agent} -k 1 -o {output_dir.resolve()} --no-delete -y"
        )

        # Invoke Harbor 0.25.x Typer CLI via signed Python interpreter (works even under Windows App Control)
        py_cmd = [
            sys.executable,
            "-c",
            "import sys; sys.argv = sys.argv[1:]; from harbor.cli.main import app; app()",
            *cli_args,
        ]
        # Preserve OS & Docker CLI plugin paths while stripping model API keys / secrets
        secret_markers = ("API_KEY", "SECRET", "TOKEN", "PASSWORD", "CREDENTIAL")
        env = {
            k: v
            for k, v in os.environ.items()
            if not any(m in k.upper() for m in secret_markers)
        }
        env["PYTHONUTF8"] = "1"
        env["PYTHONDONTWRITEBYTECODE"] = "1"

        t0 = time.perf_counter()
        try:
            proc = subprocess.run(
                py_cmd,
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
                check=False,
                env=env,
            )
            exit_code = proc.returncode
            stdout = proc.stdout or ""
            stderr = proc.stderr or ""
        except subprocess.TimeoutExpired as exc:
            return HarborTrialResult(
                agent=agent,
                command=display_cmd,
                output_dir=str(output_dir.resolve()),
                exit_code=124,
                reward=None,
                exception_info=f"Harbor {agent} trial timed out after {self.timeout_seconds}s.",
                stdout_tail=((exc.stdout or "") if isinstance(exc.stdout, str) else "")[-4000:],
                stderr_tail=((exc.stderr or "") if isinstance(exc.stderr, str) else "")[-4000:],
                duration_ms=int((time.perf_counter() - t0) * 1000),
            )

        duration_ms = int((time.perf_counter() - t0) * 1000)
        parsed = self._parse_trial_outputs(output_dir)

        return HarborTrialResult(
            agent=agent,
            command=display_cmd,
            output_dir=str(output_dir.resolve()),
            exit_code=exit_code,
            reward=parsed["reward"],
            regression_passed=parsed["regression_passed"],
            feature_passed_count=parsed["feature_passed_count"],
            feature_failed_count=parsed["feature_failed_count"],
            feature_error_count=parsed["feature_error_count"],
            regression_passed_count=parsed["regression_passed_count"],
            regression_failed_count=parsed["regression_failed_count"],
            exception_info=parsed["exception_info"],
            stdout_tail=stdout[-4000:],
            stderr_tail=stderr[-4000:],
            duration_ms=duration_ms,
        )

    def _parse_trial_outputs(self, output_dir: Path) -> Dict[str, Any]:
        result: Dict[str, Any] = {
            "reward": None,
            "regression_passed": None,
            "feature_passed_count": 0,
            "feature_failed_count": 0,
            "feature_error_count": 0,
            "regression_passed_count": 0,
            "regression_failed_count": 0,
            "exception_info": None,
        }

        # 1. Inspect our structured verifier report (autobench_results.json) if written
        ab_files = sorted(output_dir.rglob("autobench_results.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        if ab_files:
            try:
                ab = json.loads(ab_files[0].read_text(encoding="utf-8"))
                result["reward"] = float(ab["reward"]) if ab.get("reward") is not None else None
                result["regression_passed"] = ab.get("regression_passed")
                feat = ab.get("feature", {})
                reg = ab.get("regression", {})
                result["feature_passed_count"] = int(feat.get("passed", 0))
                result["feature_failed_count"] = int(feat.get("failed", 0))
                result["feature_error_count"] = int(feat.get("errors", 0))
                result["regression_passed_count"] = int(reg.get("passed", 0))
                result["regression_failed_count"] = int(reg.get("failed", 0))
            except Exception:
                pass

        # 2. Inspect Harbor's native reward.txt
        if result["reward"] is None:
            reward_files = sorted(output_dir.rglob("reward.txt"), key=lambda p: p.stat().st_mtime, reverse=True)
            if reward_files:
                try:
                    raw = reward_files[0].read_text(encoding="utf-8").strip()
                    if raw:
                        result["reward"] = float(raw)
                except Exception:
                    pass

        # 3. Inspect Harbor's trial result.json for authoritative reward & exception_info
        trial_results = sorted(output_dir.rglob("result.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        for tr_file in trial_results:
            try:
                data = json.loads(tr_file.read_text(encoding="utf-8"))
                if "verifier_result" in data or "exception_info" in data:
                    if data.get("exception_info"):
                        exc = data["exception_info"]
                        result["exception_info"] = (
                            f"{exc.get('exception_type', 'Error')}: {exc.get('exception_message', '')}"
                            if isinstance(exc, dict)
                            else str(exc)
                        )
                    vr = data.get("verifier_result")
                    if isinstance(vr, dict) and isinstance(vr.get("rewards"), dict):
                        rw = vr["rewards"].get("reward")
                        if rw is not None:
                            result["reward"] = float(rw)
                    break
            except Exception:
                continue

        return result

    def validate_task_package(
        self,
        *,
        task_id: str,
        task_dir: Path,
        evidence_dir: Path,
    ) -> HarborTaskValidationSummary:
        """Execute both NOP and Oracle Harbor 0.25.x Docker validations and classify the task."""
        nop_out = evidence_dir / task_id / "nop"
        oracle_out = evidence_dir / task_id / "oracle"

        nop_res = self._run_harbor_trial(task_dir=task_dir, agent="nop", output_dir=nop_out)
        oracle_res = self._run_harbor_trial(task_dir=task_dir, agent="oracle", output_dir=oracle_out)

        failure_reasons: List[str] = []
        env_error = False

        # Classify environmental crashes (null rewards or Harbor exception_info) separately from test failures!
        if nop_res.reward is None or nop_res.exception_info:
            env_error = True
            failure_reasons.append(
                f"NOP trial environment error (reward={nop_res.reward}, exit={nop_res.exit_code}): "
                f"{nop_res.exception_info or nop_res.stderr_tail[:300]}"
            )
        if oracle_res.reward is None or oracle_res.exception_info:
            env_error = True
            failure_reasons.append(
                f"Oracle trial environment error (reward={oracle_res.reward}, exit={oracle_res.exit_code}): "
                f"{oracle_res.exception_info or oracle_res.stderr_tail[:300]}"
            )

        if env_error:
            classification: Literal["PASS", "FAIL", "ENVIRONMENT ERROR", "QUALITY REJECTED"] = "ENVIRONMENT ERROR"
        else:
            if nop_res.reward != 0.0:
                failure_reasons.append(
                    f"NOP baseline unexpectedly scored reward={nop_res.reward} (expected 0.0 — feature tests must fail on untouched baseline)."
                )
            if nop_res.regression_passed is False:
                failure_reasons.append("NOP baseline had unexpected regression test failures.")
            if oracle_res.reward != 1.0:
                failure_reasons.append(
                    f"Oracle reference solution scored reward={oracle_res.reward} (expected 1.0)."
                )
            if oracle_res.regression_passed is False:
                failure_reasons.append("Oracle reference solution broke existing regression tests.")

            classification = "PASS" if not failure_reasons else "FAIL"

        summary = HarborTaskValidationSummary(
            task_id=task_id,
            task_dir=str(task_dir.resolve()),
            harbor_version=get_harbor_version(),
            classification=classification,
            nop=nop_res,
            oracle=oracle_res,
            failure_reasons=failure_reasons,
        )
        (evidence_dir / task_id).mkdir(parents=True, exist_ok=True)
        (evidence_dir / task_id / "harbor_validation_summary.json").write_text(
            summary.model_dump_json(indent=2), encoding="utf-8"
        )
        return summary
