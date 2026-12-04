"""Enterprise security controls: URL allowlisting, archive guards, path & git ref safety."""

from __future__ import annotations

import ipaddress
import os
import re
import zipfile
from pathlib import Path
from typing import Set
from urllib.parse import urlparse

from app.core.errors import SecurityViolationError

ALLOWED_GIT_SCHEMES: Set[str] = {"https", "http"}
SAFE_REF_PATTERN = re.compile(r"^[A-Za-z0-9._/\-]{1,128}$")
SAFE_TEAM_PATTERN = re.compile(r"^[A-Za-z0-9_\-]{1,64}$")
BLOCKED_HOSTNAMES: Set[str] = {
    "localhost",
    "metadata.google.internal",
    "169.254.169.254",
}

MAX_ARCHIVE_FILES = 5000
MAX_ARCHIVE_UNCOMPRESSED_BYTES = 100 * 1024 * 1024  # 100 MB zip-bomb ceiling


def validate_team_id(team_id: str | None) -> str:
    """Validate team/tenant identifier for strict multi-team isolation."""
    cleaned = (team_id or "default").strip()
    if not SAFE_TEAM_PATTERN.match(cleaned):
        raise SecurityViolationError(
            "Invalid team identifier; must be 1-64 alphanumeric, dash, or underscore characters."
        )
    return cleaned


def validate_git_ref(ref: str | None) -> str | None:
    """Ensure branch names or commit SHAs cannot inject git CLI flags or shell syntax."""
    if ref is None:
        return None
    cleaned = ref.strip()
    if not cleaned:
        return None
    if cleaned.startswith("-") or ".." in cleaned or not SAFE_REF_PATTERN.match(cleaned):
        raise SecurityViolationError(
            f"Unsafe Git reference '{ref}'. References cannot start with '-' or contain '..'."
        )
    return cleaned


def validate_repository_url(url: str, allow_local_demo: bool = False) -> str:
    """Validate repository URLs and reject unsafe protocols, command injection, and SSRF hosts."""
    cleaned = url.strip()
    if not cleaned:
        raise SecurityViolationError("Repository URL must not be empty.")

    if allow_local_demo and cleaned in {"demo://orderflow", "local://demo_repo"}:
        return cleaned

    # Reject git ext::, ssh://, file://, git://, and option-injection leading dashes
    if cleaned.startswith("-") or "ext::" in cleaned.lower():
        raise SecurityViolationError("Unsafe Git URL syntax rejected.")

    parsed = urlparse(cleaned)
    scheme = (parsed.scheme or "").lower()
    if scheme not in ALLOWED_GIT_SCHEMES:
        raise SecurityViolationError(
            f"Unsupported protocol '{scheme or 'none'}'. Only HTTPS/HTTP Git URLs are permitted.",
            details={"allowed_schemes": sorted(ALLOWED_GIT_SCHEMES)},
        )

    if not parsed.hostname:
        raise SecurityViolationError("Repository URL must include a valid hostname.")

    host = parsed.hostname.lower()
    if host in BLOCKED_HOSTNAMES:
        raise SecurityViolationError(f"Blocked internal/metadata hostname '{host}'.")

    # Reject loopback, private, link-local, and multicast IP addresses (SSRF guard)
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
            raise SecurityViolationError(f"Blocked non-public IP address '{host}'.")
    except ValueError:
        pass  # Hostname is a domain name, not an IP literal

    if parsed.username or parsed.password:
        raise SecurityViolationError("Embedded credentials in repository URLs are not permitted.")

    return cleaned


def assert_path_within(root: Path, candidate: Path) -> Path:
    """Prevent path traversal outside the designated root directory."""
    resolved_root = root.resolve()
    resolved_candidate = candidate.resolve()
    try:
        resolved_candidate.relative_to(resolved_root)
    except ValueError as exc:
        raise SecurityViolationError(
            f"Path traversal detected: '{candidate}' escapes workspace root."
        ) from exc
    return resolved_candidate


def safe_extract_zip(archive_path: Path, destination: Path) -> Path:
    """Extract a ZIP archive while defending against zip-slip, symlink escape, and zip bombs."""
    destination.mkdir(parents=True, exist_ok=True)
    dest_root = destination.resolve()

    if not zipfile.is_zipfile(archive_path):
        raise SecurityViolationError("Uploaded file is not a valid ZIP archive.")

    total_uncompressed = 0
    file_count = 0

    with zipfile.ZipFile(archive_path, "r") as zf:
        infos = zf.infolist()
        if len(infos) > MAX_ARCHIVE_FILES:
            raise SecurityViolationError(
                f"Archive exceeds maximum allowed file count ({MAX_ARCHIVE_FILES})."
            )

        for info in infos:
            file_count += 1
            total_uncompressed += info.file_size
            if total_uncompressed > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
                raise SecurityViolationError(
                    "Archive exceeds maximum uncompressed size limit (zip-bomb protection)."
                )

            # Reject symlinks inside zip archives (Unix mode 0o120000)
            unix_mode = info.external_attr >> 16
            if (unix_mode & 0o170000) == 0o120000:
                raise SecurityViolationError(
                    f"Archive contains disallowed symlink entry: '{info.filename}'."
                )

            # Reject absolute paths and traversal segments
            member_name = info.filename.replace("\\", "/")
            if member_name.startswith("/") or ".." in Path(member_name).parts:
                raise SecurityViolationError(
                    f"Path traversal detected in archive member: '{info.filename}'."
                )

            target_path = (dest_root / member_name).resolve()
            assert_path_within(dest_root, target_path)

            if info.is_dir():
                target_path.mkdir(parents=True, exist_ok=True)
            else:
                target_path.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info, "r") as src, open(target_path, "wb") as dst:
                    while True:
                        chunk = src.read(65536)
                        if not chunk:
                            break
                        dst.write(chunk)

    # Unwrap single top-level wrapper directory if present (e.g. GitHub zipball repo-main/)
    children = [p for p in dest_root.iterdir() if p.name != "__MACOSX"]
    if len(children) == 1 and children[0].is_dir():
        return children[0]
    return dest_root


def build_sanitized_subprocess_env() -> dict[str, str]:
    """Build a minimal environment for subprocesses that never leaks API keys or secrets."""
    allowlist = ("PATH", "SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "TEMP", "TMP")
    sanitized = {k: v for k, v in os.environ.items() if k.upper() in allowlist}
    sanitized["PYTHONDONTWRITEBYTECODE"] = "1"
    sanitized["PYTHONNOUSERSITE"] = "1"
    return sanitized
