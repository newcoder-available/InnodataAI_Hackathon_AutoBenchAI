"""Structured exception taxonomy and FastAPI error handlers."""

from __future__ import annotations

from typing import Any, Dict, Optional

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.core.logging import get_correlation_id


class AutoBenchError(Exception):
    """Base error with machine-readable code and HTTP status."""

    def __init__(
        self,
        message: str,
        code: str = "INTERNAL_ERROR",
        status_code: int = 500,
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or {}


class SecurityViolationError(AutoBenchError):
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(message=message, code="SECURITY_VIOLATION", status_code=400, details=details)


class NotFoundError(AutoBenchError):
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(message=message, code="NOT_FOUND", status_code=404, details=details)


class ValidationFailureError(AutoBenchError):
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(message=message, code="VALIDATION_ERROR", status_code=422, details=details)


class SandboxExecutionError(AutoBenchError):
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(message=message, code="SANDBOX_ERROR", status_code=503, details=details)


class AgentExecutionError(AutoBenchError):
    def __init__(
        self,
        message: str,
        error_category: str = "AGENT_ERROR",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message=message, code=error_category, status_code=500, details=details)
        self.error_category = error_category


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AutoBenchError)
    async def handle_autobench_error(request: Request, exc: AutoBenchError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "correlation_id": get_correlation_id(),
                    "details": exc.details,
                }
            },
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "UNEXPECTED_ERROR",
                    "message": str(exc),
                    "correlation_id": get_correlation_id(),
                    "details": {},
                }
            },
        )
