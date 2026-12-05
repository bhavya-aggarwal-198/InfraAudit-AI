"""Pipeline 5 — Completeness verification (abstains unless a checklist is explicitly documented)."""

from app.schemas.common import EntityType, MachineStatus, QuantityType, Severity, VerificationStatus
from app.schemas.engineering import EngineeringFactRead, FindingCreate, VerificationCheck


def run_completeness_pipeline(
    project_id: str,
    audit_id: str,
    facts: list[EngineeringFactRead],
    documented_checklist: dict[EntityType, list[QuantityType]] | None = None,
) -> tuple[list[FindingCreate], int]:
    """Verify required engineering parameters when a checklist is explicitly documented.

    Abstains (returns [], 0) when no checklist is configured/documented so unsupported rules
    never fabricate missing-field findings.
    """
    if not documented_checklist or not facts:
        return [], 0

    by_entity: dict[tuple[str, str], list[EngineeringFactRead]] = {}
    for f in facts:
        by_entity.setdefault((f.document_id, f.entity_id), []).append(f)

    findings: list[FindingCreate] = []
    checks = 0
    for (_, entity_id), efacts in by_entity.items():
        head = efacts[0]
        required_qtypes = documented_checklist.get(head.entity_type, [])
        if not required_qtypes:
            continue
        present = {ef.quantity_type for ef in efacts}
        for req_q in required_qtypes:
            checks += 1
            if req_q not in present:
                findings.append(
                    FindingCreate(
                        project_id=project_id,
                        audit_id=audit_id,
                        pipeline_name="completeness",
                        engineering_entity_id=entity_id,
                        category="completeness",
                        subcategory=req_q.value,
                        component_identity=head.entity_type.value.lower(),
                        chainage_label=head.chainage.raw_text if head.chainage else None,
                        title=f"Missing required {req_q.value.replace('_', ' ')} for {head.entity_name}",
                        description=(
                            f"Documented completeness checklist requires '{req_q.value}' for {head.entity_type.value} "
                            f"'{head.entity_name}' in {head.source_reference.original_filename} "
                            f"(p.{head.source_reference.page_number}), but only {sorted(p.value for p in present)} were extracted."
                        ),
                        severity=Severity.MAJOR.value,
                        rule_id=f"COMPLETENESS-{req_q.value.upper()}",
                        observed_value="MISSING",
                        expected_value=req_q.value,
                        supporting_references=[head.source_reference],
                        suggested_corrective_action=f"Verify and furnish {req_q.value.replace('_', ' ')} for {head.entity_name}.",
                        verification_checks=[
                            VerificationCheck(
                                check_name="documented_checklist_presence",
                                passed=True,
                                detail=f"Checked documented checklist for {head.entity_type.value}: missing {req_q.value}",
                            )
                        ],
                        machine_status=MachineStatus.VERIFIED_CANDIDATE.value,
                        verification_status=VerificationStatus.POTENTIAL_DISCREPANCY.value,
                    )
                )

    return findings, checks
