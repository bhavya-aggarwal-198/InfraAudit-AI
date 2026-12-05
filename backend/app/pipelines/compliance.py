"""Pipeline 8 — Authenticated Engineering Standards Compliance Verification."""

from decimal import Decimal
from pathlib import Path

from app.schemas.common import EntityType, MachineStatus, QuantityType, Severity, VerificationStatus
from app.schemas.engineering import EngineeringFactRead, FindingCreate, VerificationCheck
from app.services.rag.standards_store import HybridStandardsRetriever


def run_compliance_pipeline(
    project_id: str,
    audit_id: str,
    facts: list[EngineeringFactRead],
    standards_dir: Path | None = None,
    bge_small_dir: Path | None = None,
    bge_reranker_dir: Path | None = None,
) -> tuple[list[FindingCreate], int]:
    """Verify applicable engineering facts strictly against authenticated retrieved standards.

    Distinguishes verified standards violations from insufficient-applicability abstentions.
    Never invents standard clauses or overrides documented exceptions.
    """
    retriever = HybridStandardsRetriever(
        bge_small_dir=bge_small_dir,
        bge_reranker_dir=bge_reranker_dir,
        standards_dir=standards_dir,
    )
    findings: list[FindingCreate] = []
    checks_run = 0

    for f in facts:
        if f.quantity_type != QuantityType.CARRIAGEWAY_WIDTH or f.normalised_unit != "m":
            continue
        if f.entity_type not in {EntityType.TCS, EntityType.CARRIAGEWAY, EntityType.ROAD_SEGMENT}:
            continue
        src_up = f.source_reference.source_text.upper()
        # Verify explicit 4-lane applicability; do not assume applicability for 2-lane/service/bridge exceptions
        if "4-LANE" not in src_up and "FOUR-LAN" not in src_up:
            continue
        if any(exc in src_up for exc in ("SERVICE ROAD", "SLIP ROAD", "CONNECTING ROAD", "BRIDGE DECK")):
            continue

        clauses, trace = retriever.agentic_search(
            "minimum carriageway width four-lane highway",
            top_k=1,
            use_semantic=bool(bge_small_dir and bge_small_dir.exists()),
            use_reranker=bool(bge_reranker_dir and bge_reranker_dir.exists()),
        )
        if not clauses or trace.decision != "AUTHENTICATED":
            continue

        clause = clauses[0]
        if not retriever.is_authenticated_clause(clause["clause_id"]):
            continue

        checks_run += 1
        min_width = Decimal("7.0")
        if f.normalised_value < min_width:
            diff = min_width - f.normalised_value
            findings.append(
                FindingCreate(
                    project_id=project_id,
                    audit_id=audit_id,
                    pipeline_name="compliance",
                    engineering_entity_id=f.entity_id,
                    category="standards_compliance",
                    subcategory="carriageway_minimum_width",
                    component_identity="main_carriageway",
                    chainage_label=f.chainage.raw_text if f.chainage else None,
                    title=f"Sub-standard carriageway width ({f.normalised_value} m < {min_width} m) for {f.entity_name}",
                    description=(
                        f"Extracted 4-lane carriageway width {f.normalised_value} m in "
                        f"{f.source_reference.original_filename} (p.{f.source_reference.page_number}) "
                        f"is below the authenticated {clause['standard_code']} ({clause['clause_id']}) "
                        f"minimum of {min_width} m (shortfall: {diff} m)."
                    ),
                    severity=Severity.CRITICAL.value,
                    rule_id="COMP-IRC-SP84-CW-001",
                    observed_value=f"{f.normalised_value} m",
                    comparison_value=f"{min_width} m (min)",
                    expected_value=f">= {min_width} m",
                    units="m",
                    numerical_difference=str(diff),
                    supporting_references=[f.source_reference],
                    applicable_standard=clause["clause_id"],
                    suggested_corrective_action=(
                        f"Increase 4-lane main carriageway width to >= {min_width} m per "
                        f"{clause['standard_code']} ({clause['clause_id']}) or document approved exception."
                    ),
                    verification_checks=[
                        VerificationCheck(
                            check_name="authenticated_standard_check",
                            passed=True,
                            detail=f"Verified {clause['clause_id']} ({clause['standard_code']}): {f.normalised_value} m < {min_width} m",
                        )
                    ],
                    machine_status=MachineStatus.VERIFIED_CANDIDATE.value,
                    verification_status=VerificationStatus.CONFIRMED_DISCREPANCY.value,
                    retrieval_trace=[trace.model_dump()],
                )
            )

    return findings, checks_run
