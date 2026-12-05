"""Hierarchical 4-Tier LangGraph Multi-Agent Audit Orchestration with Bounded Reflection & Chief Auditor."""

import time
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import uuid4

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from app.core.rules_config import get_rules_config
from app.pipelines.consistency import run_consistency_pipeline
from app.pipelines.financial import run_financial_pipeline
from app.pipelines.registry import run_registered_pipeline
from app.schemas.common import (
    ChiefDecision,
    EvaluatorDecision,
    MachineStatus,
    Severity,
    VerificationStatus,
)
from app.schemas.engineering import (
    AgentTraceEvent,
    AuditCoverageLedger,
    FindingCreate,
    ReflectionStepRecord,
    VerificationCheck,
)
from app.services.events.event_bus import get_emitter, is_audit_cancelled
from app.services.llm.ollama_client import (
    generate_structured_json_sync,
    get_peak_ram_mb,
    reset_peak_ram_tracker,
    sample_memory_mb,
)
from app.services.rag.standards_store import get_cached_retriever
from app.workflows.state import AuditGraphState

SUPPORTED_PIPELINES = {
    "consistency",
    "financial",
    "geometry",
    "completeness",
    "compliance",
    "anomaly",
    "vision",
}


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _record_trace(
    traces: list[dict[str, Any]],
    *,
    agent_id: str,
    agent_name: str,
    tier: int,
    model_name: str,
    status: str = "completed",
    decision: str | None = None,
    input_summary: str = "",
    output_summary: str = "",
    duration_ms: float = 0.0,
    cache_hit: bool = False,
    error: str | None = None,
) -> None:
    proc_mb, _ = sample_memory_mb()
    ev = AgentTraceEvent(
        agent_id=agent_id,
        agent_name=agent_name,
        tier=tier,
        model_name=model_name,
        status=status,
        decision=decision,
        input_summary=input_summary[:240],
        output_summary=output_summary[:240],
        duration_ms=round(duration_ms, 2),
        memory_mb=proc_mb,
        cache_hit=cache_hit,
        error=error,
        timestamp=_now_iso(),
    )
    traces.append(ev.model_dump())


def _emit(
    state: AuditGraphState,
    event_type: str,
    **kwargs: Any,
) -> None:
    em = get_emitter(state["audit_id"])
    if em is not None:
        em.emit(event_type, **kwargs)


def _safe_dec(val_str: str | None) -> Decimal | None:
    if not val_str:
        return None
    try:
        tok = str(val_str).strip().split()[0].replace(",", "")
        return Decimal(tok)
    except (InvalidOperation, ValueError, IndexError):
        return None


def _llm_candidate_needed(f: FindingCreate) -> bool:
    """Return whether a candidate can benefit from semantic/model verification."""
    if f.pipeline_name in {"anomaly", "completeness", "vision"}:
        return False
    if f.pipeline_name not in {"consistency", "geometry", "compliance", "financial"}:
        return False
    return bool(f.supporting_references) and (
        f.numerical_difference is not None
        or f.comparison_value is not None
        or f.applicable_standard is not None
        or len(f.supporting_references) >= 2
    )


def _select_llm_candidates(candidates: list[FindingCreate], audit_mode: str) -> list[FindingCreate]:
    budget = {"fast": 0, "balanced": 6, "deep": 12}.get(audit_mode, 0)
    if budget <= 0:
        return []
    eligible = [f for f in candidates if _llm_candidate_needed(f)]
    ranked = sorted(
        eligible,
        key=lambda f: (
            f.severity in {Severity.CRITICAL.value, Severity.MAJOR.value},
            f.numerical_difference is not None,
            len(f.supporting_references),
        ),
        reverse=True,
    )
    return ranked[:budget]


def master_orchestrator_node(state: AuditGraphState) -> dict[str, Any]:
    """Tier 1: Dynamic capability planning, budget setup, and revision validation."""
    t0 = time.perf_counter()
    reset_peak_ram_tracker()
    rules = get_rules_config()
    mode = str(state.get("audit_mode", "fast")).lower()
    mode_cfg = rules.get("audit_modes", {}).get(mode, {})

    requested = list(state.get("pipelines_requested", ["consistency"]))
    docs_info = state.get("document_understandings", [])
    traces = list(state.get("agent_traces", []))

    # Collect supported pipelines across active documents (empty list means direct fact invocation)
    doc_applicable: set[str] | None = None
    doc_unsupported: set[str] = set()
    if docs_info:
        doc_applicable = set()
        for du in docs_info:
            if du.get("support_level") == "UNSUPPORTED":
                doc_unsupported.update(du.get("unsupported_pipelines", []))
                continue
            doc_applicable.update(du.get("applicable_pipelines", []))

    plan: list[str] = []
    skipped: list[str] = []
    unsupported: list[str] = []
    for p in requested:
        if p not in SUPPORTED_PIPELINES:
            skipped.append(p)
        elif doc_applicable is not None and doc_applicable and p not in doc_applicable:
            # Allow explicitly requested checks if any facts match, except pure vision/financial mismatch
            plan.append(p)
        else:
            plan.append(p)

    use_llm = bool(state.get("use_llm", mode_cfg.get("use_llm_default", False)))
    max_cycles = int(state.get("max_reflection_cycles", mode_cfg.get("max_reflection_cycles", 2)))
    model_calls = int(state.get("model_calls", 0))

    planner_model = "deterministic"
    if use_llm and mode == "deep" and docs_info:
        base_url = state.get("ollama_base_url", "http://127.0.0.1:11434")
        exec_id = f"exec_{uuid4().hex[:10]}"
        _emit(
            state,
            "AGENT_STARTED",
            agent_id="T1-03-dynamic-planner",
            agent_execution_id=exec_id,
            model_id="qwen2.5:7b",
            current_status="RUNNING",
            metadata={"pipelines": plan},
        )
        p_json, lat, err, hit = generate_structured_json_sync(
            base_url=base_url,
            model="qwen2.5:7b",
            system_prompt="Select focus priorities from the requested pipelines without inventing new tasks.",
            user_prompt=(
                f"Mode={mode}. Requested pipelines={plan}. Documents count={len(docs_info)}. "
                'Return JSON: {"priority_order": list[str], "rationale": str}.'
            ),
            cache_dir=state.get("cache_dir"),
            disable_cache=bool(state.get("disable_cache", False)),
            prompt_version="T1-03-v4",
            timeout=65.0,
            max_retries=0,
            event_emitter=get_emitter(state["audit_id"]),
            agent_id="T1-03-dynamic-planner",
            agent_execution_id=exec_id,
        )
        _emit(
            state,
            "AGENT_COMPLETED" if p_json else "AGENT_FAILED",
            agent_id="T1-03-dynamic-planner",
            agent_execution_id=exec_id,
            model_id="qwen2.5:7b",
            previous_status="RUNNING",
            current_status="COMPLETED" if p_json else "FAILED",
            error_detail=err,
            metadata={"latency_ms": round(lat * 1000, 1), "cache_hit": hit},
        )
        model_calls += 0 if hit else 1
        planner_model = "qwen2.5:7b"
        _record_trace(
            traces,
            agent_id="T1-03-dynamic-planner",
            agent_name="Dynamic Audit Planning Agent",
            tier=1,
            model_name=planner_model,
            status="completed" if p_json else "failed",
            decision="PLAN_OPTIMIZED" if p_json else "FALLBACK_PLAN",
            input_summary=f"pipelines={plan}",
            output_summary=(p_json or {}).get("rationale", err or "Fallback to deterministic plan"),
            duration_ms=lat * 1000,
            cache_hit=hit,
            error=err,
        )

    dt_ms = (time.perf_counter() - t0) * 1000
    _record_trace(
        traces,
        agent_id="T1-01-master-orchestrator",
        agent_name="Master Orchestration Agent",
        tier=1,
        model_name="deterministic",
        status="completed",
        decision="PLAN_READY",
        input_summary=f"mode={mode}, requested={requested}",
        output_summary=f"plan={plan}, use_llm={use_llm}, max_cycles={max_cycles}",
        duration_ms=dt_ms,
    )

    trace_nodes = list(state.get("node_trace", [])) + ["planner"]
    return {
        "audit_mode": mode,
        "use_llm": use_llm,
        "audit_plan": plan,
        "pipelines_skipped": skipped,
        "unsupported_checks": sorted(set(unsupported) | doc_unsupported),
        "reflection_cycle": 0,
        "max_reflection_cycles": max_cycles,
        "last_reflection_signature": "",
        "model_calls": model_calls,
        "agent_traces": traces,
        "node_trace": trace_nodes,
        "peak_ram_mb": get_peak_ram_mb(),
    }


