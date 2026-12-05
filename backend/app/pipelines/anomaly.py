"""Pipeline 7 — Statistical anomaly detection using Median Absolute Deviation (MAD)."""

from statistics import median

from app.schemas.common import MachineStatus, QuantityType, Severity
from app.schemas.engineering import EngineeringFactRead, FindingCreate, VerificationCheck


def run_anomaly_pipeline(
    project_id: str,
    audit_id: str,
    facts: list[EngineeringFactRead],
    min_samples: int = 5,
    z_threshold: float = 3.5,
) -> tuple[list[FindingCreate], int]:
    """Flag statistical outliers as investigation candidates (never confirmed violations)."""
    prohibited_outlier_types = {
        QuantityType.MEDIAN_WIDTH,
        QuantityType.PAVED_SHOULDER_WIDTH,
        QuantityType.EARTHEN_SHOULDER_WIDTH,
    }
    groups: dict[tuple[str, QuantityType], list[EngineeringFactRead]] = {}
    for f in facts:
        if f.quantity_type in prohibited_outlier_types:
            continue
        if f.quantity_type == QuantityType.CHAINAGE_LOCATION:
            continue
        groups.setdefault((f.entity_type.value, f.quantity_type), []).append(f)

    findings: list[FindingCreate] = []
    checked = 0

    for (etype, qtype), gfacts in groups.items():
        if len(gfacts) < min_samples:
            continue
        values = [float(f.normalised_value) for f in gfacts]
        med = median(values)
        abs_devs = [abs(v - med) for v in values]
        mad = median(abs_devs)
        if mad == 0:
            continue
        checked += len(gfacts)

        for fact, val in zip(gfacts, values):
            mod_z = 0.6745 * abs(val - med) / mad
            if mod_z > z_threshold:
                findings.append(
                    FindingCreate(
                        project_id=project_id,
                        audit_id=audit_id,
                        pipeline_name="anomaly",
                        engineering_entity_id=fact.entity_id,
                        title=f"Statistical outlier candidate: {fact.entity_name} ({qtype.value})",
                        description=(
                            f"Value {fact.normalised_value} {fact.normalised_unit} for {fact.entity_name} "
                            f"deviates significantly from peer {etype} median ({med:.2f} {fact.normalised_unit}, "
                            f"MAD modified Z={mod_z:.2f}). Investigation candidate only."
                        ),
                        severity=Severity.ADVISORY.value,
                        rule_id="ANOM-MAD-001",
                        observed_value=f"{fact.normalised_value} {fact.normalised_unit}",
                        comparison_value=f"median {med:.2f} {fact.normalised_unit}",
                        units=fact.normalised_unit,
                        supporting_references=[fact.source_reference],
                        suggested_corrective_action="Review whether this structure's scale justifies the outlier value.",
                        verification_checks=[
                            VerificationCheck(
                                check_name="mad_outlier_check",
                                passed=True,
                                detail=(
                                    f"MAD modified Z method: n={len(gfacts)}, median={med:.2f}, "
                                    f"MAD={mad:.2f}, mod_z={mod_z:.2f}, threshold={z_threshold:.1f}"
                                ),
                            )
                        ],
                        machine_status=MachineStatus.NEEDS_REVIEW.value,
                    )
                )

    return findings, checked
