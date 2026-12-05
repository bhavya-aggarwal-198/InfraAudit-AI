"""Universal document intelligence: auto-classification, capability registry, and selective Docling/OCR extraction."""

import re
from pathlib import Path
from typing import Any

from app.schemas.common import DocumentCategory
from app.schemas.engineering import EngineeringFactRead, ExtractedBlock
from app.services.extraction.pdf_extractor import ExtractedPageData

_DRAWING_NO_RE = re.compile(r"\b(?:DRG|DRAWING|DWG|GAD)\s*(?:NO\.?|#|:)?\s*([A-Z0-9\-/]{3,24})", re.IGNORECASE)
_REVISION_RE = re.compile(r"\b(?:REV(?:ISION)?\.?\s*[:\-]?\s*([A-Z]?\d+)|R[0-9]{1,2})\b", re.IGNORECASE)
_STANDARD_REF_RE = re.compile(
    r"\b(?:IRC\s*[:\-]?\s*(?:SP\s*[:\-]?\s*)?\d+(?:[-–]\d{4})?|MoRTH(?:\s+5th|\s+Rev)?|IS\s*[:\-]?\s*\d{3,5})\b",
    re.IGNORECASE,
)

# Document capability matrix mapping detected types to applicable pipelines
CAPABILITY_MATRIX: dict[str, dict[str, Any]] = {
    DocumentCategory.TECHNICAL_SCHEDULE.value: {
        "applicable": ["consistency", "geometry", "compliance", "anomaly", "completeness"],
        "unsupported": ["vision"],
    },
    DocumentCategory.TYPICAL_CROSS_SECTION.value: {
        "applicable": ["consistency", "geometry", "vision", "compliance", "anomaly"],
        "unsupported": ["financial"],
    },
    DocumentCategory.DRAWING.value: {
        "applicable": ["consistency", "geometry", "vision", "compliance", "anomaly"],
        "unsupported": ["financial"],
    },
    DocumentCategory.ALIGNMENT_DRAWING.value: {
        "applicable": ["consistency", "geometry", "vision"],
        "unsupported": ["financial"],
    },
    DocumentCategory.BRIDGE_GAD.value: {
        "applicable": ["consistency", "geometry", "vision", "compliance"],
        "unsupported": ["financial"],
    },
    DocumentCategory.PAVEMENT_DESIGN.value: {
        "applicable": ["consistency", "compliance", "anomaly"],
        "unsupported": ["financial"],
    },
    DocumentCategory.DRAINAGE.value: {
        "applicable": ["consistency", "geometry", "compliance"],
        "unsupported": ["financial"],
    },
    DocumentCategory.BOQ.value: {
        "applicable": ["financial", "consistency", "compliance", "anomaly"],
        "unsupported": ["vision", "geometry"],
    },
    DocumentCategory.DPR_CHAPTER.value: {
        "applicable": ["consistency", "geometry", "compliance", "completeness", "anomaly"],
        "unsupported": [],
    },
    DocumentCategory.MATERIAL_SPEC.value: {
        "applicable": ["compliance", "consistency"],
        "unsupported": ["financial", "geometry", "vision"],
    },
    DocumentCategory.CONTRACT_DOC.value: {
        "applicable": ["compliance", "completeness"],
        "unsupported": ["vision", "geometry"],
    },
    DocumentCategory.INSPECTION_REPORT.value: {
        "applicable": ["consistency", "anomaly", "compliance"],
        "unsupported": ["financial"],
    },
    DocumentCategory.REVISION_ADDENDUM.value: {
        "applicable": ["consistency", "geometry", "financial", "compliance"],
        "unsupported": [],
    },
    DocumentCategory.STANDARD.value: {
        "applicable": ["compliance"],
        "unsupported": ["financial", "vision"],
    },
    DocumentCategory.UNCLASSIFIED.value: {
        "applicable": [],
        "unsupported": ["consistency", "geometry", "financial", "completeness", "compliance", "vision", "anomaly"],
    },
}


def detect_document_language(text: str) -> str:
    """Detect script/language lightly without external API calls."""
    if not text.strip():
        return "unknown"
    devanagari = sum(1 for ch in text if "\u0900" <= ch <= "\u097f")
    latin = sum(1 for ch in text if ("a" <= ch.lower() <= "z"))
    if devanagari > 20 and latin > 20:
        return "mixed(en+hi)"
    if devanagari > 20:
        return "hi"
    if latin >= 10:
        return "en"
    return "unknown"