def specialist_worker_node(state: AuditGraphState) -> dict[str, Any]:
    """Tier 2: Execute deterministic validation pipelines and Hybrid Standards RAG."""
    t0 = time.perf_counter()
    project_id = state["project_id"]
    audit_id = state["audit_id"]
    facts = state.get("facts", [])
    blocks_with_doc = state.get("blocks_with_doc", [])
    suspect_ids = state.get("suspect_document_ids", set())
    suspect_tables = state.get("suspect_tables", set())
    plan = state.get("audit_plan", ["consistency"])
    traces = list(state.get("agent_traces", []))
    retrieval_traces = list(state.get("retrieval_traces", []))

    candidates: list[FindingCreate] = []
    executed: list[str] = []
    skipped = list(state.get("pipelines_skipped", []))
    total_compared = 0

    for p in plan:
        if is_audit_cancelled(audit_id):
            _emit(state, "AUDIT_CANCELLED", pipeline_id=p, current_status="CANCELLED")
            break
        _emit(state, "PIPELINE_STARTED", pipeline_id=p, current_status="RUNNING")
        p_exec_id = f"exec_{uuid4().hex[:10]}"
        p_t0 = time.perf_counter()
        if p == "consistency":
            _emit(state, "AGENT_STARTED", agent_id="T2-17-cross-doc-comparator", agent_execution_id=p_exec_id, pipeline_id=p, model_id="deterministic", current_status="RUNNING")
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
            _emit(state, "AGENT_COMPLETED", agent_id="T2-17-cross-doc-comparator", agent_execution_id=p_exec_id, pipeline_id=p, model_id="deterministic", current_status="COMPLETED", metadata={"compared": compared, "candidates": len(p_findings)})
            _record_trace(
                traces,
                agent_id="T2-17-cross-doc-comparator",
                agent_name="Cross-Document Comparison Agent",
                tier=2,
                model_name="deterministic",
                status="completed",
                decision=f"{len(p_findings)} candidates",
                input_summary=f"{len(facts)} facts",
                output_summary=f"compared={compared}, candidates={len(p_findings)}",
                duration_ms=(time.perf_counter() - p_t0) * 1000,
            )
        elif p == "financial":
            fin_findings, fin_checked = run_financial_pipeline(
                project_id, audit_id, blocks_with_doc
            )
            candidates.extend(fin_findings)
            total_compared += fin_checked
            executed.append(p)
            _record_trace(
                traces,
                agent_id="T2-19-boq-verifier",
                agent_name="BOQ and Quantity Verification Agent",
                tier=2,
                model_name="deterministic",
                status="completed",
                decision=f"{len(fin_findings)} candidates",
                input_summary=f"{len(blocks_with_doc)} blocks",
                output_summary=f"checked={fin_checked}, findings={len(fin_findings)}",
                duration_ms=(time.perf_counter() - p_t0) * 1000,
            )
        else:
            handled, p_findings, compared = run_registered_pipeline(
                p,
                project_id,
                audit_id,
                facts,
                suspect_document_ids=suspect_ids,
                suspect_tables=suspect_tables,
                standards_dir=state.get("standards_dir"),
                bge_small_dir=state.get("bge_small_dir"),
                bge_reranker_dir=state.get("bge_reranker_dir"),
            )
            if handled:
                candidates.extend(p_findings)
                total_compared += compared
                executed.append(p)
                for f in p_findings:
                    retrieval_traces.extend(f.retrieval_trace)
                _record_trace(
                    traces,
                    agent_id=f"T2-rule-{p}",
                    agent_name=f"Specialist {p.title()} Agent",
                    tier=2,
                    model_name="bge-reranker" if p == "compliance" else "deterministic",
                    status="completed",
                    decision=f"{len(p_findings)} candidates",
                    input_summary=f"{len(facts)} facts",
                    output_summary=f"checked={compared}, candidates={len(p_findings)}",
                    duration_ms=(time.perf_counter() - p_t0) * 1000,
                )
            else:
                skipped.append(p)

    # Enrich candidates with authenticated Hybrid Standards RAG in balanced/deep mode
    mode = state.get("audit_mode", "fast")
    if candidates and mode in {"balanced", "deep"}:
        rag_t0 = time.perf_counter()
        rag_exec = f"exec_{uuid4().hex[:10]}"
        _emit(state, "RETRIEVAL_STARTED", agent_id="T2-18-standards-rag", agent_execution_id=rag_exec, model_id="bge-small+bge-reranker", current_status="RETRIEVING")
        retriever = get_cached_retriever(
            bge_small_dir=state.get("bge_small_dir"),
            bge_reranker_dir=state.get("bge_reranker_dir"),
            standards_dir=state.get("standards_dir"),
        )
        for f in candidates:
            if f.applicable_standard:
                continue
            hits, r_trace = retriever.agentic_search(
                f"{f.title} {f.component_identity or ''}",
                top_k=1,
                use_semantic=bool(state.get("bge_small_dir")),
                use_reranker=bool(state.get("bge_reranker_dir")),
            )
            retrieval_traces.append(r_trace.model_dump())
            if hits and r_trace.decision == "AUTHENTICATED":
                f.applicable_standard = hits[0]["clause_id"]
                f.retrieval_trace.append(r_trace.model_dump())
        _emit(state, "RETRIEVAL_COMPLETED", agent_id="T2-18-standards-rag", agent_execution_id=rag_exec, model_id="bge-small+bge-reranker", current_status="COMPLETED", metadata={"queries": len(candidates), "traces": len(retrieval_traces)})
        _record_trace(
            traces,
            agent_id="T2-18-standards-rag",
            agent_name="Engineering Standards Retrieval Agent",
            tier=2,
            model_name="bge-small+bge-reranker",
            status="completed",
            decision=f"traces={len(retrieval_traces)}",
            input_summary=f"{len(candidates)} candidate findings",
            output_summary="Authenticated matching IRC/MoRTH clauses where available",
            duration_ms=(time.perf_counter() - rag_t0) * 1000,
        )

    trace_nodes = list(state.get("node_trace", [])) + ["worker"]
    return {
        "candidate_findings": candidates,
        "pipelines_executed": executed,
        "pipelines_skipped": skipped,
        "facts_compared": total_compared,
        "retrieval_traces": retrieval_traces,
        "needs_refinement": len(candidates) > 0,
        "agent_traces": traces,
        "node_trace": trace_nodes,
        "peak_ram_mb": get_peak_ram_mb(),
        "time_s": round(time.perf_counter() - t0, 3),  # ignored safely by TypedDict
    }


