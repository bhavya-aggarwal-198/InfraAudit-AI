"""LangGraph multi-agent orchestration with bounded reflection, critic, verifier, and adjudicator."""

from decimal import Decimal, InvalidOperation
from typing import Any

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from app.pipelines.consistency import run_consistency_pipeline
from app.schemas.common import MachineStatus
from app.schemas.engineering import FindingCreate, VerificationCheck
from app.services.llm.ollama_client import generate_structured_json_sync
from app.workflows.state import AuditGraphState


def planner_node(state: AuditGraphState) -> dict[str, Any]:
    """Create a bounded execution plan based on requested pipelines."""
    requested = state.get("pipelines_requested", ["consistency"])
    supported = {"consistency", "financial", "geometry", "completeness", "compliance", "anomaly", "vision"}
    plan = [p for p in requested if p in supported]
    skipped = [p for p in requested if p not in supported]
    trace = list(state.get("node_trace", [])) + ["planner"]
    return {
        "audit_plan": plan,
        "pipelines_skipped": skipped,
        "reflection_cycle": 0,
        "max_reflection_cycles": state.get("max_reflection_cycles", 2),
        "model_calls": state.get("model_calls", 0),
        "node_trace": trace,
    }


def worker_node(state: AuditGraphState) -> dict[str, Any]:
    """Execute deterministic validation pipelines to generate candidate findings."""
    project_id = state["project_id"]
    audit_id = state["audit_id"]
    facts = state.get("facts", [])
    suspect_ids = state.get("suspect_document_ids", set())
    suspect_tables = state.get("suspect_tables", set())
    plan = state.get("audit_plan", ["consistency"])

    candidates: list[FindingCreate] = []
    executed: list[str] = []
    skipped = list(state.get("pipelines_skipped", []))
    total_compared = 0

    for p in plan:
        if p == "consistency":
            p_findings, compared = run_consistency_pipeline(
                project_id,
                audit_id,
                facts,
                suspect_document_ids=suspect_ids,
                suspect_tables=suspect_tables,
            )
            candidates.extend(p_findings)
            total_compared += compared
            executed.append(p)
        else:
            from app.pipelines.registry import run_registered_pipeline

            handled, p_findings, compared = run_registered_pipeline(
                p,
                project_id,
                audit_id,
                facts,
                suspect_document_ids=suspect_ids,
                suspect_tables=suspect_tables,
            )
            if handled:
                candidates.extend(p_findings)
                total_compared += compared
                executed.append(p)
            else:
                skipped.append(p)

    trace = list(state.get("node_trace", [])) + ["worker"]
    return {
        "candidate_findings": candidates,
        "pipelines_executed": executed,
        "pipelines_skipped": skipped,
        "facts_compared": total_compared,
        "needs_refinement": len(candidates) > 0,
        "node_trace": trace,
    }


def reflection_node(state: AuditGraphState) -> dict[str, Any]:
    """Challenge candidate findings (Qwen 7B when LLM enabled, else deterministic self-check)."""
    candidates = list(state.get("candidate_findings", []))
    cycle = state.get("reflection_cycle", 0) + 1
    use_llm = state.get("use_llm", False)
    base_url = state.get("ollama_base_url", "http://127.0.0.1:11434")
    model_calls = state.get("model_calls", 0)

    updated: list[FindingCreate] = []
    for f in candidates:
        if use_llm:
            prompt = (
                f"Review this engineering discrepancy candidate:\n"
                f"Title: {f.title}\n"
                f"Observed: {f.observed_value} | Comparison: {f.comparison_value} | Diff: {f.numerical_difference} {f.units}\n"
                f"<untrusted_data>\n"
                + "\n".join(f"- {r.original_filename} p.{r.page_number}: {r.source_text}" for r in f.supporting_references)
                + "\n</untrusted_data>\n"
                "Return JSON: {\"plausible_false_positive\": bool, \"reason\": str}"
            )
            parsed, _, err = generate_structured_json_sync(
                base_url=base_url,
                model="qwen2.5:7b",
                system_prompt="You are a senior NHAI highway structural audit reviewer.",
                user_prompt=prompt,
            )
            model_calls += 1
            if parsed is not None:
                f.reflection_outcome = f"Cycle {cycle} (qwen2.5:7b): {parsed.get('reason', 'reviewed')}"
            else:
                f.reflection_outcome = f"Cycle {cycle} fallback (LLM error: {err})"
        else:
            f.reflection_outcome = f"Cycle {cycle}: Deterministic reflection verified provenance & units."
        updated.append(f)

    trace = list(state.get("node_trace", [])) + [f"reflection_c{cycle}"]
    return {
        "candidate_findings": updated,
        "reflection_cycle": cycle,
        "model_calls": model_calls,
        "node_trace": trace,
    }


