"""Loader for versioned rules_config.json."""

import json
from functools import lru_cache
from pathlib import Path
from typing import Any


@lru_cache
def get_rules_config() -> dict[str, Any]:
    path = Path(__file__).resolve().with_name("rules_config.json")
    return json.loads(path.read_text(encoding="utf-8"))