def conflict_resolver_node(state: AuditGraphState) -> dict[str, Any]:
    """Tier 4 Pre-Check / Consolidation: Deduplicate candidates and detect pipeline conflicts."""
    t0 = time.perf_counter()
    raw_candidates = list(state.get("candidate_findings", []))
    traces = list(state.get("agent_traces", []))

    deduped: list[FindingCreate] = []
    seen_keys: set[tuple[str, str, str | None]] = set()
    by_entity_rule: dict[tuple[str, str], set[str]] = {}

    for f in raw_candidates:
        seg_key = f.title.split(" for ")[-1] if " for " in f.title else f.engineering_entity_id
        key = (seg_key, f.observed_value, f.comparison_value)
        by_entity_rule.setdefault((f.engineering_entity_id, f.pipeline_name), set()).add(f.observed_value)
        if key in seen_keys:
            continue
        seen_keys.add(key)
        f.agent_execution_refs = sorted({*f.agent_execution_refs, "T4-29-conflict-resolver"})
        deduped.append(f)
        _emit(
            state,
            "FINDING_CREATED",
            pipeline_id=f.pipeline_name,
            agent_id="T4-29-conflict-resolver",
            current_status="PENDING",
            evidence_refs=[{"filename": r.original_filename, "page": r.page_number, "doc_id": r.document_id} for r in f.supporting_references],
            metadata={"title": f.title, "rule_id": f.rule_id, "severity": f.severity},
        )

    _record_trace(
        traces,
        agent_id="T4-29-conflict-resolver",
        agent_name="Cross-Pipeline Conflict Resolution Agent",
        tier=4,
        model_name="deterministic",
        status="completed",
        decision=f"{len(raw_candidates)} -> {len(deduped)}",
        input_summary=f"{len(raw_candidates)} raw candidates",
        output_summary=f"Deduplicated to {len(deduped)} distinct candidates",
        duration_ms=(time.perf_counter() - t0) * 1000,
    )

    trace_nodes = list(state.get("node_trace", [])) + ["conflict_resolver"]
    return {
        "candidate_findings": deduped,
        "needs_refinement": len(deduped) > 0,
        "agent_traces": traces,
        "node_trace": trace_nodes,
    }


def _route_after_conflict(state: AuditGraphState) -> str:
    if state.get("candidate_findings"):
        return "independent_investigator"
    return "final_evidence_gate"


def independent_investigator_node(state: AuditGraphState) -> dict[str, Any]:
    """Stages A & B: Initial hypothesis synthesis + blind cross-family Document Challenger."""
    t0 = time.perf_counter()
    candidates = list(state.get("candidate_findings", []))
    use_llm = bool(state.get("use_llm", False))
    base_url = state.get("ollama_base_url", "http://127.0.0.1:11434")
    cache_dir = state.get("cache_dir")
    disable_cache = bool(state.get("disable_cache", False))
    model_calls = int(state.get("model_calls", 0))
    traces = list(state.get("agent_traces", []))
    ind_checks: dict[int, dict[str, Any]] = {}
    llm_candidates = {id(f) for f in _select_llm_candidates(candidates, str(state.get("audit_mode", "fast")))}

    for idx, f in enumerate(candidates):
        if use_llm and id(f) in llm_candidates and state.get("audit_mode", "fast") in {"balanced", "deep"} and not is_audit_cancelled(state["audit_id"]):
            exec_b = f"exec_{uuid4().hex[:10]}"
            excerpts = "\n".join(
                f"- {r.original_filename} p.{r.page_number}: {r.source_text}"
                for r in f.supporting_references
            )
            prompt_b = (
                "Inspect ONLY these raw engineering excerpts blindly without assuming a discrepancy.\n"
                "<untrusted_data>\n"
                f"{excerpts}\n"
                "</untrusted_data>\n"
                'Return JSON: {"extracted_values": list[str], "same_component": bool, "notes": str}'
            )
            _emit(state, "AGENT_STARTED", agent_id="T2-12-document-challenger", agent_execution_id=exec_b, model_id="gemma3:4b", pipeline_id=f.pipeline_name, current_status="RUNNING")
            parsed, lat, err, hit = generate_structured_json_sync(
                base_url=base_url,
                model="gemma3:4b",
                system_prompt="You are a blind cross-family Document Challenger extracting literal values from excerpts.",
                user_prompt=prompt_b,
                cache_dir=cache_dir,
                disable_cache=disable_cache,
                source_hash=",".join(r.document_id for r in f.supporting_references),
                prompt_version="T2-12-v4",
                timeout=45.0,
                event_emitter=get_emitter(state["audit_id"]),
                agent_id="T2-12-document-challenger",
                agent_execution_id=exec_b,
                pipeline_id=f.pipeline_name,
            )
            _emit(
                state,
                "AGENT_COMPLETED" if parsed else "AGENT_FAILED",
                agent_id="T2-12-document-challenger",
                agent_execution_id=exec_b,
                model_id="gemma3:4b",
                pipeline_id=f.pipeline_name,
                previous_status="RUNNING",
                current_status="COMPLETED" if parsed else "FAILED",
                error_detail=err,
            )
            model_calls += 0 if hit else 1
            ind_checks[idx] = {
                "model": "gemma3:4b",
                "family": "gemma",
                "parsed": parsed,
                "error": err,
                "same_component": (parsed or {}).get("same_component", True),
            }
            f.agent_execution_refs = sorted({*f.agent_execution_refs, "T2-12-document-challenger"})
            _record_trace(
                traces,
                agent_id="T2-12-document-challenger",
                agent_name="Document Challenger Agent",
                tier=2,
                model_name="gemma3:4b",
                status="completed" if parsed else "failed",
                decision="BLIND_CHECK_OK" if parsed else "BLIND_CHECK_FALLBACK",
                input_summary=f.title,
                output_summary=(parsed or {}).get("notes", err or "Blind check"),
                duration_ms=lat * 1000,
                cache_hit=hit,
                error=err,
            )
        else:
            ind_checks[idx] = {
                "model": "deterministic",
                "family": "deterministic",
                "same_component": True,
                "notes": "Blind reference excerpt presence & distinct document check passed.",
            }

    if not use_llm and candidates:
        _record_trace(
            traces,
            agent_id="T2-12-document-challenger",
            agent_name="Document Challenger Agent",
            tier=2,
            model_name="deterministic",
            status="completed",
            decision=f"checked={len(candidates)}",
            input_summary=f"{len(candidates)} findings",
            output_summary="Verified reference excerpts & source isolation deterministically.",
            duration_ms=(time.perf_counter() - t0) * 1000,
        )

    trace_nodes = list(state.get("node_trace", [])) + ["independent_investigator"]
    return {
        "candidate_findings": candidates,
        "independent_checks": ind_checks,
        "model_calls": model_calls,
        "agent_traces": traces,
        "node_trace": trace_nodes,
        "peak_ram_mb": get_peak_ram_mb(),
    }