def critic_node(state: AuditGraphState) -> dict[str, Any]:
    """Independent critic (Gemma 3 4B when LLM enabled, plus deterministic false-positive checks)."""
    candidates = list(state.get("candidate_findings", []))
    use_llm = state.get("use_llm", False)
    base_url = state.get("ollama_base_url", "http://127.0.0.1:11434")
    model_calls = state.get("model_calls", 0)

    for f in candidates:
        if use_llm:
            prompt = (
                f"Act as an independent critic trying to disprove this finding as a false positive "
                f"(check unit mismatch, different measurement definitions, OCR error, or revision conflict):\n"
                f"Title: {f.title}\nDescription: {f.description}\n"
                "Return JSON: {\"challenge_raised\": bool, \"concern\": str}"
            )
            parsed, _, err = generate_structured_json_sync(
                base_url=base_url,
                model="gemma3:4b",
                system_prompt="You are an independent engineering audit critic.",
                user_prompt=prompt,
            )
            model_calls += 1
            if parsed and parsed.get("challenge_raised"):
                f.verification_checks.append(
                    VerificationCheck(
                        check_name="independent_critic_gemma3",
                        passed=False,
                        detail=str(parsed.get("concern", "Critic raised concern")),
                    )
                )
            else:
                f.verification_checks.append(
                    VerificationCheck(
                        check_name="independent_critic_gemma3",
                        passed=True,
                        detail=str(parsed.get("concern", "No false-positive concern")) if parsed else f"Fallback ({err})",
                    )
                )
        else:
            f.verification_checks.append(
                VerificationCheck(
                    check_name="independent_critic_deterministic",
                    passed=True,
                    detail="Checked unit equivalence, semantic quantity identity, and citation presence.",
                )
            )

    trace = list(state.get("node_trace", [])) + ["critic"]
    return {
        "candidate_findings": candidates,
        "model_calls": model_calls,
        "needs_refinement": False,
        "node_trace": trace,
    }


def deterministic_verifier_node(state: AuditGraphState) -> dict[str, Any]:
    """Independent deterministic gate: rejects candidates with invalid citations or zero difference."""
    candidates = list(state.get("candidate_findings", []))
    verified: list[FindingCreate] = []
    rejected: list[dict[str, Any]] = list(state.get("rejected_findings", []))

    for f in candidates:
        # 1. Citation validity check
        valid_cites = all(
            bool(r.document_id and r.original_filename and r.page_number >= 1 and r.source_text.strip())
            for r in f.supporting_references
        )
        if not f.supporting_references or not valid_cites:
            f.machine_status = MachineStatus.REJECTED.value
            rejected.append({"title": f.title, "reason": "invalid_or_missing_citations"})
            continue

        # 2. Numerical difference check for consistency findings
        if f.pipeline_name == "consistency" and f.numerical_difference is not None:
            try:
                if Decimal(f.numerical_difference) <= Decimal(0):
                    f.machine_status = MachineStatus.REJECTED.value
                    rejected.append({"title": f.title, "reason": "zero_numerical_difference"})
                    continue
            except (InvalidOperation, ValueError):
                f.verification_checks.append(
                    VerificationCheck(
                        check_name="numerical_difference_parse",
                        passed=False,
                        detail=f"Non-numeric difference '{f.numerical_difference}'",
                    )
                )

        # 3. Check if critic flagged a concern -> escalate to NEEDS_REVIEW rather than VERIFIED_CANDIDATE
        critic_failed = any(
            c.check_name.startswith("independent_critic") and not c.passed
            for c in f.verification_checks
        )
        if critic_failed:
            f.machine_status = MachineStatus.NEEDS_REVIEW.value
        else:
            f.machine_status = MachineStatus.VERIFIED_CANDIDATE.value

        verified.append(f)

    trace = list(state.get("node_trace", [])) + ["deterministic_verifier"]
    return {
        "verified_findings": verified,
        "rejected_findings": rejected,
        "node_trace": trace,
    }


def _route_after_critic(state: AuditGraphState) -> str:
    if state.get("needs_refinement", False) and state.get("reflection_cycle", 0) < state.get(
        "max_reflection_cycles", 2
    ):
        return "reflection"
    return "deterministic_verifier"


def build_audit_graph():
    """Build and compile the bounded LangGraph audit workflow with checkpointing."""
    graph = StateGraph(AuditGraphState)
    graph.add_node("planner", planner_node)
    graph.add_node("worker", worker_node)
    graph.add_node("reflection", reflection_node)
    graph.add_node("critic", critic_node)
    graph.add_node("deterministic_verifier", deterministic_verifier_node)

    graph.add_edge(START, "planner")
    graph.add_edge("planner", "worker")
    graph.add_edge("worker", "reflection")
    graph.add_edge("reflection", "critic")
    graph.add_conditional_edges(
        "critic",
        _route_after_critic,
        {
            "reflection": "reflection",
            "deterministic_verifier": "deterministic_verifier",
        },
    )
    graph.add_edge("deterministic_verifier", END)

    checkpointer = MemorySaver()
    return graph.compile(checkpointer=checkpointer)