def extract_image_file_with_ocr(file_path: Path) -> list[ExtractedPageData]:
    """Run RapidOCR selectively on uploaded PNG/JPG/TIFF engineering images."""
    methods_ok: list[str] = []
    methods_failed: list[str] = []
    raw_bytes = file_path.read_bytes()
    blocks: list[ExtractedBlock] = []
    raw_text = ""

    try:
        import io

        from PIL import Image

        with Image.open(io.BytesIO(raw_bytes)) as im:
            width, height = float(im.width), float(im.height)
    except (ImportError, OSError, ValueError):
        width, height = 0.0, 0.0

    try:
        from rapidocr import RapidOCR

        ocr = RapidOCR()
        res = ocr(raw_bytes)
        txts = list(res.txts) if res is not None and res.txts is not None else []
        boxes = list(res.boxes) if res is not None and res.boxes is not None else []
        from app.schemas.common import BoundingBox

        lines: list[str] = []
        for idx, txt in enumerate(txts):
            s = " ".join(str(txt).split())
            if not s:
                continue
            bbox = None
            if idx < len(boxes):
                pts = boxes[idx].tolist() if hasattr(boxes[idx], "tolist") else boxes[idx]
                xs = [float(p[0]) for p in pts]
                ys = [float(p[1]) for p in pts]
                bbox = BoundingBox(
                    x0=round(min(xs), 2),
                    y0=round(min(ys), 2),
                    x1=round(max(xs), 2),
                    y1=round(max(ys), 2),
                    page_width=round(width, 2),
                    page_height=round(height, 2),
                )
            lines.append(s)
            blocks.append(
                ExtractedBlock(
                    text=s,
                    page_number=1,
                    bounding_box=bbox,
                    block_type="ocr_line",
                    extraction_method="rapidocr_image",
                )
            )
        raw_text = "\n".join(lines)
        methods_ok.append("rapidocr_image")
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        methods_failed.append(f"rapidocr_image:{exc}")

    return [
        ExtractedPageData(
            page_number=1,
            printed_page_label=None,
            page_type="DRAWING" if len(raw_text) >= 10 else "SCANNED",
            page_width=width,
            page_height=height,
            rotation=0,
            raw_text=raw_text,
            blocks=blocks,
            extraction_method=methods_ok[0] if methods_ok else "image_ocr_failed",
        )
    ]


def extract_docling_tables_selectively(pdf_path: Path, artifacts_dir: Path | None = None) -> list[ExtractedBlock]:
    """Use Docling selectively on complex PDFs to recover markdown tables & section headings."""
    try:
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import PdfPipelineOptions
        from docling.document_converter import DocumentConverter, PdfFormatOption

        opts = PdfPipelineOptions(
            do_ocr=False,
            artifacts_path=str(artifacts_dir) if artifacts_dir and artifacts_dir.exists() else None,
        )
        converter = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})
        res = converter.convert(str(pdf_path))
        md = res.document.export_to_markdown()
        blocks: list[ExtractedBlock] = []
        for idx, line in enumerate(md.splitlines()):
            clean = line.strip()
            if not clean or clean.startswith("|---"):
                continue
            if clean.startswith(("|", "#")):
                blocks.append(
                    ExtractedBlock(
                        text=clean,
                        page_number=1,
                        block_type="docling_table_row" if clean.startswith("|") else "docling_heading",
                        extraction_method="docling_layout",
                        table_or_drawing_id=f"docling_line_{idx + 1}",
                    )
                )
        return blocks
    except (ImportError, OSError, RuntimeError, ValueError):
        return []