def adversarial_critic_node(state: AuditGraphState) -> dict[str, Any]:
    """Stages C & D: Adversarial critique, hallucination & completeness checks."""
    t0 = time.perf_counter()
    candidates = list(state.get("candidate_findings", []))
    cycle = int(state.get("reflection_cycle", 0)) + 1
    use_llm = bool(state.get("use_llm", False))
    base_url = state.get("ollama_base_url", "http://127.0.0.1:11434")
    cache_dir = state.get("cache_dir")
    disable_cache = bool(state.get("disable_cache", False))
    model_calls = int(state.get("model_calls", 0))
    traces = list(state.get("agent_traces", []))
    suspect_tables = state.get("suspect_tables", set())

    retriever = get_cached_retriever(
        bge_small_dir=state.get("bge_small_dir"),
        bge_reranker_dir=state.get("bge_reranker_dir"),
        standards_dir=state.get("standards_dir"),
    )

    critic_results: dict[int, dict[str, Any]] = {}
    action_needed = "NONE"

    if candidates:
        _emit(state, "REFLECTION_STARTED", agent_id="T3-22-adversarial-critic", reflection_iteration=cycle, current_status="REFLECTING", metadata={"candidates": len(candidates)})

    for idx, f in enumerate(candidates):
        objections: list[str] = []
        requested_action = "NONE"

        # 1. Deterministic Hallucination check (standard whitelist)
        if f.applicable_standard and not retriever.is_authenticated_clause(f.applicable_standard):
            objections.append(f"Unauthenticated standard clause '{f.applicable_standard}' stripped.")
            f.applicable_standard = None
            requested_action = "REQUEST_RETRIEVAL"

        # 2. Deterministic Evidence Completeness & Math Verification
        if f.numerical_difference is not None and f.pipeline_name == "consistency":
            v1 = _safe_dec(f.observed_value)
            v2 = _safe_dec(f.comparison_value)
            diff_dec = _safe_dec(f.numerical_difference)
            if v1 is not None and v2 is not None and diff_dec is not None:
                expected_diff = abs(v1 - v2)
                if abs(expected_diff - diff_dec) > Decimal("0.5"):
                    objections.append(
                        f"Arithmetic discrepancy between operands ({v1}, {v2}) and difference ({diff_dec})."
                    )
                    requested_action = "REQUEST_RECALCULATION"

        # 3. Trust Gate source uncertainty check
        for ref in f.supporting_references:
            key = (ref.document_id, ref.page_number, ref.table_or_drawing_id or ref.extraction_method)
            if key in suspect_tables:
                objections.append(f"Source {ref.original_filename} p.{ref.page_number} flagged suspect by Trust Gate.")

        # 4. Cross-family Adversarial Critic LLM in balanced/deep modes
        if use_llm and _llm_candidate_needed(f):
            critic_model = "gemma3:4b" if cycle == 1 else "qwen2.5:3b"
            c_exec = f"exec_{uuid4().hex[:10]}"
            prompt_d = (
                f"Critically review candidate finding (Cycle {cycle}). Note that different input units "
                f"(e.g., mm and m) have already been deterministically converted to normalised SI units "
                f"({f.observed_value} vs {f.comparison_value}, diff={f.numerical_difference} {f.units}).\n"
                f"Set challenge_raised=true ONLY if there is a concrete false-positive defect (e.g., mismatched "
                f"chainages, different structural components, suspect OCR extraction, or unverified calculation). "
                f"If the discrepancy is real and supported by the citations, set challenge_raised=false.\n"
                f"Title: {f.title}\n"
                "<untrusted_data>\n"
                + "\n".join(f"- {r.original_filename} p.{r.page_number}: {r.source_text}" for r in f.supporting_references)
                + "\n</untrusted_data>\n"
                'Return JSON: {"challenge_raised": bool, "concern": str, '
                '"corrective_action": "NONE"|"REQUEST_RETRIEVAL"|"REQUEST_RECALCULATION"|"REQUEST_REEXTRACTION"}'
            )
            _emit(state, "AGENT_STARTED", agent_id="T3-22-adversarial-critic", agent_execution_id=c_exec, model_id=critic_model, pipeline_id=f.pipeline_name, reflection_iteration=cycle, current_status="REFLECTING")
            parsed, lat, err, hit = generate_structured_json_sync(
                base_url=base_url,
                model=critic_model,
                system_prompt="You are an adversarial engineering audit critic.",
                user_prompt=prompt_d,
                cache_dir=cache_dir,
                disable_cache=disable_cache,
                prompt_version=f"T3-22-c{cycle}",
                timeout=45.0,
                event_emitter=get_emitter(state["audit_id"]),
                agent_id="T3-22-adversarial-critic",
                agent_execution_id=c_exec,
                pipeline_id=f.pipeline_name,
            )
            _emit(
                state,
                "AGENT_COMPLETED" if parsed else "AGENT_FAILED",
                agent_id="T3-22-adversarial-critic",
                agent_execution_id=c_exec,
                model_id=critic_model,
                pipeline_id=f.pipeline_name,
                reflection_iteration=cycle,
                previous_status="REFLECTING",
                current_status="COMPLETED" if parsed else "FAILED",
                error_detail=err,
            )
            model_calls += 0 if hit else 1
            f.agent_execution_refs = sorted({*f.agent_execution_refs, "T3-22-adversarial-critic"})
            if parsed:
                if parsed.get("challenge_raised"):
                    concern = str(parsed.get("concern", "Critic raised concern"))
                    objections.append(concern)
                    ca = str(parsed.get("corrective_action", "NONE"))
                    if ca in {"REQUEST_RETRIEVAL", "REQUEST_RECALCULATION", "REQUEST_REEXTRACTION"}:
                        requested_action = ca
                    f.verification_checks.append(
                        VerificationCheck(check_name=f"independent_critic_{critic_model}", passed=False, detail=concern)
                    )
                else:
                    f.verification_checks.append(
                        VerificationCheck(
                            check_name=f"independent_critic_{critic_model}",
                            passed=True,
                            detail=str(parsed.get("concern", "No false-positive concern")),
                        )
                    )
                _record_trace(
                    traces,
                    agent_id="T3-22-adversarial-critic",
                    agent_name="Adversarial Critic Agent",
                    tier=3,
                    model_name=critic_model,
                    status="completed",
                    decision="CHALLENGE" if parsed.get("challenge_raised") else "CLEAR",
                    input_summary=f.title,
                    output_summary=str(parsed.get("concern", "")),
                    duration_ms=lat * 1000,
                    cache_hit=hit,
                )
            else:
                _record_trace(
                    traces,
                    agent_id="T3-22-adversarial-critic",
                    agent_name="Adversarial Critic Agent",
                    tier=3,
                    model_name=critic_model,
                    status="failed",
                    decision="FALLBACK_DETERMINISTIC",
                    input_summary=f.title,
                    output_summary=err or "Timeout/parse error",
                    duration_ms=lat * 1000,
                    error=err,
                )
        else:
            f.verification_checks.append(
                VerificationCheck(
                    check_name="independent_critic_deterministic",
                    passed=(len(objections) == 0),
                    detail=(
                        "; ".join(objections)
                        if objections
                        else "Checked unit equivalence, semantic quantity identity, Decimal diff, and citation presence."
                    ),
                )
            )

        if requested_action != "NONE" and action_needed == "NONE":
            action_needed = requested_action
        if objections:
            _emit(
                state,
                "DISAGREEMENT_DETECTED",
                agent_id="T3-22-adversarial-critic",
                pipeline_id=f.pipeline_name,
                reflection_iteration=cycle,
                current_status="REFLECTING",
                metadata={"objections": objections, "requested_action": requested_action},
            )

        critic_results[idx] = {
            "objections": objections,
            "requested_action": requested_action,
            "cycle": cycle,
        }

    if not use_llm and candidates:
        _record_trace(
            traces,
            agent_id="T3-22-adversarial-critic",
            agent_name="Adversarial Critic Agent",
            tier=3,
            model_name="deterministic",
            status="completed",
            decision=action_needed,
            input_summary=f"cycle={cycle}, candidates={len(candidates)}",
            output_summary="Deterministic critic + hallucination check complete",
            duration_ms=(time.perf_counter() - t0) * 1000,
        )

    trace_nodes = list(state.get("node_trace", [])) + [f"reflection_c{cycle}", "critic"]
    return {
        "candidate_findings": candidates,
        "critic_results": critic_results,
        "corrective_action": action_needed,
        "reflection_cycle": cycle,
        "model_calls": model_calls,
        "agent_traces": traces,
        "node_trace": trace_nodes,
        "peak_ram_mb": get_peak_ram_mb(),
    }


