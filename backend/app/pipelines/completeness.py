"""Pipeline 5 — Completeness validation against explicit project checklists."""

from app.schemas.common import EntityType, MachineStatus, QuantityType, Severity, SourceReference
from app.schemas.engineering import EngineeringFactRead, FindingCreate, VerificationCheck


def run_completeness_pipeline(
    project_id: str,
    audit_id: str,
    facts: list[EngineeringFactRead],
) -> tuple[list[FindingCreate], int]:
    """Check that each extracted bridge/flyover has required chainage and length fields."""
    by_entity: dict[tuple[str, str], list[EngineeringFactRead]] = {}
    for f in facts:
        by_entity.setdefault((f.document_id, f.entity_id), []).append(f)

    findings: list[FindingCreate] = []
    checked = 0

    for efacts in by_entity.values():
        rep = efacts[0]
        if rep.entity_type not in {EntityType.BRIDGE, EntityType.FLYOVER}:
            continue
        checked += 1
        present_qtypes = {f.quantity_type for f in efacts}
        missing: list[str] = []
        if QuantityType.CHAINAGE_LOCATION not in present_qtypes and rep.chainage is None:
            missing.append("chainage_location")
        if QuantityType.OVERALL_BRIDGE_LENGTH not in present_qtypes:
            missing.append("overall_bridge_length")

        if missing:
            ref: SourceReference = rep.source_reference
            findings.append(
                FindingCreate(
                    project_id=project_id,
                    audit_id=audit_id,
                    pipeline_name="completeness",
                    engineering_entity_id=rep.entity_id,
                    title=f"Missing required schedule fields for {rep.entity_name}",
                    description=(
                        f"Structure '{rep.entity_name}' in {ref.original_filename} "
                        f"(p.{ref.page_number}{', ' + ref.section if ref.section else ''}) "
                        f"is missing required checklist fields: {', '.join(missing)}."
                    ),
                    severity=Severity.MAJOR.value,
                    rule_id="COMP-STRUCT-001",
                    observed_value="missing: " + ", ".join(missing),
                    comparison_value="required: chainage_location, overall_bridge_length",
                    supporting_references=[ref],
                    suggested_corrective_action="Provide missing structural parameters in the technical schedule.",
                    verification_checks=[
                        VerificationCheck(
                            check_name="checklist_completeness",
                            passed=True,
                            detail=f"Missing fields: {missing}",
                        )
                    ],
                    machine_status=MachineStatus.VERIFIED_CANDIDATE.value,
                )
            )

    return findings, checked
