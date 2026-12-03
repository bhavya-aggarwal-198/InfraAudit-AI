"""Pipeline 3 — Financial BOQ validation using exact Decimal arithmetic."""

import re
from decimal import Decimal, InvalidOperation

from app.schemas.common import MachineStatus, Severity, SourceReference
from app.schemas.engineering import ExtractedBlock, FindingCreate, VerificationCheck

_BOQ_LINE_RE = re.compile(
    r"(?:item|description)\s*[:=]\s*(?P<desc>[^|]+)\|\s*"
    r"(?:qty|quantity)\s*[:=]\s*(?P<qty>[\d,]+(?:\.\d+)?)\s*\|\s*"
    r"(?:rate|unit\s*rate)\s*[:=]\s*(?P<rate>[\d,]+(?:\.\d+)?)\s*\|\s*"
    r"(?:amount|total)\s*[:=]\s*(?P<amount>[\d,]+(?:\.\d+)?)",
    re.IGNORECASE,
)


def _to_dec(val: str) -> Decimal:
    return Decimal(val.replace(",", "").strip())


def run_financial_pipeline(
    project_id: str,
    audit_id: str,
    blocks: list[tuple[str, str, ExtractedBlock]],
    tolerance: Decimal = Decimal("1.00"),
) -> tuple[list[FindingCreate], int]:
    """Validate BOQ Quantity * Rate == Amount and flag potential duplicate BOQ items.

    blocks: list of (document_id, original_filename, ExtractedBlock).
    """
    findings: list[FindingCreate] = []
    seen_items: dict[tuple[str, str], SourceReference] = {}
    checked = 0

    for doc_id, filename, block in blocks:
        m = _BOQ_LINE_RE.search(block.text)
        if not m:
            continue
        checked += 1
        desc = " ".join(m.group("desc").split())
        try:
            qty = _to_dec(m.group("qty"))
            rate = _to_dec(m.group("rate"))
            stated = _to_dec(m.group("amount"))
        except InvalidOperation:
            continue

        expected = (qty * rate).quantize(Decimal("0.01"))
        diff = abs(expected - stated)
        ref = SourceReference(
            document_id=doc_id,
            original_filename=filename,
            page_number=block.page_number,
            printed_page_label=block.printed_page_label,
            table_or_drawing_id=block.table_or_drawing_id,
            bounding_box=block.bounding_box,
            source_text=block.text,
            extraction_method=block.extraction_method,
        )

        if diff > tolerance:
            findings.append(
                FindingCreate(
                    project_id=project_id,
                    audit_id=audit_id,
                    pipeline_name="financial",
                    engineering_entity_id=f"BOQ:{desc[:40]}",
                    title=f"BOQ arithmetic mismatch for '{desc[:60]}'",
                    description=(
                        f"BOQ item '{desc}' in {filename} (p.{block.page_number}) states "
                        f"Qty {qty} × Rate {rate} = {stated}, whereas exact Decimal calculation "
                        f"yields {expected} (difference: {diff})."
                    ),
                    severity=Severity.CRITICAL.value if diff >= Decimal(1000) else Severity.MAJOR.value,
                    rule_id="FIN-BOQ-ARITH-001",
                    observed_value=str(stated),
                    comparison_value=str(expected),
                    expected_value=str(expected),
                    units="INR",
                    numerical_difference=str(diff),
                    supporting_references=[ref],
                    suggested_corrective_action="Recalculate BOQ line item amount and update schedule total.",
                    verification_checks=[
                        VerificationCheck(
                            check_name="decimal_arithmetic_check",
                            passed=True,
                            detail=f"Decimal({qty}) * Decimal({rate}) = {expected} != {stated}",
                        )
                    ],
                    machine_status=MachineStatus.VERIFIED_CANDIDATE.value,
                )
            )

        dup_key = (desc.lower(), str(rate))
        if dup_key in seen_items:
            prev_ref = seen_items[dup_key]
            findings.append(
                FindingCreate(
                    project_id=project_id,
                    audit_id=audit_id,
                    pipeline_name="financial",
                    engineering_entity_id=f"BOQ:{desc[:40]}",
                    title=f"Potential duplicate BOQ item: '{desc[:60]}'",
                    description=(
                        f"BOQ item '{desc}' at rate {rate} appears in both "
                        f"{prev_ref.original_filename} (p.{prev_ref.page_number}) and "
                        f"{filename} (p.{block.page_number}). Verify whether this is a legitimate "
                        f"repeated item across chainages/packages or an unintended duplicate."
                    ),
                    severity=Severity.ADVISORY.value,
                    rule_id="FIN-BOQ-DUP-001",
                    observed_value=str(rate),
                    comparison_value=str(rate),
                    units="INR",
                    numerical_difference="0",
                    supporting_references=[prev_ref, ref],
                    suggested_corrective_action="Confirm if repeated BOQ item corresponds to distinct work packages.",
                    verification_checks=[
                        VerificationCheck(
                            check_name="duplicate_boq_candidate_check",
                            passed=True,
                            detail="Flagged for human verification; repeated items may be legitimate.",
                        )
                    ],
                    machine_status=MachineStatus.NEEDS_REVIEW.value,
                )
            )
        else:
            seen_items[dup_key] = ref

    return findings, checked