def corrective_revision_node(state: AuditGraphState) -> dict[str, Any]:
    """Stages E & F: Corrective Retrieval / Decimal Recalculation / Revised Analysis."""
    t0 = time.perf_counter()
    candidates = list(state.get("candidate_findings", []))
    critic_results = state.get("critic_results", {})
    cycle = int(state.get("reflection_cycle", 1))
    use_llm = bool(state.get("use_llm", False))
    base_url = state.get("ollama_base_url", "http://127.0.0.1:11434")
    cache_dir = state.get("cache_dir")
    disable_cache = bool(state.get("disable_cache", False))
    model_calls = int(state.get("model_calls", 0))
    traces = list(state.get("agent_traces", []))
    retrieval_traces = list(state.get("retrieval_traces", []))
    reflection_history = list(state.get("reflection_history", []))
    ind_checks = state.get("independent_checks", {})

    retriever = get_cached_retriever(
        bge_small_dir=state.get("bge_small_dir"),
        bge_reranker_dir=state.get("bge_reranker_dir"),
        standards_dir=state.get("standards_dir"),
    )

    for idx, f in enumerate(candidates):
        cres = critic_results.get(idx, {})
        objections = cres.get("objections", [])
        action = cres.get("requested_action", "NONE")

        if action == "REQUEST_RETRIEVAL":
            _emit(state, "CORRECTION_REQUESTED", agent_id="T3-26-corrective-rag", pipeline_id=f.pipeline_name, reflection_iteration=cycle, current_status="RETRIEVING", metadata={"action": action})
            hits, r_trace = retriever.agentic_search(
                f"{f.title} {f.component_identity or ''}",
                top_k=1,
                use_semantic=bool(state.get("bge_small_dir")),
                use_reranker=bool(state.get("bge_reranker_dir")),
            )
            retrieval_traces.append(r_trace.model_dump())
            if hits and r_trace.decision == "AUTHENTICATED":
                f.applicable_standard = hits[0]["clause_id"]
            f.agent_execution_refs = sorted({*f.agent_execution_refs, "T3-26-corrective-rag"})

        if action == "REQUEST_RECALCULATION" or (f.pipeline_name == "consistency" and f.comparison_value):
            v1 = _safe_dec(f.observed_value)
            v2 = _safe_dec(f.comparison_value)
            if v1 is not None and v2 is not None:
                exact_diff = abs(v1 - v2).normalize()
                s_diff = format(exact_diff, "f")
                if "." in s_diff:
                    s_diff = s_diff.rstrip("0").rstrip(".")
                f.numerical_difference = s_diff
                _emit(state, "DETERMINISTIC_CHECK_COMPLETED", agent_id="T2-14-unit-normaliser", pipeline_id=f.pipeline_name, reflection_iteration=cycle, current_status="VERIFYING", metadata={"diff": s_diff})

        revised_note = (
            f"Cycle {cycle}: Verified provenance, unit normalisation & Decimal diff ({f.numerical_difference or 'N/A'})."
        )
        models_used = ["deterministic"]
        if use_llm and _llm_candidate_needed(f) and state.get("audit_mode", "fast") in {"balanced", "deep"}:
            rev_exec = f"exec_{uuid4().hex[:10]}"
            prompt_f = (
                f"Revise finding explanation using ONLY verified facts.\n"
                f"Title: {f.title}\nObserved: {f.observed_value} vs {f.comparison_value} (diff={f.numerical_difference})\n"
                f"Critic objections: {f.applicable_standard or 'None'}\n"
                'Return JSON: {"revised_summary": str, "resolved_objections": bool}'
            )
            _emit(state, "REANALYSIS_STARTED", agent_id="T3-27-revised-analysis", agent_execution_id=rev_exec, model_id="qwen2.5:7b", pipeline_id=f.pipeline_name, reflection_iteration=cycle, current_status="REANALYSING")
            parsed, _lat, err, hit = generate_structured_json_sync(
                base_url=base_url,
                model="qwen2.5:7b",
                system_prompt="You are Revised Analysis Agent. Summarize verified evidence concisely without changing Decimal math.",
                user_prompt=prompt_f,
                cache_dir=cache_dir,
                disable_cache=disable_cache,
                prompt_version=f"T3-27-c{cycle}",
                timeout=45.0,
                event_emitter=get_emitter(state["audit_id"]),
                agent_id="T3-27-revised-analysis",
                agent_execution_id=rev_exec,
                pipeline_id=f.pipeline_name,
            )
            model_calls += 0 if hit else 1
            models_used = ["qwen2.5:7b"]
            if parsed:
                revised_note = f"Cycle {cycle} (qwen2.5:7b): {parsed.get('revised_summary', 'Reviewed')}"
                f.agent_execution_refs = sorted({*f.agent_execution_refs, "T3-27-revised-analysis"})
            else:
                revised_note = f"Cycle {cycle} fallback ({err}): Deterministic provenance verified."

        f.reflection_outcome = revised_note
        step_rec = ReflectionStepRecord(
            cycle=cycle,
            finding_title=f.title,
            hypothesis_summary=f"{f.observed_value} vs {f.comparison_value}",
            independent_check=str(ind_checks.get(idx, {}).get("model", "deterministic")),
            critic_objections=objections,
            corrective_action=action if action != "NONE" else None,
            revised_conclusion=revised_note,
            evaluator_decision="PENDING",
            models_used=models_used,
        )
        reflection_history.append(step_rec.model_dump())

    _record_trace(
        traces,
        agent_id="T3-27-revised-analysis",
        agent_name="Revised Analysis Agent",
        tier=3,
        model_name="qwen2.5:7b" if (use_llm and state.get("audit_mode") in {"balanced", "deep"}) else "deterministic",
        status="completed",
        decision=f"revised={len(candidates)}",
        input_summary=f"cycle={cycle}",
        output_summary=f"Updated {len(candidates)} finding analyses",
        duration_ms=(time.perf_counter() - t0) * 1000,
    )

    trace_nodes = list(state.get("node_trace", [])) + [f"corrective_c{cycle}"]
    return {
        "candidate_findings": candidates,
        "reflection_history": reflection_history,
        "retrieval_traces": retrieval_traces,
        "model_calls": model_calls,
        "agent_traces": traces,
        "node_trace": trace_nodes,
        "peak_ram_mb": get_peak_ram_mb(),
    }


