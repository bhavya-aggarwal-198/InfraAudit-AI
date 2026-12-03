"""Programmatic 5-layout Document Bank, Metamorphic Transforms, and Negative-Class Generators."""

import io
import random
from dataclasses import dataclass

import pymupdf
from PIL import Image, ImageDraw


@dataclass
class SegmentSpec:
    sr: int
    start_m: int
    end_m: int
    length_m: int
    tcs: str
    desc: str


def fmt_ch(metres: int) -> str:
    km = metres // 1000
    m = metres % 1000
    return f"{km}+{m:03d}"


def build_clean_segments(seed: int = 42, count: int = 6, offset_m: int = 10000, tcs_prefix: str = "TCS") -> list[SegmentSpec]:
    rng = random.Random(seed)
    segs: list[SegmentSpec] = []
    cur = offset_m
    for idx in range(1, count + 1):
        length = rng.choice([250, 350, 420, 570, 650])
        tcs = f"{tcs_prefix}-{1 if idx % 2 == 1 else 2}"
        desc = f"Four-Lane Carriageway ({tcs})"
        segs.append(SegmentSpec(idx, cur, cur + length, length, tcs, desc))
        cur += length
    return segs


def render_pdf_from_pages(
    pages_lines: list[list[str]],
    width: float = 842,
    height: float = 595,
    rotation: int = 0,
    fontsize: int = 11,
    line_spacing: int = 20,
) -> bytes:
    doc = pymupdf.open()
    try:
        for lines in pages_lines:
            p = doc.new_page(width=width, height=height)
            y = 50
            for line in lines:
                p.insert_text((45, y), line, fontsize=fontsize)
                y += line_spacing
                if y > height - 40:
                    p = doc.new_page(width=width, height=height)
                    y = 50
            if rotation in {90, 180, 270}:
                p.set_rotation(rotation)
        return doc.tobytes()
    finally:
        doc.close()


def render_layout_1_multiline(segs: list[SegmentSpec], fontsize: int = 11) -> bytes:
    """Layout 1: Vertical multi-line PDF cells (From / To / Length / TCS / Desc)."""
    lines = ["TECHNICAL SCHEDULE", "From", "To"]
    for s in segs:
        lines.extend([str(s.sr), fmt_ch(s.start_m), fmt_ch(s.end_m), str(s.length_m), s.tcs, s.desc])
    return render_pdf_from_pages([lines], fontsize=fontsize)


def render_layout_2_pipe_table(segs: list[SegmentSpec]) -> bytes:
    """Layout 2: Single-line pipe-delimited rows."""
    lines = ["ALIGNMENT SCHEDULE (PIPE FORMAT)"]
    for s in segs:
        lines.append(f"{s.sr} | {fmt_ch(s.start_m)} | {fmt_ch(s.end_m)} | {s.length_m} | {s.tcs} | {s.desc}")
    return render_pdf_from_pages([lines])


def render_layout_3_rotated_drawing(
    tcs_code: str = "TCS-1",
    cw_mm: int = 7000,
    bc_mm: int = 40,
    cbr_pct: int = 10,
    rotation: int = 270,
    extra_blank_page: bool = False,
) -> bytes:
    """Layout 3: Engineering drawing sheet with optional rotation and blank page."""
    pages = [
        [
            f"TYPICAL CROSS SECTION - {tcs_code}",
            "SCALE: N.T.S.",
            f"CARRIAGEWAY {cw_mm} mm | {bc_mm} mm BC | 50 mm DBM | 250 mm REINFORCED WMM | 200 mm GSB",
            f"NOTES: 1) THE EFFECTIVE CBR OF {cbr_pct}% SHALL BE ADOPTED.",
        ]
    ]
    if extra_blank_page:
        pages.insert(0, [""])
    return render_pdf_from_pages(pages, width=1191, height=842, rotation=rotation)


def render_layout_4_split_table(segs: list[SegmentSpec]) -> bytes:
    """Layout 4 (HELD-OUT): Same TCS split across two pages/tables with union total."""
    mid = len(segs) // 2
    total_len = sum(s.length_m for s in segs)
    p1 = ["PART A TABLE", "From", "To"]
    for s in segs[:mid]:
        p1.extend([str(s.sr), fmt_ch(s.start_m), fmt_ch(s.end_m), str(s.length_m), s.tcs, s.desc])
    p2 = ["PART B TABLE", "From", "To"]
    for s in segs[mid:]:
        p2.extend([str(s.sr), fmt_ch(s.start_m), fmt_ch(s.end_m), str(s.length_m), s.tcs, s.desc])
    p2.append(f"TOTAL LENGTH: {total_len}")
    return render_pdf_from_pages([p1, p2])


def render_layout_5_raster_table(segs: list[SegmentSpec], tcs_code: str = "TCS-1") -> bytes:
    """Layout 5 (HELD-OUT): Rasterized PNG table embedded inside a PDF drawing page."""
    img = Image.new("RGB", (900, 420), "white")
    draw = ImageDraw.Draw(img)
    draw.text((20, 15), f"TCS LOCATION: {tcs_code}", fill="black")
    draw.text((20, 45), "Sr. No.   From       To         Length", fill="black")
    y = 75
    for s in segs:
        draw.text((20, y), f"{s.sr}         {fmt_ch(s.start_m)}     {fmt_ch(s.end_m)}     {s.length_m}", fill="black")
        y += 30
    buf = io.BytesIO()
    img.save(buf, format="PNG")

    doc = pymupdf.open()
    try:
        p = doc.new_page(width=1191, height=842)
        p.insert_text((50, 50), f"TYPICAL CROSS SECTION - {tcs_code}", fontsize=14)
        p.insert_image(pymupdf.Rect(60, 120, 960, 540), stream=buf.getvalue())
        return doc.tobytes()
    finally:
        doc.close()


def render_negative_unrelated_pdf() -> bytes:
    """Negative class 1: Unrelated office memo PDF."""
    return render_pdf_from_pages(
        [
            [
                "QUARTERLY OFFICE SUPPLY INVOICE",
                "Department of General Administration",
                "Item: Printer Paper A4 - Quantity 50 reams",
                "Total payable: Rs. 12,500",
                "Approved by Office Manager",
            ]
        ]
    )


def render_negative_blank_pdf() -> bytes:
    """Negative class 2: Blank PDF."""
    return render_pdf_from_pages([[""]])


def render_negative_noisy_scan_pdf(seed: int = 99) -> bytes:
    """Negative class 3: Unreadable noisy scan image PDF."""
    rng = random.Random(seed)
    img = Image.new("RGB", (400, 300), "white")
    px = img.load()
    for x in range(0, 400, 3):
        for y in range(0, 300, 3):
            v = rng.randint(180, 240)
            px[x, y] = (v, v, v)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    doc = pymupdf.open()
    try:
        p = doc.new_page(width=595, height=842)
        p.insert_image(pymupdf.Rect(50, 50, 450, 350), stream=buf.getvalue())
        return doc.tobytes()
    finally:
        doc.close()