def classify_and_assess_document(
    pages: list[ExtractedPageData],
    facts: list[EngineeringFactRead] | list[Any],
    requested_category: DocumentCategory,
    filename: str,
) -> dict[str, Any]:
    """Auto-detect document type, language, structural cues, and applicable check capabilities."""
    full_text = "\n".join(p.raw_text for p in pages)
    up = full_text.upper()

    drawing_nos = sorted({m.group(1) for m in _DRAWING_NO_RE.finditer(full_text)})[:10]
    revisions = sorted({m.group(0).strip() for m in _REVISION_RE.finditer(full_text)})[:10]
    std_refs = sorted({m.group(0).strip() for m in _STANDARD_REF_RE.finditer(full_text)})[:15]
    methods_succeeded = sorted({p.extraction_method for p in pages if p.extraction_method})

    score_map: dict[str, int] = {
        DocumentCategory.TYPICAL_CROSS_SECTION.value: sum(
            kw in up for kw in ("TYPICAL CROSS SECTION", "TCS-", "CARRIAGEWAY", "SERVICE ROAD", "PAVED SHOULDER")
        ),
        DocumentCategory.TECHNICAL_SCHEDULE.value: sum(
            kw in up for kw in ("TECHNICAL SCHEDULE", "SCHEDULE - B", "SCHEDULE B", "CHAINAGE", "SPAN", "BRIDGE")
        ),
        DocumentCategory.BOQ.value: sum(
            kw in up for kw in ("BILL OF QUANTITIES", "BOQ", "RATE", "AMOUNT", "QTY", "INR")
        ),
        DocumentCategory.BRIDGE_GAD.value: sum(
            kw in up for kw in ("GENERAL ARRANGEMENT", "ABUTMENT", "PIER", "SUPERSTRUCTURE", "DECK WIDTH", "GAD")
        ),
        DocumentCategory.PAVEMENT_DESIGN.value: sum(
            kw in up for kw in ("CBR", "MSA", "DBM", "GSB", "WMM", "BITUMINOUS CONCRETE", "PAVEMENT")
        ),
        DocumentCategory.DRAINAGE.value: sum(
            kw in up for kw in ("DRAIN", "CULVERT", "HUME PIPE", "VENTWAY", "CATCHPIT")
        ),
        DocumentCategory.DRAWING.value: (
            sum(kw in up for kw in ("N.T.S", "DRAWING", "PLAN AND PROFILE", "CHAINAGE"))
            + sum(1 for p in pages if p.page_type == "DRAWING")
        ),
        DocumentCategory.MATERIAL_SPEC.value: sum(
            kw in up for kw in ("SPECIFICATION", "GRADE", "AGGREGATE", "BITUMEN", "CEMENT")
        ),
        DocumentCategory.DPR_CHAPTER.value: sum(
            kw in up for kw in ("DETAILED PROJECT REPORT", "CHAPTER", "SALIENT FEATURES", "PROJECT HIGHWAY")
        ),
    }

    best_cat, best_score = max(score_map.items(), key=lambda kv: kv[1])
    non_highway_irrelevant = any(
        kw in up for kw in ("RECIPE", "CAKE", "UNRELATED SOFTWARE TEST", "MARKETING BROCHURE")
    )
    if non_highway_irrelevant or (best_score == 0 and len(facts) == 0 and len(full_text.strip()) > 0):
        detected_cat = DocumentCategory.UNCLASSIFIED.value
        uncertainty = "HIGH"
    elif best_score >= 2:
        detected_cat = best_cat
        uncertainty = "LOW"
    elif requested_category != DocumentCategory.OTHER:
        detected_cat = requested_category.value
        uncertainty = "MEDIUM"
    else:
        detected_cat = DocumentCategory.UNCLASSIFIED.value
        uncertainty = "HIGH"

    cap = CAPABILITY_MATRIX.get(detected_cat, CAPABILITY_MATRIX[DocumentCategory.UNCLASSIFIED.value])
    language = detect_document_language(full_text)
    tcs_ids = sorted({getattr(f, "structure_code", None) for f in facts if getattr(f, "structure_code", None)})
    units_found = sorted({getattr(f, "original_unit", None) for f in facts if getattr(f, "original_unit", None)})
    rotations = sorted({p.rotation for p in pages if p.rotation != 0})
    scanned_empty = sum(1 for p in pages if p.page_type == "SCANNED" and len(p.raw_text.strip()) < 20)

    if detected_cat == DocumentCategory.UNCLASSIFIED.value or len(facts) == 0:
        has_boq = "AMOUNT" in up and ("QTY" in up or "RATE" in up)
        support_level = (
            "SUPPORTED"
            if (detected_cat == DocumentCategory.BOQ.value or has_boq)
            else "UNSUPPORTED"
        )
    elif scanned_empty > 0:
        support_level = "PARTIAL"
    else:
        support_level = "SUPPORTED"

    return {
        "filename": filename,
        "requested_category": requested_category.value,
        "detected_category": detected_cat,
        "classification_uncertainty": uncertainty,
        "language": language,
        "pages_total": len(pages),
        "rotations_fixed": rotations,
        "drawing_numbers": drawing_nos,
        "revisions_detected": revisions,
        "standard_references": std_refs,
        "tcs_or_entity_ids": tcs_ids,
        "units_discovered": units_found,
        "facts_extracted": len(facts),
        "extraction_methods_succeeded": methods_succeeded,
        "applicable_pipelines": cap["applicable"],
        "unsupported_pipelines": cap["unsupported"],
        "support_level": support_level,
    }