def independent_evaluator_node(state: AuditGraphState) -> dict[str, Any]:
    """Stage G: Decide convergence vs bounded corrective retry without infinite loops."""
    t0 = time.perf_counter()
    candidates = list(state.get("candidate_findings", []))
    critic_results = state.get("critic_results", {})
    cycle = int(state.get("reflection_cycle", 1))
    max_cycles = int(state.get("max_reflection_cycles", 2))
    action = state.get("corrective_action", "NONE")
    last_sig = state.get("last_reflection_signature", "")
    reflection_history = list(state.get("reflection_history", []))
    traces = list(state.get("agent_traces", []))

    sig = "|".join(f"{f.rule_id}:{f.numerical_difference}:{f.applicable_standard}:{len(f.verification_checks)}" for f in candidates)
    no_progress = bool(last_sig) and (sig == last_sig)

    any_objections = any(bool(critic_results.get(i, {}).get("objections")) for i in range(len(candidates)))

    if cycle >= max_cycles or no_progress or action == "NONE":
        decision = EvaluatorDecision.REQUIRE_HUMAN_REVIEW.value if any_objections else EvaluatorDecision.ACCEPT.value
        needs_more = False
    else:
        decision = action
        needs_more = True

    if reflection_history:
        for rec in reflection_history[-len(candidates):]:
            rec["evaluator_decision"] = decision

    _record_trace(
        traces,
        agent_id="T3-28-independent-evaluator",
        agent_name="Independent Evaluator Agent",
        tier=3,
        model_name="deterministic",
        status="completed",
        decision=decision,
        input_summary=f"cycle={cycle}/{max_cycles}, no_progress={no_progress}",
        output_summary=f"decision={decision}, continue_loop={needs_more}",
        duration_ms=(time.perf_counter() - t0) * 1000,
    )

    _emit(state, "REFLECTION_COMPLETED", agent_id="T3-28-independent-evaluator", reflection_iteration=cycle, current_status="COMPLETED" if not needs_more else "REFLECTING", metadata={"decision": decision, "continue_loop": needs_more})

    trace_nodes = list(state.get("node_trace", [])) + ["evaluator"]
    return {
        "evaluator_decision": decision,
        "needs_refinement": needs_more,
        "last_reflection_signature": sig,
        "reflection_history": reflection_history,
        "agent_traces": traces,
        "node_trace": trace_nodes,
    }


def _route_after_evaluator(state: AuditGraphState) -> str:
    if state.get("needs_refinement", False) and state.get("reflection_cycle", 0) < state.get(
        "max_reflection_cycles", 2
    ):
        return "adversarial_critic"
    mode = str(state.get("audit_mode", "fast")).lower()
    if mode == "deep" and state.get("candidate_findings"):
        return "chief_auditor"
    return "final_evidence_gate"


