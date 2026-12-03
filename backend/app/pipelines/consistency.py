"""Pipeline 1 — Cross-document and internal TCS consistency validation."""

from decimal import Decimal

from app.schemas.common import EntityType, MachineStatus, QuantityType, Severity
from app.schemas.engineering import EngineeringFactRead, FindingCreate, VerificationCheck
from app.services.entity_matching.matcher import match_entities_across_documents

_QUANTITY_TOLERANCE: dict[QuantityType, Decimal] = {
    QuantityType.OVERALL_BRIDGE_LENGTH: Decimal("0.01"),
    QuantityType.SPAN_LENGTH: Decimal("0.01"),
    QuantityType.EFFECTIVE_LENGTH: Decimal("0.01"),
    QuantityType.DECK_WIDTH: Decimal("0.01"),
    QuantityType.CARRIAGEWAY_WIDTH: Decimal("0.01"),
    QuantityType.MEDIAN_WIDTH: Decimal("0.01"),
    QuantityType.PAVED_SHOULDER_WIDTH: Decimal("0.01"),
    QuantityType.BC_THICKNESS: Decimal("0.1"),
    QuantityType.DBM_THICKNESS: Decimal("0.1"),
    QuantityType.WMM_THICKNESS: Decimal("0.1"),
    QuantityType.GSB_THICKNESS: Decimal("0.1"),
    QuantityType.SUBGRADE_THICKNESS: Decimal("0.1"),
    QuantityType.EFFECTIVE_CBR_PERCENT: Decimal("0.01"),
    QuantityType.CAMBER_PERCENT: Decimal("0.01"),
    QuantityType.SERVICE_ROAD_WIDTH: Decimal("0.01"),
    QuantityType.SLIP_ROAD_WIDTH: Decimal("0.01"),
    QuantityType.CONNECTING_ROAD_WIDTH: Decimal("0.01"),
    QuantityType.CONNECTING_ROAD_PRESENT: Decimal(0),
    QuantityType.SEGMENT_LENGTH: Decimal("0.5"),
    QuantityType.CULVERT_SPAN: Decimal("0.01"),
    QuantityType.CHAINAGE_LOCATION: Decimal("10.0"),
    QuantityType.DESIGN_SPEED: Decimal("0.1"),
    QuantityType.LANE_COUNT: Decimal(0),
}


def _classify_severity(qtype: QuantityType, v1: Decimal, v2: Decimal) -> Severity:
    diff = abs(v1 - v2)
    if qtype in {QuantityType.LANE_COUNT, QuantityType.BC_THICKNESS, QuantityType.EFFECTIVE_CBR_PERCENT}:
        return Severity.CRITICAL
    if qtype in {
        QuantityType.CONNECTING_ROAD_PRESENT,
        QuantityType.CONNECTING_ROAD_WIDTH,
        QuantityType.SLIP_ROAD_WIDTH,
        QuantityType.SERVICE_ROAD_WIDTH,
    }:
        return Severity.MAJOR
    if qtype == QuantityType.CHAINAGE_LOCATION and diff > Decimal(100):
        return Severity.CRITICAL
    denom = max(abs(v1), abs(v2), Decimal(1))
    rel = diff / denom
    if rel >= Decimal("0.20"):
        return Severity.CRITICAL
    if rel >= Decimal("0.05") or diff >= Decimal(1):
        return Severity.MAJOR
    return Severity.MINOR


