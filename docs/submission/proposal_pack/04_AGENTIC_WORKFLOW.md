# 04 — Agentic Workflow

## Implemented LangGraph Workflow (`backend/app/workflows/audit_graph.py`)
1. **Planner Node (`planner_node`):** Filters requested pipelines against supported capabilities and initialises `reflection_cycle = 0`, `max_reflection_cycles = 2`.
2. **Worker Node (`worker_node`):** Runs deterministic validation pipelines (`consistency`, `geometry`, `completeness`, `anomaly`) to produce initial candidate findings with `SourceReference`s.
3. **Reflection Node (`reflection_node`):** Challenges candidate findings (using `qwen2.5:7b` when `use_llm=True` or deterministic provenance/unit checks when `use_llm=False`).
4. **Independent Critic Node (`critic_node`):** Uses an alternative model family (`gemma3:4b` when `use_llm=True`, or deterministic false-positive checks) to test for unit mismatches, semantic quantity confusion, or revision conflicts.
5. **Conditional Router (`_route_after_critic`):** Loops back to `reflection` only if `needs_refinement=True` and `reflection_cycle < 2`.
6. **Deterministic Evidence Verifier (`deterministic_verifier_node`):** Independent code gate that verifies non-empty valid citations and non-zero numerical difference; rejects invalid candidates (`REJECTED`) and escalates critic-challenged items (`NEEDS_REVIEW`).
7. **Checkpointing:** Uses LangGraph `MemorySaver` per `thread_id` (audit ID).

## Design Safeguards
- Document text is wrapped in `<untrusted_data>` tags when sent to LLMs; LLMs have zero shell or filesystem tools.
- Model agreement never overrides deterministic verification.
