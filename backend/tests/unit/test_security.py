"""Unit tests for security controls: path traversal and upload validation."""

from pathlib import Path

import pytest

from app.core.exceptions import SecurityError, ValidationError
from app.core.security import safe_resolve_path, sanitize_filename, validate_upload


def test_path_traversal_blocked(tmp_path: Path) -> None:
    with pytest.raises(SecurityError):
        safe_resolve_path(tmp_path, "..", "etc", "passwd")


def test_sanitize_filename_strips_directories() -> None:
    assert sanitize_filename("../../secret/report 1.pdf") == "report_1.pdf"


def test_validate_upload_rejects_bad_pdf_magic_bytes() -> None:
    with pytest.raises(ValidationError):
        validate_upload(
            filename="fake.pdf",
            content=b"NOT_A_PDF_CONTENT",
            max_size_bytes=1024 * 1024,
            allowed_extensions=frozenset({".pdf"}),
        )


def test_validate_upload_rejects_disallowed_extension() -> None:
    with pytest.raises(ValidationError):
        validate_upload(
            filename="script.sh",
            content=b"echo hello",
            max_size_bytes=1024 * 1024,
            allowed_extensions=frozenset({".pdf", ".csv"}),
        )
