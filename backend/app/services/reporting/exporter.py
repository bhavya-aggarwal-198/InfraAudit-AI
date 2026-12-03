"""Local audit report generation in JSON, CSV, and PDF formats."""

import csv
import io
import json
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from app.core.security import safe_resolve_path
from app.schemas.api import AuditRead, DocumentRead, FindingRead, ProjectRead


def build_audit_report_dict(
    project: ProjectRead,
    audit: AuditRead,
    documents: list[DocumentRead],
    findings: list[FindingRead],
) -> dict:
    """Construct a structured, evidence-backed audit report dictionary."""
    severity_counts: dict[str, int] = {}
    for f in findings:
        severity_counts[f.severity] = severity_counts.get(f.severity, 0) + 1

    return {
        "disclaimer": (
            "Machine-generated engineering review observations for NHAI appraisal support. "
            "InfraAudit AI is not an autonomous approval authority; human engineers retain final decision responsibility."
        ),
        "project": project.model_dump(mode="json"),
        "audit": audit.model_dump(mode="json"),
        "documents_reviewed": [d.model_dump(mode="json") for d in documents],
        "summary": {
            "documents_count": len(documents),
            "facts_compared": audit.facts_compared,
            "findings_count": len(findings),
            "findings_by_severity": severity_counts,
            "checks_performed": audit.pipelines_executed,
            "checks_skipped": audit.pipelines_skipped,
        },
        "findings": [f.model_dump(mode="json") for f in findings],
        "methodology_and_limitations": (
            "Phase 1 deterministic consistency validation: extracts native PDF/tabular text with "
            "bounding-box provenance, normalises chainages (keeping existing/proposed/design separate) "
            "and Pint/Decimal units, matches structures conservatively, and reports verified numerical discrepancies."
        ),
    }


def export_report_to_csv(findings: list[FindingRead]) -> str:
    """Serialize findings to CSV text."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "finding_id",
            "severity",
            "pipeline",
            "entity_id",
            "title",
            "observed_value",
            "comparison_value",
            "difference",
            "units",
            "machine_status",
            "human_review_status",
            "citations",
        ]
    )
    for f in findings:
        citations = "; ".join(
            f"{r.original_filename} p.{r.page_number}" for r in f.supporting_references
        )
        writer.writerow(
            [
                f.id,
                f.severity,
                f.pipeline_name,
                f.engineering_entity_id,
                f.title,
                f.observed_value,
                f.comparison_value or "",
                f.numerical_difference or "",
                f.units or "",
                f.machine_status,
                f.human_review_status.value,
                citations,
            ]
        )
    return buf.getvalue()


def export_report_to_pdf(report_data: dict, output_path: Path) -> Path:
    """Render an NHAI Observation Letter PDF using ReportLab."""
    doc = SimpleDocTemplate(str(output_path), pagesize=A4)
    styles = getSampleStyleSheet()
    story = [
        Paragraph("NHAI Observation Letter — Technical DPR Appraisal", styles["Title"]),
        Spacer(1, 6),
        Paragraph("<b>Notice:</b> Machine-generated, for officer review.", styles["Italic"]),
        Paragraph(report_data["disclaimer"], styles["Italic"]),
        Spacer(1, 12),
        Paragraph(f"<b>Project:</b> {report_data['project']['name']}", styles["Normal"]),
        Paragraph(f"<b>Audit ID:</b> {report_data['audit']['id']}", styles["Normal"]),
        Paragraph(f"<b>Status:</b> {report_data['audit']['status']}", styles["Normal"]),
        Paragraph(
            f"<b>Documents Reviewed:</b> {report_data['summary']['documents_count']} | "
            f"<b>Findings:</b> {report_data['summary']['findings_count']}",
            styles["Normal"],
        ),
        Spacer(1, 10),
        Paragraph(
            "The DPR consultant is requested to reconcile the cited technical schedule and "
            "typical cross-section (TCS) drawing sources for each observation below and submit "
            "a revised document or written clarification.",
            styles["Normal"],
        ),
        Spacer(1, 12),
        Paragraph("Observations for Consultant Reconciliation", styles["Heading2"]),
        Spacer(1, 6),
    ]

    if not report_data["findings"]:
        story.append(Paragraph("No discrepancies detected in the executed checks.", styles["Normal"]))
    else:
        for idx, f in enumerate(report_data["findings"], start=1):
            cites = "; ".join(
                f"{r['original_filename']} (p.{r['page_number']})"
                for r in f["supporting_references"]
            )
            rev_status = f.get("revision_status", "NEW")
            story.append(
                Paragraph(
                    f"<b>{idx}. [{f['severity']}] {f['title']}</b> "
                    f"(Revision: {rev_status} | {f['machine_status']} | Officer Review: {f['human_review_status']})",
                    styles["Normal"],
                )
            )
            story.append(Paragraph(f["description"], styles["Normal"]))
            if f.get("observed_value") or f.get("comparison_value"):
                story.append(
                    Paragraph(
                        f"<i>Values:</i> {f.get('observed_value', 'N/A')} vs "
                        f"{f.get('comparison_value', 'N/A')} {f.get('units') or ''}",
                        styles["Normal"],
                    )
                )
            story.append(Paragraph(f"<i>Citations:</i> {cites}", styles["Normal"]))
            story.append(Spacer(1, 8))

    doc.build(story)
    return output_path


def write_report_artifact(
    outputs_dir: Path,
    audit_id: str,
    fmt: str,
    report_data: dict,
    findings: list[FindingRead],
) -> Path:
    """Write report artifact to outputs_dir safely and return its path."""
    outputs_dir.mkdir(parents=True, exist_ok=True)
    if fmt == "json":
        path = safe_resolve_path(outputs_dir, f"audit_{audit_id}.json")
        path.write_text(json.dumps(report_data, indent=2, ensure_ascii=False), encoding="utf-8")
        return path
    if fmt == "csv":
        path = safe_resolve_path(outputs_dir, f"audit_{audit_id}.csv")
        path.write_text(export_report_to_csv(findings), encoding="utf-8")
        return path
    if fmt == "pdf":
        path = safe_resolve_path(outputs_dir, f"audit_{audit_id}.pdf")
        return export_report_to_pdf(report_data, path)
    if fmt == "xlsx":
        import pandas as pd

        path = safe_resolve_path(outputs_dir, f"audit_{audit_id}.xlsx")
        rows = [
            {
                "Finding ID": f.id,
                "Severity": f.severity,
                "Pipeline": f.pipeline_name,
                "Entity ID": f.engineering_entity_id,
                "Title": f.title,
                "Observed Value": f.observed_value,
                "Comparison Value": f.comparison_value or "",
                "Difference": f.numerical_difference or "",
                "Units": f.units or "",
                "Machine Status": f.machine_status,
                "Human Review Status": f.human_review_status.value,
                "Citations": "; ".join(
                    f"{r.original_filename} p.{r.page_number}" for r in f.supporting_references
                ),
            }
            for f in findings
        ]
        df = pd.DataFrame(rows)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            df.to_excel(writer, sheet_name="Findings", index=False)
        return path
    raise ValueError(f"Unsupported export format '{fmt}'.")
