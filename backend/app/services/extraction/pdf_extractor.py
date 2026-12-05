"""PDF text and bounding-box extraction using PyMuPDF (fitz)."""

import re
from dataclasses import dataclass
from pathlib import Path

import pymupdf

from app.core.exceptions import IngestionError
from app.schemas.common import BoundingBox
from app.schemas.engineering import ExtractedBlock
from app.services.extraction.drawing_analyzer import (
    extract_drawing_crop_blocks,
    extract_full_page_location_table_block,
    is_drawing_page,
)
from app.services.extraction.page_cache import PageExtractionCache


@dataclass
class ExtractedPageData:
    page_number: int
    printed_page_label: str | None
    page_type: str
    page_width: float
    page_height: float
    rotation: int
    raw_text: str
    blocks: list[ExtractedBlock]
    extraction_method: str = "pymupdf"


def extract_pdf_pages(
    pdf_path: Path,
    sha256_hash: str,
    max_pages: int = 2000,
    cache: PageExtractionCache | None = None,
    renders_dir: Path | None = None,
    enable_vision_llm: bool = False,
) -> list[ExtractedPageData]:
    """Extract per-page text and line-level bounding boxes from a PDF."""
    try:
        doc = pymupdf.open(str(pdf_path))
    except Exception as exc:
        raise IngestionError(f"Failed to open PDF '{pdf_path.name}': {exc}") from exc

    try:
        if doc.is_encrypted and doc.needs_pass:
            raise IngestionError(f"PDF '{pdf_path.name}' is password-protected or encrypted.")
        if doc.page_count == 0:
            raise IngestionError(f"PDF '{pdf_path.name}' has zero pages.")
        if doc.page_count > max_pages:
            raise IngestionError(
                f"PDF '{pdf_path.name}' has {doc.page_count} pages, exceeding limit {max_pages}."
            )

        pages: list[ExtractedPageData] = []
        for idx in range(doc.page_count):
            page_num = idx + 1
            if cache is not None:
                cached = cache.get(sha256_hash, page_num)
                if cached is not None:
                    pages.append(
                        ExtractedPageData(
                            page_number=cached["page_number"],
                            printed_page_label=cached["printed_page_label"],
                            page_type=cached["page_type"],
                            page_width=cached["page_width"],
                            page_height=cached["page_height"],
                            rotation=cached["rotation"],
                            raw_text=cached["raw_text"],
                            blocks=[ExtractedBlock.model_validate(b) for b in cached["blocks"]],
                            extraction_method=cached.get("extraction_method", "pymupdf"),
                        )
                    )
                    continue

            page = doc[idx]
            rect = page.rect
            page_w = float(rect.width)
            page_h = float(rect.height)
            rotation = int(page.rotation or 0)
            label = page.get_label() or None
            if label is not None and not label.strip():
                label = None

            text_dict = page.get_text("dict")
            blocks: list[ExtractedBlock] = []
            lines_text: list[str] = []

            for block in text_dict.get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    spans = line.get("spans", [])
                    line_str = "".join(s.get("text", "") for s in spans).strip()
                    if not line_str:
                        continue
                    bbox_raw = line.get("bbox", (0.0, 0.0, 0.0, 0.0))
                    bbox = BoundingBox(
                        x0=round(float(bbox_raw[0]), 2),
                        y0=round(float(bbox_raw[1]), 2),
                        x1=round(float(bbox_raw[2]), 2),
                        y1=round(float(bbox_raw[3]), 2),
                        page_width=round(page_w, 2),
                        page_height=round(page_h, 2),
                        rotation=rotation,
                    )
                    blocks.append(
                        ExtractedBlock(
                            text=line_str,
                            page_number=page_num,
                            printed_page_label=label,
                            bounding_box=bbox,
                            block_type="line",
                            extraction_method="pymupdf",
                        )
                    )
                    lines_text.append(line_str)

            raw_text = "\n".join(lines_text)
            drawing = is_drawing_page(page, raw_text)
            if drawing and renders_dir is not None:
                crop_blocks = extract_drawing_crop_blocks(
                    page=page,
                    renders_dir=renders_dir,
                    sha256_hash=sha256_hash,
                    page_number=page_num,
                    printed_label=label,
                    enable_vision_llm=enable_vision_llm,
                )
                if crop_blocks:
                    blocks.extend(crop_blocks)
                    raw_text = raw_text + "\n" + "\n".join(b.text for b in crop_blocks)
                    has_chainage_crop = any(
                        "OCR_TABLE:" in block.text
                        and re.search(r"\d{2,4}\+\d{3}", block.text)
                        for block in crop_blocks
                    )
                    if has_chainage_crop:
                        table_block = extract_full_page_location_table_block(
                            page,
                            sha256_hash,
                            page_num,
                            label,
                        )
                        if table_block is not None:
                            blocks.append(table_block)
                            raw_text += "\n" + table_block.text

            scanned_ocr_applied = False
            if not drawing and len(raw_text.strip()) < 20 and len(page.get_images()) > 0:
                try:
                    from app.services.extraction.drawing_analyzer import _get_rapidocr

                    pix = page.get_pixmap(dpi=220, alpha=False)
                    ocr_res = _get_rapidocr()(pix.tobytes("png"))
                    txts = list(ocr_res.txts) if ocr_res is not None and ocr_res.txts is not None else []
                    boxes = list(ocr_res.boxes) if ocr_res is not None and ocr_res.boxes is not None else []
                    ocr_lines: list[str] = []
                    for oidx, otxt in enumerate(txts):
                        s = " ".join(str(otxt).split())
                        if not s:
                            continue
                        ocr_lines.append(s)
                        bbox = None
                        if oidx < len(boxes):
                            pts = boxes[oidx].tolist() if hasattr(boxes[oidx], "tolist") else boxes[oidx]
                            xs = [float(p[0]) for p in pts]
                            ys = [float(p[1]) for p in pts]
                            bbox = BoundingBox(
                                x0=round(min(xs), 2),
                                y0=round(min(ys), 2),
                                x1=round(max(xs), 2),
                                y1=round(max(ys), 2),
                                page_width=round(page_w, 2),
                                page_height=round(page_h, 2),
                                rotation=rotation,
                            )
                        blocks.append(
                            ExtractedBlock(
                                text=s,
                                page_number=page_num,
                                printed_page_label=label,
                                bounding_box=bbox,
                                block_type="ocr_line",
                                extraction_method="rapidocr_scanned_page",
                            )
                        )
                    if ocr_lines:
                        raw_text = "\n".join(ocr_lines)
                        scanned_ocr_applied = True
                except (ImportError, OSError, RuntimeError, ValueError):
                    pass

            page_type = (
                "DRAWING"
                if drawing
                else ("SCANNED_OCR" if scanned_ocr_applied else ("NATIVE_TEXT" if len(raw_text.strip()) >= 20 else "SCANNED"))
            )

            page_data = ExtractedPageData(
                page_number=page_num,
                printed_page_label=label,
                page_type=page_type,
                page_width=round(page_w, 2),
                page_height=round(page_h, 2),
                rotation=rotation,
                raw_text=raw_text,
                blocks=blocks,
                extraction_method="rapidocr_scanned_page" if scanned_ocr_applied else "pymupdf",
            )
            pages.append(page_data)

            if cache is not None:
                cache.set(
                    sha256_hash,
                    page_num,
                    {
                        "page_number": page_data.page_number,
                        "printed_page_label": page_data.printed_page_label,
                        "page_type": page_data.page_type,
                        "page_width": page_data.page_width,
                        "page_height": page_data.page_height,
                        "rotation": page_data.rotation,
                        "raw_text": page_data.raw_text,
                        "blocks": [b.model_dump() for b in page_data.blocks],
                        "extraction_method": page_data.extraction_method,
                    },
                )

        return pages
    finally:
        doc.close()