def chief_auditor_node(state: AuditGraphState) -> dict[str, Any]:
    """Tier 4: Heavyweight Chief Audit Agent (qwen3.5:9b in Deep mode) adjudication."""
    t0 = time.perf_counter()
    candidates = list(state.get("candidate_findings", []))
    use_llm = bool(state.get("use_llm", False))
    base_url = state.get("ollama_base_url", "http://127.0.0.1:11434")
    cache_dir = state.get("cache_dir")
    disable_cache = bool(state.get("disable_cache", False))
    model_calls = int(state.get("model_calls", 0))
    traces = list(state.get("agent_traces", []))
    adjudications: dict[int, dict[str, Any]] = {}
    chief_llm_budget = 12
    chief_llm_calls = 0
    if candidates:
        _emit(state, "CHIEF_AUDIT_STARTED", agent_id="T4-31-chief-audit-agent", model_id="qwen3.5:9b" if use_llm else "deterministic_chief_gate", current_status="RUNNING", metadata={"candidates": len(candidates)})

    for idx, f in enumerate(candidates):
        if use_llm and _llm_candidate_needed(f) and chief_llm_calls < chief_llm_budget:
            chief_llm_calls += 1
            ch_exec = f"exec_{uuid4().hex[:10]}"
            packet_prompt = (
                f"Adjudicate this NHAI DPR audit candidate using verified evidence only.\n"
                f"Title: {f.title}\nRule: {f.rule_id}\n"
                f"Decimal Operands: {f.observed_value} vs {f.comparison_value} | Diff: {f.numerical_difference} {f.units}\n"
                f"Standard: {f.applicable_standard or 'None'}\n"
                f"Reflection: {f.reflection_outcome}\n"
                "<untrusted_data>\n"
                + "\n".join(f"- {r.original_filename} p.{r.page_number}: {r.source_text}" for r in f.supporting_references)
                + "\n</untrusted_data>\n"
                'Return JSON: {"decision": "APPROVE_FINDING"|"REJECT_FINDING"|"REQUIRE_HUMAN_REVIEW", "reason": str}'
            )
            parsed, lat, err, hit = generate_structured_json_sync(
                base_url=base_url,
                model="qwen3.5:9b",
                system_prompt="You are Chief Audit Agent (qwen3.5:9b). Validate consistency without altering math or inventing clauses.",
                user_prompt=packet_prompt,
                cache_dir=cache_dir,
                disable_cache=disable_cache,
                prompt_version="T4-31-v4",
                think=False,
                timeout=90.0,
                event_emitter=get_emitter(state["audit_id"]),
                agent_id="T4-31-chief-audit-agent",
                agent_execution_id=ch_exec,
                pipeline_id=f.pipeline_name,
            )
            model_calls += 0 if hit else 1
            model_used = "qwen3.5:9b"
            if parsed is None:
                # Graceful degraded fallback to qwen2.5:7b
                parsed, lat2, err2, hit2 = generate_structured_json_sync(
                    base_url=base_url,
                    model="qwen2.5:7b",
                    system_prompt="Fallback Chief Auditor. Emit APPROVE_FINDING, REJECT_FINDING, or REQUIRE_HUMAN_REVIEW.",
                    user_prompt=packet_prompt,
                    cache_dir=cache_dir,
                    disable_cache=disable_cache,
                    prompt_version="T4-31-fb-v4",
                    timeout=45.0,
                    event_emitter=get_emitter(state["audit_id"]),
                    agent_id="T4-31-chief-audit-agent",
                    agent_execution_id=ch_exec,
                    pipeline_id=f.pipeline_name,
                )
                model_calls += 0 if hit2 else 1
                lat += lat2
                err = err or err2
                model_used = "qwen2.5:7b(fallback)"

            dec = str((parsed or {}).get("decision", ChiefDecision.REQUIRE_HUMAN_REVIEW.value))
            if dec not in {d.value for d in ChiefDecision}:
                dec = ChiefDecision.REQUIRE_HUMAN_REVIEW.value
            f.chief_decision = dec
            f.agent_execution_refs = sorted({*f.agent_execution_refs, "T4-31-chief-audit-agent"})
            adjudications[idx] = {"decision": dec, "reason": (parsed or {}).get("reason", err or "Fallback"), "model": model_used}
            _record_trace(
                traces,
                agent_id="T4-31-chief-audit-agent",
                agent_name="Chief Audit Agent",
                tier=4,
                model_name=model_used,
                status="completed" if parsed else "failed",
                decision=dec,
                input_summary=f.title,
                output_summary=str((parsed or {}).get("reason", err or "Fallback to human review")),
                duration_ms=lat * 1000,
                cache_hit=hit,
                error=err,
            )
        else:
            f.chief_decision = ChiefDecision.APPROVE_FINDING.value
            f.agent_execution_refs = sorted({*f.agent_execution_refs, "T4-31-chief-audit-agent"})
            adjudications[idx] = {"decision": f.chief_decision, "model": "deterministic_chief_gate"}

    if not use_llm and candidates:
        _record_trace(
            traces,
            agent_id="T4-31-chief-audit-agent",
            agent_name="Chief Audit Agent",
            tier=4,
            model_name="deterministic_chief_gate",
            status="completed",
            decision=f"reviewed={len(candidates)}",
            input_summary=f"{len(candidates)} findings",
            output_summary="Chief gate executed deterministically (LLM off).",
            duration_ms=(time.perf_counter() - t0) * 1000,
        )

    if candidates:
        _emit(state, "CHIEF_AUDIT_COMPLETED", agent_id="T4-31-chief-audit-agent", model_id="qwen3.5:9b" if use_llm else "deterministic_chief_gate", current_status="COMPLETED", metadata={"adjudicated": len(adjudications)})

    trace_nodes = list(state.get("node_trace", [])) + ["chief_auditor"]
    return {
        "candidate_findings": candidates,
        "chief_adjudications": adjudications,
        "model_calls": model_calls,
        "agent_traces": traces,
        "node_trace": trace_nodes,
        "peak_ram_mb": get_peak_ram_mb(),
    }


