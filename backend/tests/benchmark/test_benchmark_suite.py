"""Reproducible benchmark tests comparing Baselines A, B, and C."""

from app.evaluation.benchmark import run_benchmark_suite


def test_benchmark_suite_measures_baselines_a_b_c() -> None:
    report = run_benchmark_suite()
    results = {r["configuration"]: r for r in report["results"]}

    base_a = results["Baseline A (Deterministic Rules)"]
    base_b = results["Baseline B (Naive Single-Pass Fuzzy Heuristic)"]
    adv_c = results["Advanced C (LangGraph + Reflection + Critic + Verifier)"]

    assert base_a["precision"] == 1.0
    assert base_a["recall"] == 1.0
    assert adv_c["precision"] == 1.0
    assert adv_c["recall"] == 1.0
    assert base_b["false_positives"] > adv_c["false_positives"]

    ablations = {r["config_id"]: r for r in report["ablation_configs_a_to_k"]}
    assert set(ablations) == {"A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K"}
    assert ablations["G"]["precision"] == 1.0
    assert ablations["G"]["recall"] == 1.0
