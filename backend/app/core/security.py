"""Security utilities: path traversal prevention, upload validation, and hashing."""

import hashlib
import re
from pathlib import Path

from app.core.exceptions import SecurityError, ValidationError

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def compute_sha256(data: bytes) -> str:
    """Return hex SHA-256 digest for uploaded bytes."""
    return hashlib.sha256(data).hexdigest()


def sanitize_filename(filename: str) -> str:
    """Strip directory components and unsafe characters from an uploaded filename."""
    if not filename:
        raise ValidationError("Filename cannot be empty.")
    base = Path(filename).name
    if base in {"", ".", ".."}:
        raise SecurityError("Invalid filename.")
    cleaned = _SAFE_FILENAME_RE.sub("_", base).strip("._")
    if not cleaned:
        raise SecurityError("Filename contains no valid characters.")
    return cleaned


def safe_resolve_path(base_dir: Path, *parts: str) -> Path:
    """Resolve a path strictly inside base_dir, raising SecurityError on traversal."""
    resolved_base = base_dir.resolve()
    candidate = (resolved_base / Path(*parts)).resolve()
    if candidate != resolved_base and resolved_base not in candidate.parents:
        raise SecurityError("Path traversal attempt detected.")
    return candidate


def validate_upload(
    filename: str,
    content: bytes,
    max_size_bytes: int,
    allowed_extensions: frozenset[str],
) -> tuple[str, str]:
    """Validate upload size, extension, and basic magic-byte signature.

    Returns (sanitized_filename, extension_lowercase).
    """
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in allowed_extensions:
        raise ValidationError(
            f"Unsupported file extension '{ext}'. Allowed: {sorted(allowed_extensions)}"
        )

    if len(content) == 0:
        raise ValidationError("Uploaded file is empty.")

    if len(content) > max_size_bytes:
        raise ValidationError(
            f"Uploaded file exceeds maximum allowed size of {max_size_bytes} bytes."
        )

    if ext == ".pdf" and not content.lstrip()[:5].startswith(b"%PDF-"):
        raise ValidationError("File extension is .pdf but content does not start with %PDF- header.")

    if ext == ".xlsx" and not content[:2] == b"PK":
        raise ValidationError("File extension is .xlsx but content is not a valid ZIP/OOXML archive.")

    if ext == ".png" and not content.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValidationError("Invalid PNG header.")

    if ext in {".jpg", ".jpeg"} and not content.startswith(b"\xff\xd8\xff"):
        raise ValidationError("Invalid JPEG header.")

    return safe_name, ext
