"""BaseAgent framework with retries, exponential backoff, timeouts, tracing, and audit trails."""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeoutError
from datetime import datetime, timezone
from typing import Any, Dict, Generic, Optional, TypeVar

from sqlalchemy.orm import Session

from app.core.errors import AgentExecutionError
from app.core.logging import get_correlation_id, get_logger
from app.db.models import AgentExecution, AgentExecutionStatus, AuditEvent

InputT = TypeVar("InputT")
OutputT = TypeVar("OutputT")

logger = get_logger(__name__)


class BaseAgent(ABC, Generic[InputT, OutputT]):
    """Abstract base class enforcing enterprise reliability boundaries on all 7 agents."""

    agent_name: str = "BaseAgent"
    prompt_version: str = "v1.0.0"

    def __init__(
        self,
        max_retries: int = 2,
        base_backoff_seconds: float = 0.25,
        timeout_seconds: int = 120,
    ) -> None:
        self.max_retries = max_retries
        self.base_backoff_seconds = base_backoff_seconds
        self.timeout_seconds = timeout_seconds

    @abstractmethod
    def _execute(self, payload: InputT) -> OutputT:
        """Implement the agent's core domain logic."""

    def _summarize_input(self, payload: InputT) -> Dict[str, Any]:
        return {"type": type(payload).__name__}

    def _summarize_output(self, result: OutputT) -> Dict[str, Any]:
        return {"type": type(result).__name__}

    def run(
        self,
        payload: InputT,
        *,
        db: Optional[Session] = None,
        workflow_id: Optional[str] = None,
        task_id: Optional[str] = None,
        team_id: str = "default",
        step_name: str = "",
        generation_mode: str = "local_dev",
    ) -> OutputT:
        correlation_id = get_correlation_id()
        execution_row: Optional[AgentExecution] = None
        started_at = datetime.now(timezone.utc)
        t0 = time.perf_counter()

        if db is not None:
            execution_row = AgentExecution(
                workflow_id=workflow_id,
                task_id=task_id,
                correlation_id=correlation_id,
                agent_name=self.agent_name,
                step_name=step_name or self.agent_name,
                status=AgentExecutionStatus.RUNNING.value,
                attempt=1,
                max_attempts=self.max_retries + 1,
                generation_mode=generation_mode,
                prompt_version=self.prompt_version,
                input_summary=self._summarize_input(payload),
                started_at=started_at,
            )
            db.add(execution_row)
            db.add(
                AuditEvent(
                    team_id=team_id,
                    correlation_id=correlation_id,
                    workflow_id=workflow_id,
                    task_id=task_id,
                    event_type="AGENT_STARTED",
                    actor=self.agent_name,
                    severity="INFO",
                    message=f"{self.agent_name} started ({step_name or 'run'})",
                    payload=execution_row.input_summary,
                )
            )
            db.commit()

        last_error: Optional[Exception] = None
        for attempt in range(1, self.max_retries + 2):
            if execution_row is not None and db is not None:
                execution_row.attempt = attempt
                if attempt > 1:
                    execution_row.status = AgentExecutionStatus.RETRYING.value
                    db.commit()

            try:
                with ThreadPoolExecutor(max_workers=1) as pool:
                    future = pool.submit(self._execute, payload)
                    result = future.result(timeout=self.timeout_seconds)

                elapsed_ms = int((time.perf_counter() - t0) * 1000)
                out_summary = self._summarize_output(result)
                logger.info(
                    f"{self.agent_name} succeeded",
                    extra={"extra_fields": {"agent": self.agent_name, "duration_ms": elapsed_ms, "attempt": attempt}},
                )
                if execution_row is not None and db is not None:
                    execution_row.status = AgentExecutionStatus.SUCCEEDED.value
                    execution_row.output_summary = out_summary
                    execution_row.completed_at = datetime.now(timezone.utc)
                    execution_row.duration_ms = elapsed_ms
                    db.add(
                        AuditEvent(
                            team_id=team_id,
                            correlation_id=correlation_id,
                            workflow_id=workflow_id,
                            task_id=task_id,
                            event_type="AGENT_SUCCEEDED",
                            actor=self.agent_name,
                            severity="INFO",
                            message=f"{self.agent_name} completed in {elapsed_ms}ms",
                            payload=out_summary,
                        )
                    )
                    db.commit()
                return result

            except FutureTimeoutError as exc:
                last_error = AgentExecutionError(
                    message=f"{self.agent_name} timed out after {self.timeout_seconds}s",
                    error_category="AGENT_TIMEOUT",
                )
                logger.warning(str(last_error), extra={"extra_fields": {"attempt": attempt}})
            except Exception as exc:
                last_error = exc
                logger.warning(
                    f"{self.agent_name} attempt {attempt} failed: {exc}",
                    extra={"extra_fields": {"agent": self.agent_name, "attempt": attempt}},
                )

            if attempt <= self.max_retries:
                time.sleep(self.base_backoff_seconds * (2 ** (attempt - 1)))

        elapsed_ms = int((time.perf_counter() - t0) * 1000)
        error_category = getattr(last_error, "error_category", type(last_error).__name__ if last_error else "UNKNOWN")
        if execution_row is not None and db is not None:
            execution_row.status = AgentExecutionStatus.FAILED.value
            execution_row.error_category = str(error_category)
            execution_row.error_message = str(last_error)
            execution_row.completed_at = datetime.now(timezone.utc)
            execution_row.duration_ms = elapsed_ms
            db.add(
                AuditEvent(
                    team_id=team_id,
                    correlation_id=correlation_id,
                    workflow_id=workflow_id,
                    task_id=task_id,
                    event_type="AGENT_FAILED",
                    actor=self.agent_name,
                    severity="ERROR",
                    message=f"{self.agent_name} failed: {last_error}",
                    payload={"error_category": str(error_category), "attempts": self.max_retries + 1},
                )
            )
            db.commit()

        if isinstance(last_error, AgentExecutionError):
            raise last_error
        raise AgentExecutionError(
            message=f"{self.agent_name} failed after {self.max_retries + 1} attempts: {last_error}",
            error_category=str(error_category),
        ) from last_error
