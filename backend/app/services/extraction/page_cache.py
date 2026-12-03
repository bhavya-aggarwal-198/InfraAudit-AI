"""Page-level extraction cache keyed by document SHA-256 hash and config."""

import json
from pathlib import Path
from typing import Any

from app.core.security import safe_resolve_path


class PageExtractionCache:
    """Disk cache for extracted document pages to avoid redundant processing."""

    def __init__(self, cache_dir: Path, config_tag: str = "v1_pymupdf") -> None:
        self.base_dir = cache_dir / "pages"
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.config_tag = config_tag

    def _entry_path(self, sha256_hash: str, page_number: int) -> Path:
        filename = f"{sha256_hash}_p{page_number}_{self.config_tag}.json"
        return safe_resolve_path(self.base_dir, filename)

    def get(self, sha256_hash: str, page_number: int) -> dict[str, Any] | None:
        path = self._entry_path(sha256_hash, page_number)
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    def set(self, sha256_hash: str, page_number: int, payload: dict[str, Any]) -> None:
        path = self._entry_path(sha256_hash, page_number)
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
