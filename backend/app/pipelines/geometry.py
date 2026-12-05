"""Pipeline 4 — Deterministic geometric and chainage interval validation."""

from decimal import Decimal

from app.schemas.common import EntityType, MachineStatus, QuantityType, Severity
from app.schemas.engineering import EngineeringFactRead, FindingCreate, VerificationCheck


def _fmt_dec(d: Decimal) -> str:
    s = format(d.normalize(), "f")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s


def run_geometry_pipeline(
    project_id: str,
    audit_id: str,
    facts: list[EngineeringFactRead],
    suspect_document_ids: set[str] | None = None,
    suspect_tables: set[tuple[str, int, str]] | None = None,
) -> tuple[list[FindingCreate], int]:
    """Validate geometric relationships and chainage interval arithmetic.

    Checks:
    1. carriageway_width <= deck_width
    2. span_length <= overall_bridge_length
    3. Road segment chainage arithmetic: (end_m - start_m) == segment_length
    4. Road segment interval overlaps / gaps within a document
    """
    by_entity: dict[tuple[str, str], dict[QuantityType, EngineeringFactRead]] = {}
    segments_by_doc: dict[str, list[tuple[Decimal, Decimal, EngineeringFactRead]]] = {}

    suspect_ids = suspect_document_ids or set()
    for f in facts:
        if (
            (
                (f.document_id, f.source_reference.page_number, f.source_reference.table_or_drawing_id or f.source_reference.extraction_method)
                in (suspect_tables or set())
                if suspect_tables is not None
                else f.document_id in suspect_ids
            )
            and f.entity_type == EntityType.ROAD_SEGMENT
            and "drawing" in f.source_reference.extraction_method
        ):
            continue
        by_entity.setdefault((f.document_id, f.entity_id), {})[f.quantity_type] = f

    findings: list[FindingCreate] = []
    checks_run = 0

    for (doc_id, _), qmap in by_entity.items():
        # 1. Carriageway vs Deck width
        if QuantityType.CARRIAGEWAY_WIDTH in qmap and QuantityType.DECK_WIDTH in qmap:
            cw = qmap[QuantityType.CARRIAGEWAY_WIDTH]
            dw = qmap[QuantityType.DECK_WIDTH]
            cw_text = f"{cw.entity_name} {cw.source_reference.section or ''} {cw.source_reference.source_text}".upper()
            dw_text = f"{dw.entity_name} {dw.source_reference.section or ''} {dw.source_reference.source_text}".upper()
            component_scope_compatible = not (
                "AT-GRADE" in cw_text
                and ("FLYOVER" in dw_text or "FLYOVER DECK" in dw_text)
            )
            if component_scope_compatible:
                checks_run += 1
                if cw.normalised_value > dw.normalised_value:
                    diff = cw.normalised_value - dw.normalised_value
                    findings.append(
                        FindingCreate(
                            project_id=project_id,
                            audit_id=audit_id,
                            pipeline_name="geometry",
                            engineering_entity_id=cw.entity_id,
                            title=f"Carriageway width exceeds deck width for {cw.entity_name}",
                            description=(
                                f"Carriageway width ({cw.normalised_value} m) cannot exceed overall deck width "
                                f"({dw.normalised_value} m) for {cw.entity_name}."
                            ),
                            severity=Severity.CRITICAL.value,
                            rule_id="GEOM-WIDTH-001",
                            observed_value=f"{cw.normalised_value} m",
                            comparison_value=f"{dw.normalised_value} m",
                            units="m",
                            numerical_difference=str(diff),
                            supporting_references=[cw.source_reference, dw.source_reference],
                            suggested_corrective_action="Verify deck cross-section drawing and correct carriageway/deck widths.",
                            verification_checks=[
                                VerificationCheck(
                                    check_name="geometry_width_hierarchy",
                                    passed=True,
                                    detail=f"{cw.normalised_value} m > {dw.normalised_value} m",
                                )
                            ],
                            machine_status=MachineStatus.VERIFIED_CANDIDATE.value,
                        )
                    )

        # 2. Span length vs Overall bridge length
        if QuantityType.SPAN_LENGTH in qmap and QuantityType.OVERALL_BRIDGE_LENGTH in qmap:
            sp = qmap[QuantityType.SPAN_LENGTH]
            ol = qmap[QuantityType.OVERALL_BRIDGE_LENGTH]
            checks_run += 1
            if sp.normalised_value > ol.normalised_value:
                diff = sp.normalised_value - ol.normalised_value
                findings.append(
                    FindingCreate(
                        project_id=project_id,
                        audit_id=audit_id,
                        pipeline_name="geometry",
                        engineering_entity_id=sp.entity_id,
                        title=f"Span length exceeds overall bridge length for {sp.entity_name}",
                        description=(
                            f"Individual span length ({sp.normalised_value} m) exceeds overall bridge length "
                            f"({ol.normalised_value} m) for {sp.entity_name}."
                        ),
                        severity=Severity.CRITICAL.value,
                        rule_id="GEOM-SPAN-001",
                        observed_value=f"{sp.normalised_value} m",
                        comparison_value=f"{ol.normalised_value} m",
                        units="m",
                        numerical_difference=str(diff),
                        supporting_references=[sp.source_reference, ol.source_reference],
                        suggested_corrective_action="Verify span arrangement and total bridge length in GAD.",
                        verification_checks=[
                            VerificationCheck(
                                check_name="geometry_span_hierarchy",
                                passed=True,
                                detail=f"{sp.normalised_value} m > {ol.normalised_value} m",
                            )
                        ],
                        machine_status=MachineStatus.VERIFIED_CANDIDATE.value,
                    )
                )

        # 3. Road segment chainage arithmetic: end_m - start_m == segment_length
        if (
            QuantityType.SEGMENT_START_M in qmap
            and QuantityType.SEGMENT_END_M in qmap
            and QuantityType.SEGMENT_LENGTH in qmap
        ):
            s_fact = qmap[QuantityType.SEGMENT_START_M]
            e_fact = qmap[QuantityType.SEGMENT_END_M]
            l_fact = qmap[QuantityType.SEGMENT_LENGTH]
            checks_run += 1

            expected_len = e_fact.normalised_value - s_fact.normalised_value
            stated_len = l_fact.normalised_value
            diff = abs(stated_len - expected_len)

            if s_fact.entity_type == EntityType.ROAD_SEGMENT:
                segments_by_doc.setdefault(doc_id, []).append(
                    (s_fact.normalised_value, e_fact.normalised_value, l_fact)
                )

            if expected_len <= Decimal(0) or diff > Decimal(1):
                findings.append(
                    FindingCreate(
                        project_id=project_id,
                        audit_id=audit_id,
                        pipeline_name="geometry",
                        engineering_entity_id=l_fact.entity_id,
                        title=f"Chainage arithmetic mismatch for {l_fact.entity_name}",
                        description=(
                            f"In {l_fact.source_reference.original_filename} (p.{l_fact.source_reference.page_number}), "
                            f"{l_fact.entity_name} states length {_fmt_dec(stated_len)} m, whereas exact chainage subtraction "
                            f"({_fmt_dec(e_fact.normalised_value)} m - {_fmt_dec(s_fact.normalised_value)} m) equals {_fmt_dec(expected_len)} m "
                            f"(difference: {_fmt_dec(diff)} m)."
                        ),
                        severity=Severity.CRITICAL.value,
                        rule_id="GEOM-CHAINAGE-001",
                        observed_value=f"{_fmt_dec(stated_len)} m",
                        comparison_value=f"{_fmt_dec(expected_len)} m",
                        expected_value=f"{_fmt_dec(expected_len)} m",
                        units="m",
                        numerical_difference=_fmt_dec(diff),
                        supporting_references=[l_fact.source_reference],
                        suggested_corrective_action=(
                            f"Correct the stated segment length for {l_fact.entity_name} to {expected_len} m "
                            f"or verify the start/end chainage bounds."
                        ),
                        verification_checks=[
                            VerificationCheck(
                                check_name="chainage_interval_arithmetic",
                                passed=True,
                                detail=f"Decimal({e_fact.normalised_value}) - Decimal({s_fact.normalised_value}) = {expected_len} m != {stated_len} m",
                            )
                        ],
                        machine_status=MachineStatus.VERIFIED_CANDIDATE.value,
                    )
                )

    # 4. Check overlaps / gaps within full alignment schedules (skip single-TCS drawing tables for gaps)
    for doc_id, segs in segments_by_doc.items():
        if len(segs) < 2:
            continue
        is_drawing_crop = any("drawing" in s[2].source_reference.extraction_method for s in segs)
        segs_sorted = sorted(segs, key=lambda x: (x[0], x[1]))
        for idx in range(1, len(segs_sorted)):
            _prev_s, prev_e, prev_fact = segs_sorted[idx - 1]
            curr_s, _curr_e, curr_fact = segs_sorted[idx]
            checks_run += 1
            if curr_s < prev_e:
                overlap = prev_e - curr_s
                findings.append(
                    FindingCreate(
                        project_id=project_id,
                        audit_id=audit_id,
                        pipeline_name="geometry",
                        engineering_entity_id=curr_fact.entity_id,
                        title=f"Overlapping chainage interval: {prev_fact.entity_name} and {curr_fact.entity_name}",
                        description=(
                            f"Segments overlap by {_fmt_dec(overlap)} m in {curr_fact.source_reference.original_filename}: "
                            f"previous ends at {_fmt_dec(prev_e)} m, next starts at {_fmt_dec(curr_s)} m."
                        ),
                        severity=Severity.MAJOR.value,
                        rule_id="GEOM-INTERVAL-OVERLAP-001",
                        observed_value=f"{_fmt_dec(curr_s)} m",
                        comparison_value=f"{_fmt_dec(prev_e)} m",
                        units="m",
                        numerical_difference=_fmt_dec(overlap),
                        supporting_references=[prev_fact.source_reference, curr_fact.source_reference],
                        suggested_corrective_action="Reconcile overlapping chainage boundaries in the TCS schedule.",
                        verification_checks=[
                            VerificationCheck(
                                check_name="interval_overlap_check",
                                passed=True,
                                detail=f"{_fmt_dec(curr_s)} m < {_fmt_dec(prev_e)} m (overlap {_fmt_dec(overlap)} m)",
                            )
                        ],
                        machine_status=MachineStatus.VERIFIED_CANDIDATE.value,
                    )
                )
            elif curr_s > prev_e and not is_drawing_crop:
                gap = curr_s - prev_e
                findings.append(
                    FindingCreate(
                        project_id=project_id,
                        audit_id=audit_id,
                        pipeline_name="geometry",
                        engineering_entity_id=curr_fact.entity_id,
                        title=f"Chainage gap between {prev_fact.entity_name} and {curr_fact.entity_name}",
                        description=(
                            f"Unassigned chainage gap of {_fmt_dec(gap)} m in {curr_fact.source_reference.original_filename}: "
                            f"previous ends at {_fmt_dec(prev_e)} m, next starts at {_fmt_dec(curr_s)} m."
                        ),
                        severity=Severity.MAJOR.value,
                        rule_id="GEOM-INTERVAL-GAP-001",
                        observed_value=f"{_fmt_dec(curr_s)} m",
                        comparison_value=f"{_fmt_dec(prev_e)} m",
                        units="m",
                        numerical_difference=_fmt_dec(gap),
                        supporting_references=[prev_fact.source_reference, curr_fact.source_reference],
                        suggested_corrective_action="Assign TCS coverage or clarify structure exclusion for the gap interval.",
                        verification_checks=[
                            VerificationCheck(
                                check_name="interval_gap_check",
                                passed=True,
                                detail=f"{_fmt_dec(curr_s)} m > {_fmt_dec(prev_e)} m (gap {_fmt_dec(gap)} m)",
                            )
                        ],
                        machine_status=MachineStatus.VERIFIED_CANDIDATE.value,
                    )
                )

    return findings, checks_run