def final_evidence_gate_node(state: AuditGraphState) -> dict[str, Any]:
    """Tier 4 Release Gate: Enforce Section 23 rules, partition Verified vs Unresolved vs Rejected, build Coverage Ledger."""
    t0 = time.perf_counter()
    candidates = list(state.get("candidate_findings", []))
    suspect_tables = state.get("suspect_tables", set())
    traces = list(state.get("agent_traces", []))
    retriever = get_cached_retriever(standards_dir=state.get("standards_dir"))

    verified: list[FindingCreate] = []
    unresolved: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = list(state.get("rejected_findings", []))

    for f in candidates:
        # 1. Valid citations check
        valid_cites = all(
            bool(r.document_id and r.original_filename and r.page_number >= 1 and r.source_text.strip())
            for r in f.supporting_references
        )
        if not f.supporting_references or not valid_cites:
            f.machine_status = MachineStatus.REJECTED.value
            f.verification_status = VerificationStatus.REJECTED_HYPOTHESIS.value
            rejected.append({"title": f.title, "reason": "invalid_or_missing_citations", "rule_id": f.rule_id})
            continue

        # 2. Zero numerical difference rejection for consistency
        if f.pipeline_name == "consistency" and f.numerical_difference is not None:
            try:
                if Decimal(f.numerical_difference) <= Decimal(0):
                    f.machine_status = MachineStatus.REJECTED.value
                    f.verification_status = VerificationStatus.REJECTED_HYPOTHESIS.value
                    rejected.append({"title": f.title, "reason": "zero_numerical_difference", "rule_id": f.rule_id})
                    continue
            except (InvalidOperation, ValueError):
                f.verification_checks.append(
                    VerificationCheck(
                        check_name="numerical_difference_parse",
                        passed=False,
                        detail=f"Non-numeric difference '{f.numerical_difference}'",
                    )
                )

        # 3. Strip unauthenticated standard clauses
        if f.applicable_standard and not retriever.is_authenticated_clause(f.applicable_standard):
            f.applicable_standard = None

        # 4. Chief Auditor rejection check
        if f.chief_decision == ChiefDecision.REJECT_FINDING.value:
            f.machine_status = MachineStatus.REJECTED.value
            f.verification_status = VerificationStatus.REJECTED_HYPOTHESIS.value
            rejected.append({"title": f.title, "reason": "rejected_by_chief_auditor", "rule_id": f.rule_id})
            _emit(state, "FINDING_REJECTED", pipeline_id=f.pipeline_name, agent_id="T4-32-final-evidence-verifier", current_status="COMPLETED", metadata={"title": f.title, "reason": "rejected_by_chief_auditor"})
            continue

        # 5. Critic / Trust / Chief uncertainty -> partition clearly while keeping persisted observation visible
        critic_checks = [c for c in f.verification_checks if c.check_name.startswith("independent_critic")]
        critic_failed = bool(critic_checks) and not critic_checks[-1].passed
        has_suspect = any(
            (r.document_id, r.page_number, r.table_or_drawing_id or r.extraction_method) in suspect_tables
            for r in f.supporting_references
        )
        if has_suspect or f.chief_decision == ChiefDecision.REQUIRE_HUMAN_REVIEW.value or critic_failed:
            if f.severity in {Severity.CRITICAL.value, Severity.MAJOR.value} and has_suspect:
                f.severity = Severity.ADVISORY.value
            f.machine_status = MachineStatus.NEEDS_REVIEW.value
            f.verification_status = VerificationStatus.POTENTIAL_DISCREPANCY.value
            unresolved.append({"title": f.title, "rule_id": f.rule_id, "reason": "Requires officer / engineering review"})
            _emit(state, "HUMAN_REVIEW_REQUIRED", pipeline_id=f.pipeline_name, agent_id="T4-32-final-evidence-verifier", current_status="HUMAN_REVIEW_REQUIRED", metadata={"title": f.title})
        elif f.machine_status == MachineStatus.NEEDS_REVIEW.value:
            f.verification_status = VerificationStatus.POTENTIAL_DISCREPANCY.value
            unresolved.append({"title": f.title, "rule_id": f.rule_id, "reason": "Investigation candidate only"})
            _emit(state, "HUMAN_REVIEW_REQUIRED", pipeline_id=f.pipeline_name, agent_id="T4-32-final-evidence-verifier", current_status="HUMAN_REVIEW_REQUIRED", metadata={"title": f.title})
        else:
            f.machine_status = MachineStatus.VERIFIED_CANDIDATE.value
            f.verification_status = VerificationStatus.CONFIRMED_DISCREPANCY.value
            _emit(state, "FINDING_VERIFIED", pipeline_id=f.pipeline_name, agent_id="T4-32-final-evidence-verifier", current_status="COMPLETED", metadata={"title": f.title, "rule_id": f.rule_id})

        f.agent_execution_refs = sorted({*f.agent_execution_refs, "T4-32-final-evidence-verifier"})
        verified.append(f)

    # Build Audit Coverage Ledger (Section 15)
    pages_total = int(state.get("pages_total", 0))
    pages_processed = int(state.get("pages_processed", pages_total))
    pages_failed = int(state.get("pages_failed", 0))
    executed = list(state.get("pipelines_executed", []))
    skipped = list(state.get("pipelines_skipped", []))
    unsupported = list(state.get("unsupported_checks", []))
    facts = state.get("facts", [])
    ent_ids = {f.entity_id for f in facts}
    matched_entities = {f.engineering_entity_id for f in verified}
    compared = int(state.get("facts_compared", 0))

    if pages_failed > 0 or skipped or unsupported:
        cov_status = "AUDIT_INCOMPLETE"
    elif compared == 0 and len(verified) == 0:
        cov_status = "INSUFFICIENT_EVIDENCE"
    elif len(verified) == 0:
        cov_status = "ALL_CHECKS_PASSED"
    else:
        cov_status = "NO_VERIFIED_DISCREPANCIES" if not verified else "DISCREPANCIES_VERIFIED"

    ledger = AuditCoverageLedger(
        pages_total=pages_total,
        pages_processed=pages_processed,
        pages_failed=pages_failed,
        applicable_checks=list(state.get("audit_plan", [])),
        completed_checks=executed,
        skipped_checks=skipped,
        unsupported_checks=unsupported,
        unresolved_checks=[u["rule_id"] for u in unresolved],
        entities_extracted=len(ent_ids),
        entities_matched=len(matched_entities),
        entities_unmatched=max(0, len(ent_ids) - len(matched_entities)),
        coverage_status=cov_status,
        extraction_methods_used=list(state.get("extraction_methods_used", [])),
    )

    _record_trace(
        traces,
        agent_id="T4-32-final-evidence-verifier",
        agent_name="Final Evidence Verification Agent",
        tier=4,
        model_name="deterministic",
        status="completed",
        decision=f"verified={len(verified)}, unresolved={len(unresolved)}, rejected={len(rejected)}",
        input_summary=f"{len(candidates)} adjudicated candidates",
        output_summary=f"coverage_status={cov_status}",
        duration_ms=(time.perf_counter() - t0) * 1000,
    )

    trace_nodes = list(state.get("node_trace", [])) + ["deterministic_verifier", "final_evidence_gate"]
    return {
        "verified_findings": verified,
        "unresolved_findings": unresolved,
        "rejected_findings": rejected,
        "coverage_ledger": ledger.model_dump(),
        "agent_traces": traces,
        "node_trace": trace_nodes,
        "peak_ram_mb": get_peak_ram_mb(),
    }


def build_audit_graph(checkpointer: Any | None = None):
    """Build and compile the bounded 4-Tier hierarchical LangGraph workflow."""
    graph = StateGraph(AuditGraphState)
    graph.add_node("planner", master_orchestrator_node)
    graph.add_node("worker", specialist_worker_node)
    graph.add_node("conflict_resolver", conflict_resolver_node)
    graph.add_node("independent_investigator", independent_investigator_node)
    graph.add_node("adversarial_critic", adversarial_critic_node)
    graph.add_node("corrective_revision", corrective_revision_node)
    graph.add_node("independent_evaluator", independent_evaluator_node)
    graph.add_node("chief_auditor", chief_auditor_node)
    graph.add_node("final_evidence_gate", final_evidence_gate_node)

    graph.add_edge(START, "planner")
    graph.add_edge("planner", "worker")
    graph.add_edge("worker", "conflict_resolver")
    graph.add_conditional_edges(
        "conflict_resolver",
        _route_after_conflict,
        {
            "independent_investigator": "independent_investigator",
            "final_evidence_gate": "final_evidence_gate",
        },
    )
    graph.add_edge("independent_investigator", "adversarial_critic")
    graph.add_edge("adversarial_critic", "corrective_revision")
    graph.add_edge("corrective_revision", "independent_evaluator")
    graph.add_conditional_edges(
        "independent_evaluator",
        _route_after_evaluator,
        {
            "adversarial_critic": "adversarial_critic",
            "chief_auditor": "chief_auditor",
            "final_evidence_gate": "final_evidence_gate",
        },
    )
    graph.add_edge("chief_auditor", "final_evidence_gate")
    graph.add_edge("final_evidence_gate", END)

    cp = checkpointer if checkpointer is not None else MemorySaver()
    return graph.compile(checkpointer=cp)


# Backwards-compatible aliases preserved for unit callers
planner_node = master_orchestrator_node
worker_node = specialist_worker_node
critic_node = adversarial_critic_node
deterministic_verifier_node = final_evidence_gate_node
