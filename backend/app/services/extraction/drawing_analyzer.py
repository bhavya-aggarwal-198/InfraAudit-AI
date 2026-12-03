"""Selective engineering drawing rendering, cropping, RapidOCR, and VLM analysis."""

from pathlib import Path
from typing import Any

import pymupdf

from app.schemas.common import BoundingBox
from app.schemas.engineering import ExtractedBlock
from app.services.llm.model_registry import call_vision_model_json

_RAPIDOCR_ENGINE: Any = None


def _get_rapidocr() -> Any:
    global _RAPIDOCR_ENGINE
    if _RAPIDOCR_ENGINE is None:
        from rapidocr import RapidOCR

        _RAPIDOCR_ENGINE = RapidOCR()
    return _RAPIDOCR_ENGINE


def is_drawing_page(page: pymupdf.Page, raw_text: str) -> bool:
    """Detect whether a PDF page is an engineering drawing / CAD sheet."""
    rect = page.rect
    if max(rect.width, rect.height) >= 1000:
        return True
    upper = raw_text.upper()
    if any(kw in upper for kw in ("TYPICAL CROSS SECTION", "DRAWING NO", "N.T.S", "TCS-")):
        return True
    large_imgs = [
        img
        for img in page.get_image_info(xrefs=True)
        if img.get("width", 0) >= 200 and img.get("height", 0) >= 200
    ]
    return len(large_imgs) > 0


def render_page_png(
    page: pymupdf.Page,
    renders_dir: Path,
    sha256_hash: str,
    page_number: int,
    dpi: int = 150,
) -> Path:
    """Render full page to a cached PNG (respecting PDF rotation)."""
    renders_dir.mkdir(parents=True, exist_ok=True)
    out_path = renders_dir / f"{sha256_hash}_p{page_number}.png"
    if not out_path.exists():
        pix = page.get_pixmap(dpi=dpi)
        pix.save(str(out_path))
    return out_path


def extract_drawing_crop_blocks(
    page: pymupdf.Page,
    renders_dir: Path,
    sha256_hash: str,
    page_number: int,
    printed_label: str | None,
    enable_vision_llm: bool = False,
    ollama_base_url: str = "http://127.0.0.1:11434",
) -> list[ExtractedBlock]:
    """Render drawing page and run selective OCR (and optional VLM) on embedded table/diagram images."""
    render_page_png(page, renders_dir, sha256_hash, page_number)

    rect = page.rect
    page_w = float(rect.width)
    page_h = float(rect.height)
    rotation = int(page.rotation or 0)

    large_imgs = [
        img
        for img in page.get_image_info(xrefs=True)
        if img.get("width", 0) >= 300 and img.get("height", 0) >= 300
    ]
    if not large_imgs:
        return []

    # Group adjacent large table/diagram images into a bounded crop region
    # (e.g., rasterized chainage location tables)
    blocks: list[ExtractedBlock] = []
    ocr_engine = _get_rapidocr()

    for idx, img in enumerate(large_imgs[:4], start=1):
        bbox_t = img.get("bbox")
        if not bbox_t:
            continue
        # Pad generously on all sides (especially for 270-deg rotated sheets) so edge columns are not clipped
        x0 = max(0.0, float(bbox_t[0]) - 35.0)
        y0 = max(0.0, float(bbox_t[1]) - 35.0)
        x1 = min(page_w, float(bbox_t[2]) + 35.0)
        y1 = min(page_h, float(bbox_t[3]) + 35.0)
        clip = pymupdf.Rect(x0, y0, x1, y1)

        crop_path = renders_dir / f"{sha256_hash}_p{page_number}_crop_{idx}.png"
        if not crop_path.exists():
            pix = page.get_pixmap(clip=clip, dpi=250)
            pix.save(str(crop_path))
        crop_bytes = crop_path.read_bytes()

        ocr_res = ocr_engine(crop_bytes)
        txts = list(ocr_res.txts or []) if ocr_res is not None else []
        overlay_text = page.get_text("text", clip=clip).strip()

        combined_lines = []
        if txts:
            combined_lines.append("OCR_TABLE: " + " | ".join(t.strip() for t in txts if t.strip()))
        if overlay_text:
            combined_lines.append("OVERLAY_TEXT: " + " | ".join(line.strip() for line in overlay_text.splitlines() if line.strip()))

        if enable_vision_llm:
            vlm_parsed, _, _ = call_vision_model_json(
                base_url=ollama_base_url,
                image_bytes=crop_bytes,
                prompt=(
                    "Extract any chainage intervals (From, To, Length in m) or TCS dimensions "
                    "visible in this engineering drawing crop. Return JSON: {\"rows\": list}"
                ),
            )
            if vlm_parsed:
                combined_lines.append(f"VLM_EXTRACTED: {vlm_parsed}")

        if combined_lines:
            blocks.append(
                ExtractedBlock(
                    text="\n".join(combined_lines),
                    page_number=page_number,
                    printed_page_label=printed_label,
                    bounding_box=BoundingBox(
                        x0=round(x0, 2),
                        y0=round(y0, 2),
                        x1=round(x1, 2),
                        y1=round(y1, 2),
                        page_width=round(page_w, 2),
                        page_height=round(page_h, 2),
                        rotation=rotation,
                    ),
                    block_type="drawing_crop",
                    table_or_drawing_id=f"crop_{idx}",
                    extraction_method="rapidocr_drawing_crop",
                )
            )

    return blocks
