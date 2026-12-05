"""Selective engineering drawing rendering, cropping, RapidOCR, and VLM analysis."""

import re
from pathlib import Path
from typing import Any

import pymupdf

from app.schemas.common import BoundingBox
from app.schemas.engineering import ExtractedBlock
from app.services.llm.model_registry import call_vision_model_json

_RAPIDOCR_ENGINE: Any = None
_CHAINAGE_TOKEN_RE = re.compile(r"^\d{1,4}\+\d{3}(?:\.\d+)?$")
_INTEGER_TOKEN_RE = re.compile(r"^\d{1,5}$")


def format_location_table_rows(
    boxes: list[Any],
    texts: list[str],
    row_tolerance_px: float = 14.0,
) -> str:
    """Reassemble positioned OCR tokens into From | To | Length rows."""
    positioned: list[tuple[float, float, str]] = []
    for box, text in zip(boxes, texts, strict=False):
        value = " ".join(str(text).split()).strip(" |")
        if not value:
            continue
        points = box.tolist() if hasattr(box, "tolist") else box
        xs = [float(point[0]) for point in points]
        ys = [float(point[1]) for point in points]
        positioned.append(((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, value))

    positioned.sort(key=lambda item: (item[1], item[0]))
    row_groups: list[list[tuple[float, float, str]]] = []
    for token in positioned:
        if not row_groups:
            row_groups.append([token])
            continue
        row_center = sum(item[1] for item in row_groups[-1]) / len(row_groups[-1])
        if abs(token[1] - row_center) <= row_tolerance_px:
            row_groups[-1].append(token)
        else:
            row_groups.append([token])

    extracted: list[str] = []
    seen: set[tuple[str, str, str]] = set()
    for group in row_groups:
        cells = sorted(group, key=lambda item: item[0])
        chain_indices = [i for i, cell in enumerate(cells) if _CHAINAGE_TOKEN_RE.fullmatch(cell[2])]
        for chain_pos, start_index in enumerate(chain_indices[:-1]):
            end_index = chain_indices[chain_pos + 1]
            start = cells[start_index][2]
            end_x, end = cells[end_index][0], cells[end_index][2]
            next_start_x = cells[chain_indices[chain_pos + 2]][0] if chain_pos + 2 < len(chain_indices) else float("inf")
            length_candidates = [
                cell for cell in cells[end_index + 1 :]
                if end_x < cell[0] < next_start_x and _INTEGER_TOKEN_RE.fullmatch(cell[2])
            ]
            if not length_candidates:
                continue
            length = min(length_candidates, key=lambda cell: cell[0])[2]
            key = (start, end, length)
            if key not in seen:
                seen.add(key)
                extracted.append(" | ".join(key))
    return "\n".join(extracted)


def extract_full_page_location_table_block(
    page: pymupdf.Page,
    sha256_hash: str,
    page_number: int,
    printed_label: str | None,
    dpi: int = 350,
) -> ExtractedBlock | None:
    """Use a higher-resolution full-page OCR re-read when an embedded crop clips a location table."""
    pix = page.get_pixmap(dpi=dpi, alpha=False)
    image_bytes = pix.tobytes("png")
    result = _get_rapidocr()(image_bytes)
    texts = list(result.txts) if result is not None and result.txts is not None else []
    boxes = list(result.boxes) if result is not None and result.boxes is not None else []
    rows = format_location_table_rows(boxes, texts)
    if not rows:
        return None

    total_label = next((i for i, text in enumerate(texts) if "TOTAL LENGTH" in str(text).upper()), None)
    if total_label is not None:
        total_box = boxes[total_label].tolist() if hasattr(boxes[total_label], "tolist") else boxes[total_label]
        total_x = max(float(point[0]) for point in total_box)
        total_y = sum(float(point[1]) for point in total_box) / len(total_box)
        possible_totals: list[tuple[float, str]] = []
        for box, text in zip(boxes, texts, strict=False):
            value = str(text).strip()
            if not _INTEGER_TOKEN_RE.fullmatch(value):
                continue
            points = box.tolist() if hasattr(box, "tolist") else box
            xs = [float(point[0]) for point in points]
            ys = [float(point[1]) for point in points]
            center_y = (min(ys) + max(ys)) / 2
            if min(xs) > total_x and abs(center_y - total_y) <= 35:
                possible_totals.append((min(xs), value))
        if possible_totals:
            rows += f"\nTOTAL LENGTH: {min(possible_totals)[1]}"

    vision_text = ""
    vision_rows, _, vision_error = call_vision_model_json(
        base_url="http://127.0.0.1:11434",
        image_bytes=image_bytes,
        prompt=(
            "Read the location table rows visible in this drawing page. Return JSON with "
            "rows as objects containing from, to, and length_m, plus total_length_m if visible. "
            "Do not infer missing digits."
        ),
    )
    if vision_rows is not None:
        vision_text = f"\nVLM_EXTRACTED: {vision_rows}"
    elif vision_error:
        vision_text = f"\nVLM_READ_ERROR: {vision_error}"

    rect = page.rect
    return ExtractedBlock(
        text=f"OCR_TABLE: {rows}{vision_text}",
        page_number=page_number,
        printed_page_label=printed_label,
        bounding_box=BoundingBox(
            x0=0,
            y0=0,
            x1=round(float(rect.width), 2),
            y1=round(float(rect.height), 2),
            page_width=round(float(rect.width), 2),
            page_height=round(float(rect.height), 2),
            rotation=int(page.rotation or 0),
        ),
        block_type="drawing_crop",
        table_or_drawing_id="full_page_location_table",
        extraction_method=f"rapidocr_drawing_full_page_{dpi}dpi",
    )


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
    enable_multi_vlm: bool = False,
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
                model="qwen2.5vl:3b",
            )
            if vlm_parsed:
                combined_lines.append(f"VLM_EXTRACTED: {vlm_parsed}")

            if enable_multi_vlm:
                granite_parsed, _, _ = call_vision_model_json(
                    base_url=ollama_base_url,
                    image_bytes=crop_bytes,
                    prompt=(
                        "Independently verify any table rows or TCS dimensions in this crop. "
                        "Return JSON: {\"rows\": list}"
                    ),
                    model="granite3.2-vision:2b",
                    num_ctx=4096,
                )
                if granite_parsed:
                    combined_lines.append(f"GRANITE_VLM_EXTRACTED: {granite_parsed}")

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