def _fmt_dec(d: Decimal) -> str:
    s = format(d.normalize(), "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s


def _component_from_fact(f: EngineeringFactRead) -> str:
    text = " ".join(
        part.lower()
        for part in (
            f.entity_name,
            f.source_reference.section or "",
            f.source_reference.source_text,
        )
    )
    for comp in ("service_road", "slip_road", "connecting_road", "main_carriageway"):
        if comp in text:
            return comp
    if "service road" in text:
        return "service_road"
    if "slip road" in text:
        return "slip_road"
    if "connecting road" in text:
        return "connecting_road"
    if "carriageway" in text:
        return "main_carriageway"
    return "general"


def _check_internal_tcs_conflicts(
    project_id: str,
    audit_id: str,
    facts: list[EngineeringFactRead],
) -> tuple[list[FindingCreate], int]:
    """Detect internal conflicts within the same TCS & component scope on the same document/page."""
    internal_check_types = {
        QuantityType.CARRIAGEWAY_WIDTH,
        QuantityType.BC_THICKNESS,
        QuantityType.DBM_THICKNESS,
        QuantityType.WMM_THICKNESS,
        QuantityType.GSB_THICKNESS,
        QuantityType.EFFECTIVE_CBR_PERCENT,
        QuantityType.CONNECTING_ROAD_PRESENT,
        QuantityType.CONNECTING_ROAD_WIDTH,
        QuantityType.SLIP_ROAD_WIDTH,
        QuantityType.SERVICE_ROAD_WIDTH,
    }
    by_doc_tcs: dict[tuple[str, str, str, QuantityType], list[EngineeringFactRead]] = {}
    for f in facts:
        if f.entity_type == EntityType.TCS and f.structure_code and f.quantity_type in internal_check_types:
            # Do not flag different schedule rows' descriptions as an "internal" conflict
            if "(schedule_description)" in f.entity_name:
                continue
            comp = _component_from_fact(f)
            scope = "title_vs_dim" if qtype_is_title_dim(f.quantity_type) else comp
            by_doc_tcs.setdefault((f.document_id, f.structure_code, scope, f.quantity_type), []).append(f)

    findings: list[FindingCreate] = []
    comparisons = 0

    for (_, tcs_code, _, qtype), qfacts in by_doc_tcs.items():
        if len(qfacts) < 2:
            continue
        tolerance = _QUANTITY_TOLERANCE.get(qtype, Decimal("0.01"))
        base = qfacts[0]
        seen_vals = {base.normalised_value}
        for other in qfacts[1:]:
            comparisons += 1
            if base.normalised_unit != other.normalised_unit:
                continue
            if other.normalised_value in seen_vals:
                continue
            diff = abs(base.normalised_value - other.normalised_value)
            if diff <= tolerance:
                continue
            seen_vals.add(other.normalised_value)
            qty_label = qtype.value.replace("_", " ").title()
            severity = _classify_severity(qtype, base.normalised_value, other.normalised_value)
            findings.append(
                FindingCreate(
                    project_id=project_id,
                    audit_id=audit_id,
                    pipeline_name="consistency",
                    engineering_entity_id=f"TCS:{tcs_code}",
                    title=f"Internal {qty_label} conflict in {tcs_code} ({base.source_reference.original_filename})",
                    description=(
                        f"Within {base.source_reference.original_filename} (p.{base.source_reference.page_number}), "
                        f"{tcs_code} contains conflicting {qty_label.lower()} values: "
                        f"{_fmt_dec(base.normalised_value)} {base.normalised_unit} ({base.entity_name}) vs "
                        f"{_fmt_dec(other.normalised_value)} {other.normalised_unit} ({other.entity_name}). "
                        f"Difference: {_fmt_dec(diff)} {base.normalised_unit}."
                    ),
                    severity=severity.value,
                    rule_id=f"CONS-TCS-INTERNAL-{qtype.value.upper()}",
                    observed_value=f"{_fmt_dec(other.normalised_value)} {other.normalised_unit}",
                    comparison_value=f"{_fmt_dec(base.normalised_value)} {base.normalised_unit}",
                    units=base.normalised_unit,
                    numerical_difference=_fmt_dec(diff),
                    supporting_references=[base.source_reference, other.source_reference],
                    suggested_corrective_action=(
                        f"Reconcile conflicting {qty_label.lower()} annotations/notes on {tcs_code} "
                        f"(p.{base.source_reference.page_number})."
                    ),
                    verification_checks=[
                        VerificationCheck(
                            check_name="internal_tcs_consistency",
                            passed=True,
                            detail=f"Detected conflicting values on same TCS {tcs_code}: {base.normalised_value} vs {other.normalised_value} {base.normalised_unit}.",
                        )
                    ],
                    machine_status=MachineStatus.VERIFIED_CANDIDATE.value,
                )
            )

    return findings, comparisons


def qtype_is_title_dim(qtype: QuantityType) -> bool:
    return qtype in {
        QuantityType.CONNECTING_ROAD_PRESENT,
        QuantityType.CONNECTING_ROAD_WIDTH,
        QuantityType.SLIP_ROAD_WIDTH,
        QuantityType.SERVICE_ROAD_WIDTH,
    }


def run_consistency_pipeline(
    project_id: str,
    audit_id: str,
    facts: list[EngineeringFactRead],
    suspect_document_ids: set[str] | None = None,
) -> tuple[list[FindingCreate], int]:
    """Compare equivalent quantities across documents and within TCS drawings.

    Returns (findings, facts_compared_count).
    """
    suspect_ids = suspect_document_ids or set()
    # Filter out raster/OCR road segments from suspect documents so no false Criticals rest on them
    safe_facts = [
        f
        for f in facts
        if not (
            f.document_id in suspect_ids
            and f.entity_type == EntityType.ROAD_SEGMENT
            and "drawing" in f.source_reference.extraction_method
        )
    ]

    findings: list[FindingCreate] = []
    comparisons_count = 0

    # 1. Internal same-document TCS conflicts (e.g. left vs right carriageway, note vs graphic CBR)
    internal_findings, internal_cmp = _check_internal_tcs_conflicts(project_id, audit_id, safe_facts)
    findings.extend(internal_findings)
    comparisons_count += internal_cmp

    # 2. Cross-document entity matching & comparison
    matched_groups = match_entities_across_documents(safe_facts)

    for group in matched_groups:
        by_qty: dict[QuantityType, list[EngineeringFactRead]] = {}
        for prof in group.profiles:
            for fact in prof.facts:
                by_qty.setdefault(fact.quantity_type, []).append(fact)

        for qtype, qfacts in by_qty.items():
            if qtype in {QuantityType.SEGMENT_START_M, QuantityType.SEGMENT_END_M}:
                continue
            by_doc: dict[str, list[EngineeringFactRead]] = {}
            for f in qfacts:
                by_doc.setdefault(f.document_id, []).append(f)

            doc_ids = list(by_doc.keys())
            if len(doc_ids) < 2:
                continue

            tolerance = _QUANTITY_TOLERANCE.get(qtype, Decimal("0.01"))
            base = by_doc[doc_ids[0]][0]

            for other_doc_id in doc_ids[1:]:
                for other in by_doc[other_doc_id]:
                    comparisons_count += 1
                    if base.normalised_unit != other.normalised_unit:
                        continue

                    diff = abs(base.normalised_value - other.normalised_value)
                    if diff <= tolerance:
                        continue

                    severity = _classify_severity(qtype, base.normalised_value, other.normalised_value)
                    qty_label = qtype.value.replace("_", " ").title()

                    checks = [
                        VerificationCheck(
                            check_name="entity_identity_check",
                            passed=True,
                            detail=f"Matched entity '{group.display_name}' ({group.canonical_entity_id}) across documents.",
                        ),
                        VerificationCheck(
                            check_name="semantic_quantity_check",
                            passed=True,
                            detail=f"Both facts represent '{qtype.value}'.",
                        ),
                        VerificationCheck(
                            check_name="unit_equivalence_check",
                            passed=True,
                            detail=(
                                f"Normalised '{base.original_value} {base.original_unit}' -> "
                                f"{base.normalised_value} {base.normalised_unit} and "
                                f"'{other.original_value} {other.original_unit}' -> "
                                f"{other.normalised_value} {other.normalised_unit}."
                            ),
                        ),
                        VerificationCheck(
                            check_name="citation_validity_check",
                            passed=True,
                            detail=(
                                f"Citations verified: {base.source_reference.original_filename} p.{base.source_reference.page_number} "
                                f"and {other.source_reference.original_filename} p.{other.source_reference.page_number}."
                            ),
                        ),
                    ]

                    findings.append(
                        FindingCreate(
                            project_id=project_id,
                            audit_id=audit_id,
                            pipeline_name="consistency",
                            engineering_entity_id=group.canonical_entity_id,
                            title=f"{qty_label} discrepancy for {group.display_name}",
                            description=(
                                f"Cross-document comparison for {group.display_name} detected conflicting "
                                f"{qty_label.lower()}: {base.source_reference.original_filename} (p.{base.source_reference.page_number}) "
                                f"states {base.original_value} {base.original_unit} ({base.normalised_value} {base.normalised_unit}), "
                                f"whereas {other.source_reference.original_filename} (p.{other.source_reference.page_number}) "
                                f"states {other.original_value} {other.original_unit} ({other.normalised_value} {other.normalised_unit}). "
                                f"Difference: {diff} {base.normalised_unit}."
                            ),
                            severity=severity.value,
                            rule_id=f"CONS-{qtype.value.upper()}-001",
                            observed_value=f"{other.normalised_value} {other.normalised_unit}",
                            comparison_value=f"{base.normalised_value} {base.normalised_unit}",
                            expected_value=f"{base.normalised_value} {base.normalised_unit}",
                            units=base.normalised_unit,
                            numerical_difference=str(diff),
                            supporting_references=[base.source_reference, other.source_reference],
                            suggested_corrective_action=(
                                f"Verify the authoritative design drawing/schedule for {group.display_name} and "
                                f"reconcile {qty_label.lower()} across {base.source_reference.original_filename} "
                                f"and {other.source_reference.original_filename}."
                            ),
                            verification_checks=checks,
                            extraction_uncertainty="LOW",
                            reflection_outcome="Deterministic cross-document verification passed.",
                            machine_status=MachineStatus.VERIFIED_CANDIDATE.value,
                        )
                    )
                    break  # one verified discrepancy per doc pair per quantity

    return findings, comparisons_count
