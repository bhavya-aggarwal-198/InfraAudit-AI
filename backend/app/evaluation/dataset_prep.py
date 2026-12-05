"""Leakage-free supervised/RLHF dataset export utility for future optional model specialization.

Prepares expert-reviewed findings grouped strictly by project_id so train, validation, and test
splits never share documents or source projects (Section 12). Never performs uncalibrated training.
"""

import hashlib
import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any


def assign_project_split(project_id: str) -> str:
    """Deterministically assign an entire project to train (70%), val (15%), or test (15%)."""
    digest = hashlib.sha256(project_id.encode("utf-8")).hexdigest()
    bucket = int(digest[:8], 16) % 100
    if bucket < 70:
        return "train"
    if bucket < 85:
        return "val"
    return "test"


def export_reviewed_dataset(
    findings: Iterable[dict[str, Any]],
    output_dir: Path,
) -> dict[str, int]:
    """Export human-reviewed findings (APPROVED/REJECTED/CORRECTED) into project-isolated JSONL files."""
    output_dir.mkdir(parents=True, exist_ok=True)
    splits: dict[str, list[str]] = {"train": [], "val": [], "test": []}

    for f in findings:
        review_status = str(f.get("human_review_status", "PENDING"))
        if review_status not in {"APPROVED", "REJECTED", "CORRECTED"}:
            continue
        pid = str(f.get("project_id", "unknown"))
        split = assign_project_split(pid)
        record = {
            "project_id": pid,
            "finding_id": f.get("id"),
            "rule_id": f.get("rule_id"),
            "label": "VALID_FINDING" if review_status == "APPROVED" else review_status,
            "observed_value": f.get("observed_value"),
            "comparison_value": f.get("comparison_value"),
            "units": f.get("units"),
            "supporting_references": f.get("supporting_references", []),
            "human_review_notes": f.get("human_review_notes"),
        }
        splits[split].append(json.dumps(record, ensure_ascii=False))

    counts: dict[str, int] = {}
    for split_name, lines in splits.items():
        path = output_dir / f"{split_name}.jsonl"
        path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
        counts[split_name] = len(lines)
    return counts
