"""Automated no-overfitting lint test: ensures zero benchmark-specific strings in app/ or frontend/src/."""

from pathlib import Path

FORBIDDEN_BENCHMARK_STRINGS = [
    "NH-753B",
    "NH_753B",
    "116+670",
    "172+900",
    "TCS-9B",
    "TCS-13B",
    "TCS-8C",
    "56,230",
    "56230",
]


def test_no_benchmark_overfitting_in_production_code() -> None:
    repo_root = Path(__file__).resolve().parents[3]
    search_roots = [
        repo_root / "backend" / "app",
        repo_root / "frontend" / "src",
    ]
    violations: list[str] = []
    for root in search_roots:
        for path in root.rglob("*"):
            if not path.is_file() or path.suffix not in {".py", ".ts", ".tsx"}:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for token in FORBIDDEN_BENCHMARK_STRINGS:
                if token in text:
                    violations.append(f"{path.relative_to(repo_root)} contains '{token}'")

    assert not violations, "Overfitting / benchmark strings found in production code:\n" + "\n".join(violations)
