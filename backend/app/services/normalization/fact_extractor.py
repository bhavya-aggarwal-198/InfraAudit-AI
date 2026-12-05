"""Deterministic extraction of canonical engineering facts from schedules, drawings, and prose."""

import re
from decimal import Decimal
from uuid import uuid4

from app.core.exceptions import ValidationError
from app.schemas.common import EntityType, QuantityType, SourceReference
from app.schemas.engineering import CanonicalChainage, EngineeringFactCreate, ExtractedBlock
from app.services.normalization.chainage import parse_chainage
from app.services.normalization.units import normalise_quantity

_STRUCTURE_CODE_RE = re.compile(r"\b([A-Z]{2,5}[-_/]?\d{1,4})\b")
_TCS_CODE_RE = re.compile(r"\bTCS-\s*(\d+)(?:\s*\(([A-Z])\)|([A-Z]))?(?!\w)", re.IGNORECASE)


def _norm_tcs_match(m: re.Match[str]) -> str:
    suffix = (m.group(2) or m.group(3) or "").upper()
    return f"TCS-{m.group(1)}{suffix}"
_CHAINAGE_TOKEN_RE = re.compile(r"^\d{1,4}\+\d{3}(?:\.\d+)?$")
_NUMBER_TOKEN_RE = re.compile(r"^\d+(?:\.\d+)?$")

_ENTITY_PATTERNS: list[tuple[EntityType, re.Pattern[str]]] = [
    (
        EntityType.BRIDGE,
        re.compile(
            r"\b((?:major|minor|rob|rub|river)?\s*bridge(?:\s+[A-Za-z0-9_-]+)?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        EntityType.FLYOVER,
        re.compile(r"\b(flyover(?:\s+[A-Za-z0-9_-]+)?)\b", re.IGNORECASE),
    ),
    (
        EntityType.UNDERPASS,
        re.compile(
            r"\b((?:vehicular|pedestrian|cattle)?\s*underpass(?:\s+[A-Za-z0-9_-]+)?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        EntityType.CULVERT,
        re.compile(
            r"\b((?:box|pipe|slab)?\s*culvert(?:\s+[A-Za-z0-9_-]+)?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        EntityType.INTERCHANGE,
        re.compile(r"\b(interchange(?:\s+[A-Za-z0-9_-]+)?)\b", re.IGNORECASE),
    ),
]

# Semantic quantity patterns for prose/bridge schedules
_QUANTITY_PATTERNS: list[tuple[QuantityType, re.Pattern[str]]] = [
    (
        QuantityType.OVERALL_BRIDGE_LENGTH,
        re.compile(
            r"(?:overall\s+(?:bridge\s+)?length|total\s+(?:bridge\s+)?length|bridge\s+length)"
            r"\s*[:=\-]?\s*(\d[\d,]*(?:\.\d+)?)\s*(mm|cm|m|mtrs?|metres?|meters?|km|kms)\b",
            re.IGNORECASE,
        ),
    ),
    (
        QuantityType.SPAN_LENGTH,
        re.compile(
            r"(?:each\s+span\s+length|span\s+length)"
            r"\s*[:=\-]?\s*(\d[\d,]*(?:\.\d+)?)\s*(mm|cm|m|mtrs?|metres?|meters?|km|kms)\b",
            re.IGNORECASE,
        ),
    ),
    (
        QuantityType.EFFECTIVE_LENGTH,
        re.compile(
            r"(?:effective\s+length)"
            r"\s*[:=\-]?\s*(\d[\d,]*(?:\.\d+)?)\s*(mm|cm|m|mtrs?|metres?|meters?|km|kms)\b",
            re.IGNORECASE,
        ),
    ),
    (
        QuantityType.CARRIAGEWAY_WIDTH,
        re.compile(
            r"(?:carriageway\s+width|width\s+of\s+carriageway)"
            r"\s*[:=\-]?\s*(\d[\d,]*(?:\.\d+)?)\s*(mm|cm|m|mtrs?|metres?|meters?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        QuantityType.DECK_WIDTH,
        re.compile(
            r"(?:deck\s+width|overall\s+deck\s+width|overall\s+width)"
            r"\s*[:=\-]?\s*(\d[\d,]*(?:\.\d+)?)\s*(mm|cm|m|mtrs?|metres?|meters?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        QuantityType.LANE_COUNT,
        re.compile(
            r"(?:no\.?\s*of\s*lanes|lanes|lane\s+configuration)\s*[:=\-]?\s*(\d+)\s*(?:-?\s*lanes?)?\b",
            re.IGNORECASE,
        ),
    ),
    (
        QuantityType.DESIGN_SPEED,
        re.compile(
            r"(?:design\s+speed)\s*[:=\-]?\s*(\d[\d,]*(?:\.\d+)?)\s*(km/h|kmph|kph)\b",
            re.IGNORECASE,
        ),
    ),
]

# TCS cross-section layer & parameter patterns
_TCS_PATTERNS: list[tuple[QuantityType, re.Pattern[str], str]] = [
    (QuantityType.BC_THICKNESS, re.compile(r"\b(\d+(?:\.\d+)?)\s*mm\s*BC\b", re.IGNORECASE), "mm"),
    (QuantityType.DBM_THICKNESS, re.compile(r"\b(\d+(?:\.\d+)?)\s*mm\s*DBM\b", re.IGNORECASE), "mm"),
    (
        QuantityType.WMM_THICKNESS,
        re.compile(r"\b(\d+(?:\.\d+)?)\s*mm\s*(?:REINFORCED\s+)?WMM\b", re.IGNORECASE),
        "mm",
    ),
    (QuantityType.GSB_THICKNESS, re.compile(r"\b(\d+(?:\.\d+)?)\s*mm\s*GSB\b", re.IGNORECASE), "mm"),
    (
        QuantityType.SUBGRADE_THICKNESS,
        re.compile(r"\b(\d+(?:\.\d+)?)\s*mm\s*SUBGRADE\b", re.IGNORECASE),
        "mm",
    ),
    (
        QuantityType.EFFECTIVE_CBR_PERCENT,
        re.compile(r"\b(\d+(?:\.\d+)?)\s*%\s*effective\s*CBR\b", re.IGNORECASE),
        "%",
    ),
    (
        QuantityType.EFFECTIVE_CBR_PERCENT,
        re.compile(r"\beffective\s*CBR\s*(?:of\s*)?(\d+(?:\.\d+)?)\s*%", re.IGNORECASE),
        "%",
    ),
    (
        QuantityType.CAMBER_PERCENT,
        re.compile(r"\bCAMBER\s*(\d+(?:\.\d+)?)\s*%", re.IGNORECASE),
        "%",
    ),
    (
        QuantityType.CARRIAGEWAY_WIDTH,
        re.compile(r"\bCARRI?AGEWAY\s+(\d+(?:\.\d+)?)\s*(mm|m)\b", re.IGNORECASE),
        "mm",
    ),
]

_SECTION_RE = re.compile(r"^(?:section|chapter)\s+[\d.]+[:\s-].*", re.IGNORECASE)
_TABLE_RE = re.compile(r"^(table\s+[\d.]+|schedule\s+[A-Za-z0-9.-]+)", re.IGNORECASE)


def _detect_entity(text: str) -> tuple[EntityType, str, str | None] | None:
    # Do not trigger bridge/flyover entity hijacking on TCS schedule descriptions or generic prose
    lower = text.lower()
    if _TCS_CODE_RE.search(text) or "re wall" in lower or "approach" in lower:
        return None
    code_match = _STRUCTURE_CODE_RE.search(text)
    structure_code = code_match.group(1).upper() if code_match else None

    if "flyover" in lower:
        clean_name = " ".join(text.split())
        if clean_name:
            return EntityType.FLYOVER, clean_name[:200], structure_code

    for etype, pattern in _ENTITY_PATTERNS:
        m = pattern.search(text)
        if m:
            raw_name = " ".join(m.group(1).split())
            if raw_name.lower() in {"bridge", "flyover", "culvert", "underpass", "interchange"} and not structure_code:
                return None
            return etype, raw_name, structure_code
    return None


def _make_ref(
    document_id: str,
    original_filename: str,
    block: ExtractedBlock,
    section: str | None = None,
    table_id: str | None = None,
) -> SourceReference:
    return SourceReference(
        document_id=document_id,
        original_filename=original_filename,
        page_number=block.page_number,
        printed_page_label=block.printed_page_label,
        section=block.section or section,
        table_or_drawing_id=block.table_or_drawing_id or table_id,
        bounding_box=block.bounding_box,
        source_text=block.text,
        extraction_method=block.extraction_method,
    )


def _extract_schedule_segments(
    project_id: str,
    document_id: str,
    original_filename: str,
    blocks: list[ExtractedBlock],
) -> list[EngineeringFactCreate]:
    """Extract highway road segments from tabular schedules (vertical cells OR pipe-delimited rows)."""
    facts: list[EngineeringFactCreate] = []
    pipe_row_re = re.compile(
        r"^\s*\d+\s*\|\s*(\d{1,4}\+\d{3}(?:\.\d+)?)\s*\|\s*(\d{1,4}\+\d{3}(?:\.\d+)?)\s*\|\s*(\d+(?:\.\d+)?)\s*\|\s*(TCS-\s*\d+(?:\s*\([A-Z]\)|[A-Z])?)(?:\s*\|\s*(.*))?$",
        re.IGNORECASE,
    )
    prose_interval_re = re.compile(
        r"(?:(?P<tcs>TCS-\s*\d+(?:\s*\([A-Z]\)|[A-Z])?)[^0-9\n]{0,20})?(?:Km|Ch\.?)?\s*(?P<ch1>\d{1,4}\+\d{3}(?:\.\d+)?)\s*(?:to|-|–)\s*(?:Km|Ch\.?)?\s*(?P<ch2>\d{1,4}\+\d{3}(?:\.\d+)?)\s*[,;|]?\s*Length\s*[:=\-]?\s*(?P<len>\d+(?:\.\d+)?)\s*m\b",
        re.IGNORECASE,
    )
    n = len(blocks)
    i = 0
    while i < n:
        txt = blocks[i].text.strip()
        pm = pipe_row_re.match(txt)
        if pm:
            ch1, ch2, stated_len, raw_tcs, desc = pm.group(1), pm.group(2), pm.group(3), pm.group(4), (pm.group(5) or "").strip()
            c_from = parse_chainage(f"Ch. {ch1}")
            c_to = parse_chainage(f"Ch. {ch2}")
            tcs_m = _TCS_CODE_RE.search(raw_tcs)
            tcs_code = _norm_tcs_match(tcs_m) if tcs_m else raw_tcs.upper()
            if c_from and c_to:
                eid = f"seg_{tcs_code}_{ch1}_{ch2}"
                ename = f"Segment {ch1} to {ch2} ({tcs_code})"
                ref = _make_ref(document_id, original_filename, blocks[i], section=desc or None, table_id="TCS_SCHEDULE")
                for qtype, val in (
                    (QuantityType.SEGMENT_START_M, c_from.metres_value),
                    (QuantityType.SEGMENT_END_M, c_to.metres_value),
                    (QuantityType.SEGMENT_LENGTH, Decimal(stated_len)),
                ):
                    facts.append(
                        EngineeringFactCreate(
                            project_id=project_id,
                            document_id=document_id,
                            entity_id=eid,
                            entity_type=EntityType.ROAD_SEGMENT,
                            entity_name=ename,
                            structure_code=tcs_code,
                            chainage=c_from,
                            quantity_type=qtype,
                            original_value=str(val),
                            original_unit="m",
                            normalised_value=val,
                            normalised_unit="m",
                            source_reference=ref,
                        )
                    )
            i += 1
            continue

        # Look for a chainage token followed by another chainage token within next 2 blocks
        if _CHAINAGE_TOKEN_RE.match(txt) and i + 2 < n:
            next1 = blocks[i + 1].text.strip()
            next2 = blocks[i + 2].text.strip()
            if _CHAINAGE_TOKEN_RE.match(next1) and _NUMBER_TOKEN_RE.match(next2):
                c_from = parse_chainage(f"Ch. {txt}")
                c_to = parse_chainage(f"Ch. {next1}")
                stated_len = next2
                tcs_code: str | None = None
                desc: str | None = None
                if i + 3 < n and _TCS_CODE_RE.search(blocks[i + 3].text):
                    tcs_code = _norm_tcs_match(_TCS_CODE_RE.search(blocks[i + 3].text))  # type: ignore[arg-type]
                if i + 4 < n and not _NUMBER_TOKEN_RE.match(blocks[i + 4].text.strip()):
                    desc = blocks[i + 4].text.strip()

                if c_from and c_to:
                    eid = f"seg_{tcs_code or 'UNK'}_{txt}_{next1}"
                    ename = f"Segment {txt} to {next1}" + (f" ({tcs_code})" if tcs_code else "")
                    row_summary = f"From {txt} | To {next1} | Length {stated_len} m | {tcs_code or ''} | {desc or ''}"
                    row_block = ExtractedBlock(
                        text=row_summary,
                        page_number=blocks[i].page_number,
                        printed_page_label=blocks[i].printed_page_label,
                        bounding_box=blocks[i + 2].bounding_box or blocks[i].bounding_box,
                        block_type="schedule_row",
                        table_or_drawing_id="TCS_SCHEDULE",
                        section=desc,
                        extraction_method=blocks[i].extraction_method,
                    )
                    ref = _make_ref(document_id, original_filename, row_block, section=desc, table_id="TCS_SCHEDULE")
                    for qtype, val in (
                        (QuantityType.SEGMENT_START_M, c_from.metres_value),
                        (QuantityType.SEGMENT_END_M, c_to.metres_value),
                        (QuantityType.SEGMENT_LENGTH, Decimal(stated_len)),
                    ):
                        facts.append(
                            EngineeringFactCreate(
                                project_id=project_id,
                                document_id=document_id,
                                entity_id=eid,
                                entity_type=EntityType.ROAD_SEGMENT,
                                entity_name=ename,
                                structure_code=tcs_code,
                                chainage=c_from,
                                quantity_type=qtype,
                                original_value=str(val),
                                original_unit="m",
                                normalised_value=val,
                                normalised_unit="m",
                                source_reference=ref,
                            )
                        )
                    # Extract TCS-level description attributes from schedule row (G1-G3)
                    if tcs_code and desc:
                        facts.append(
                            EngineeringFactCreate(
                                project_id=project_id,
                                document_id=document_id,
                                entity_id=f"tcs_{tcs_code}_schedule_description",
                                entity_type=EntityType.TCS,
                                entity_name=f"{tcs_code} (schedule_description)",
                                structure_code=tcs_code,
                                quantity_type=QuantityType.TCS_DESCRIPTION_TEXT,
                                original_value=desc,
                                original_unit="text",
                                normalised_value=Decimal(0),
                                normalised_unit="text",
                                source_reference=ref,
                            )
                        )
                        facts.extend(
                            _extract_description_attributes(
                                project_id=project_id,
                                document_id=document_id,
                                tcs_code=tcs_code,
                                text=desc,
                                ref=ref,
                                source_kind="schedule_description",
                            )
                        )
                    i += 5 if desc else 4
                    continue

        if "OCR_TABLE" not in txt and "VLM_EXTRACTED" not in txt:
            pim = prose_interval_re.search(txt)
            if pim:
                ch1, ch2, stated_len = pim.group("ch1"), pim.group("ch2"), pim.group("len")
                raw_tcs = pim.group("tcs") or ""
                tcs_m = _TCS_CODE_RE.search(raw_tcs) if raw_tcs else None
                tcs_code = _norm_tcs_match(tcs_m) if tcs_m else None
                c_from = parse_chainage(f"Ch. {ch1}")
                c_to = parse_chainage(f"Ch. {ch2}")
                if c_from and c_to:
                    eid = f"seg_{tcs_code or 'PROSE'}_{ch1}_{ch2}"
                    ename = f"Segment {ch1} to {ch2}" + (f" ({tcs_code})" if tcs_code else "")
                    ref = _make_ref(document_id, original_filename, blocks[i], table_id="PROSE_SCHEDULE")
                    for qtype, val in (
                        (QuantityType.SEGMENT_START_M, c_from.metres_value),
                        (QuantityType.SEGMENT_END_M, c_to.metres_value),
                        (QuantityType.SEGMENT_LENGTH, Decimal(stated_len)),
                    ):
                        facts.append(
                            EngineeringFactCreate(
                                project_id=project_id,
                                document_id=document_id,
                                entity_id=eid,
                                entity_type=EntityType.ROAD_SEGMENT,
                                entity_name=ename,
                                structure_code=tcs_code,
                                chainage=c_from,
                                quantity_type=qtype,
                                original_value=str(val),
                                original_unit="m",
                                normalised_value=val,
                                normalised_unit="m",
                                source_reference=ref,
                            )
                        )
        i += 1
    return facts


def _extract_description_attributes(
    project_id: str,
    document_id: str,
    tcs_code: str,
    text: str,
    ref: SourceReference,
    source_kind: str,
) -> list[EngineeringFactCreate]:
    """Parse title / schedule description attributes (connecting/slip/service road presence & widths)."""
    out: list[EngineeringFactCreate] = []
    clean_text = " ".join(text.split())
    upper = clean_text.upper()
    eid = f"tcs_{tcs_code}_{source_kind}"
    ename = f"{tcs_code} ({source_kind})"

    if "WITHOUT CONNECTING ROAD" in upper:
        out.append(
            EngineeringFactCreate(
                project_id=project_id,
                document_id=document_id,
                entity_id=eid,
                entity_type=EntityType.TCS,
                entity_name=ename,
                structure_code=tcs_code,
                quantity_type=QuantityType.CONNECTING_ROAD_PRESENT,
                original_value="0",
                original_unit="count",
                normalised_value=Decimal(0),
                normalised_unit="count",
                source_reference=ref,
            )
        )
    elif "CONNECTING ROAD" in upper:
        out.append(
            EngineeringFactCreate(
                project_id=project_id,
                document_id=document_id,
                entity_id=eid,
                entity_type=EntityType.TCS,
                entity_name=ename,
                structure_code=tcs_code,
                quantity_type=QuantityType.CONNECTING_ROAD_PRESENT,
                original_value="1",
                original_unit="count",
                normalised_value=Decimal(1),
                normalised_unit="count",
                source_reference=ref,
            )
        )

    for pat, qtype in (
        (re.compile(r"(\d+(?:\.\d+)?)\s*m\.?\s+connecting\s+road", re.IGNORECASE), QuantityType.CONNECTING_ROAD_WIDTH),
        (re.compile(r"(\d+(?:\.\d+)?)\s*m\.?\s+slip\s+road", re.IGNORECASE), QuantityType.SLIP_ROAD_WIDTH),
        (re.compile(r"(\d+(?:\.\d+)?)\s*m\.?\s+service\s+road", re.IGNORECASE), QuantityType.SERVICE_ROAD_WIDTH),
        (re.compile(r"connecting\s+road\s*(?:width)?\s*[:=\-]?\s*(\d+(?:\.\d+)?)\s*m\b", re.IGNORECASE), QuantityType.CONNECTING_ROAD_WIDTH),
        (re.compile(r"slip\s+road\s*(?:width)?\s*[:=\-]?\s*(\d+(?:\.\d+)?)\s*m\b", re.IGNORECASE), QuantityType.SLIP_ROAD_WIDTH),
        (re.compile(r"service\s+road\s*(?:width)?\s*[:=\-]?\s*(\d+(?:\.\d+)?)\s*m\b", re.IGNORECASE), QuantityType.SERVICE_ROAD_WIDTH),
    ):
        m = pat.search(clean_text)
        if m:
            norm_val, norm_unit = normalise_quantity(m.group(1), "m", qtype)
            out.append(
                EngineeringFactCreate(
                    project_id=project_id,
                    document_id=document_id,
                    entity_id=eid,
                    entity_type=EntityType.TCS,
                    entity_name=ename,
                    structure_code=tcs_code,
                    quantity_type=qtype,
                    original_value=m.group(1),
                    original_unit="m",
                    normalised_value=norm_val,
                    normalised_unit=norm_unit,
                    source_reference=ref,
                )
            )
    return out


def _infer_component_scope(block: ExtractedBlock, pblocks: list[ExtractedBlock]) -> str:
    """Infer component scope by closest component label on the page."""
    text_up = block.text.upper()
    if "SERVICE ROAD" in text_up:
        return "service_road"
    if "SLIP ROAD" in text_up:
        return "slip_road"
    if "CONNECTING ROAD" in text_up:
        return "connecting_road"

    if block.bounding_box is None:
        return "main_carriageway"

    rotation = block.bounding_box.rotation % 360
    cross_section_axis = "y" if rotation in {90, 270} else "x"
    block_center = (
        (block.bounding_box.y0 + block.bounding_box.y1) / 2.0
        if cross_section_axis == "y"
        else (block.bounding_box.x0 + block.bounding_box.x1) / 2.0
    )
    best_dist = float("inf")
    best_comp = "main_carriageway"

    for ob in pblocks:
        if ob is block or ob.bounding_box is None:
            continue
        up = ob.text.upper()
        # Ignore drawing title/description lines when determining local cross-section component
        if any(tw in up for tw in ("WITH ", "ON ONE", "ON BOTH", "EMBANKMENT", "4-LANE", "2-LANE")):
            continue
        comp: str | None = None
        if "SERVICE ROAD" in up:
            comp = "service_road"
        elif "SLIP ROAD" in up:
            comp = "slip_road"
        elif "CONNECTING ROAD" in up:
            comp = "connecting_road"
        elif "CARRIAGEWAY" in up or "CARRIGEWAY" in up:
            comp = "main_carriageway"
        if comp is None:
            continue
        label_center = (
            (ob.bounding_box.y0 + ob.bounding_box.y1) / 2.0
            if cross_section_axis == "y"
            else (ob.bounding_box.x0 + ob.bounding_box.x1) / 2.0
        )
        dist = abs(label_center - block_center)
        if dist <= 500 and dist < best_dist:
            best_dist = dist
            best_comp = comp

    return best_comp


def _extract_tcs_drawing_facts(
    project_id: str,
    document_id: str,
    original_filename: str,
    blocks: list[ExtractedBlock],
) -> list[EngineeringFactCreate]:
    """Extract TCS cross-section dimensions, pavement layers, CBR, and drawing location rows."""
    facts: list[EngineeringFactCreate] = []
    by_page: dict[int, list[ExtractedBlock]] = {}
    for b in blocks:
        by_page.setdefault(b.page_number, []).append(b)

    for pblocks in by_page.values():
        page_text = "\n".join(b.text for b in pblocks)
        has_full_page_location_table = any(
            b.table_or_drawing_id == "full_page_location_table" for b in pblocks
        )
        # Skip tabular alignment schedules (which list multiple TCS codes per page, not CAD cross-sections)
        if (
            ("FROM" in page_text.upper() and "TO" in page_text.upper())
            or re.search(r"^\d+\s*\n\d{2,4}\+\d{3}", page_text, re.MULTILINE)
        ) and "TYPICAL CROSS SECTION" not in page_text.upper():
            continue
        tcs_match = _TCS_CODE_RE.search(page_text)
        if not tcs_match:
            continue
        tcs_code = _norm_tcs_match(tcs_match)
        # Distinguish multiple cross-sections on same page (left half vs right half) when bbox exists
        for idx, block in enumerate(pblocks):
            txt = block.text.strip()
            if not txt:
                continue

            side_tag = "GENERAL"
            if block.bounding_box and block.bounding_box.page_width > 0:
                mid_x = block.bounding_box.page_width / 2.0
                if block.bounding_box.y0 < block.bounding_box.page_height * 0.65:
                    side_tag = "LEFT" if block.bounding_box.x0 < mid_x else "RIGHT"

            component = _infer_component_scope(block, pblocks)
            ref = _make_ref(
                document_id,
                original_filename,
                block,
                section=f"{tcs_code} ({component} / {side_tag})",
                table_id=tcs_code,
            )

            # 0. Title-line structured attributes on drawing sheet
            norm_txt_up = " ".join(txt.split()).upper()
            if any(kw in norm_txt_up for kw in ("CONNECTING ROAD", "SLIP ROAD", "SERVICE ROAD")):
                facts.append(
                    EngineeringFactCreate(
                        project_id=project_id,
                        document_id=document_id,
                        entity_id=f"tcs_{tcs_code}_drawing_title",
                        entity_type=EntityType.TCS,
                        entity_name=f"{tcs_code} (drawing_title)",
                        structure_code=tcs_code,
                        quantity_type=QuantityType.TCS_DESCRIPTION_TEXT,
                        original_value=txt,
                        original_unit="text",
                        normalised_value=Decimal(0),
                        normalised_unit="text",
                        source_reference=ref,
                    )
                )
                facts.extend(
                    _extract_description_attributes(
                        project_id=project_id,
                        document_id=document_id,
                        tcs_code=tcs_code,
                        text=txt,
                        ref=ref,
                        source_kind="drawing_title",
                    )
                )

            # 1. Explicit layer/CBR/camber patterns
            for qtype, pat, unit in _TCS_PATTERNS:
                for m in pat.finditer(txt):
                    raw_val = m.group(1)
                    try:
                        norm_val, norm_unit = normalise_quantity(raw_val, unit, qtype)
                    except ValidationError:
                        continue
                    if norm_val <= Decimal(0):
                        continue
                    facts.append(
                        EngineeringFactCreate(
                            project_id=project_id,
                            document_id=document_id,
                            entity_id=f"tcs_{tcs_code}_{component}_{side_tag}",
                            entity_type=EntityType.TCS,
                            entity_name=f"{tcs_code} ({component})",
                            structure_code=tcs_code,
                            quantity_type=qtype,
                            original_value=raw_val,
                            original_unit=unit,
                            normalised_value=norm_val,
                            normalised_unit=norm_unit,
                            source_reference=ref,
                        )
                    )

            # 2. Bare CAD numeric dimensions associated by spatial proximity
            if _NUMBER_TOKEN_RE.match(txt) and block.bounding_box is not None:
                val_num = Decimal(txt)
                bx, by = block.bounding_box.x0, block.bounding_box.y0
                nearby_labels: list[str] = []
                for ob in pblocks:
                    if ob is block or ob.bounding_box is None:
                        continue
                    dx = abs(ob.bounding_box.x0 - bx)
                    dy = abs(ob.bounding_box.y0 - by)
                    if dx <= 160 and dy <= 110:
                        nearby_labels.append(ob.text.upper())
                nearby_ctx = " ".join(nearby_labels)

                inferred_qtype: QuantityType | None = None
                if val_num >= Decimal(3500) and val_num <= Decimal(20000) and (
                    "CARRIAGEWAY" in nearby_ctx or "CARRIGEWAY" in nearby_ctx
                ):
                    inferred_qtype = QuantityType.CARRIAGEWAY_WIDTH
                elif val_num >= Decimal(3500) and val_num <= Decimal(20000) and "CONNECTING ROAD" in nearby_ctx:
                    inferred_qtype = QuantityType.CONNECTING_ROAD_WIDTH
                elif val_num >= Decimal(3500) and val_num <= Decimal(20000) and "SLIP ROAD" in nearby_ctx:
                    inferred_qtype = QuantityType.SLIP_ROAD_WIDTH
                elif val_num >= Decimal(3500) and val_num <= Decimal(20000) and "SERVICE ROAD" in nearby_ctx:
                    inferred_qtype = QuantityType.SERVICE_ROAD_WIDTH
                elif "PAVED" in nearby_ctx:
                    inferred_qtype = QuantityType.PAVED_SHOULDER_WIDTH
                elif "MEDIAN" in nearby_ctx:
                    inferred_qtype = QuantityType.MEDIAN_WIDTH

                if inferred_qtype is not None:
                    norm_val, norm_unit = normalise_quantity(txt, "mm", inferred_qtype)
                    facts.append(
                        EngineeringFactCreate(
                            project_id=project_id,
                            document_id=document_id,
                            entity_id=f"tcs_{tcs_code}_{component}_{side_tag}",
                            entity_type=EntityType.TCS,
                            entity_name=f"{tcs_code} ({component})",
                            structure_code=tcs_code,
                            quantity_type=inferred_qtype,
                            original_value=txt,
                            original_unit="mm",
                            normalised_value=norm_val,
                            normalised_unit=norm_unit,
                            source_reference=ref,
                        )
                    )
                    if inferred_qtype == QuantityType.CONNECTING_ROAD_WIDTH:
                        facts.append(
                            EngineeringFactCreate(
                                project_id=project_id,
                                document_id=document_id,
                                entity_id=f"tcs_{tcs_code}_drawing_dim",
                                entity_type=EntityType.TCS,
                                entity_name=f"{tcs_code} (drawing_dimension)",
                                structure_code=tcs_code,
                                quantity_type=QuantityType.CONNECTING_ROAD_PRESENT,
                                original_value="1",
                                original_unit="count",
                                normalised_value=Decimal(1),
                                normalised_unit="count",
                                source_reference=ref,
                            )
                        )

            # 3. Drawing OCR_TABLE chainage location entries (all rows in crop)
            if (
                block.block_type == "drawing_crop"
                and "OCR_TABLE:" in txt
                and not (
                    has_full_page_location_table
                    and (block.table_or_drawing_id or "").startswith("crop_")
                )
            ):
                ocr_part = txt.split("OCR_TABLE:", 1)[1].split("OVERLAY_TEXT:", 1)[0]
                for pair_m in re.finditer(
                    r"(\d{2,4}\+\d{3})\s*\|\s*(\d{2,4}\+\d{3})\s*\|\s*(\d{1,5})\b",
                    ocr_part,
                ):
                    c_from = parse_chainage(f"Ch. {pair_m.group(1)}")
                    c_to = parse_chainage(f"Ch. {pair_m.group(2)}")
                    stated_len = Decimal(pair_m.group(3))
                    if c_from and c_to:
                        eid = f"seg_{tcs_code}_{pair_m.group(1)}_{pair_m.group(2)}"
                        ename = f"Segment {pair_m.group(1)} to {pair_m.group(2)} ({tcs_code})"
                        for qtype, val in (
                            (QuantityType.SEGMENT_START_M, c_from.metres_value),
                            (QuantityType.SEGMENT_END_M, c_to.metres_value),
                            (QuantityType.SEGMENT_LENGTH, stated_len),
                        ):
                            facts.append(
                                EngineeringFactCreate(
                                    project_id=project_id,
                                    document_id=document_id,
                                    entity_id=eid,
                                    entity_type=EntityType.ROAD_SEGMENT,
                                    entity_name=ename,
                                    structure_code=tcs_code,
                                    chainage=c_from,
                                    quantity_type=qtype,
                                    original_value=str(val),
                                    original_unit="m",
                                    normalised_value=val,
                                    normalised_unit="m",
                                    source_reference=ref,
                                )
                            )

    return facts


def extract_facts_from_blocks(
    project_id: str,
    document_id: str,
    original_filename: str,
    blocks: list[ExtractedBlock],
) -> list[EngineeringFactCreate]:
    """Extract structured, provenance-backed EngineeringFacts from page blocks."""
    facts: list[EngineeringFactCreate] = []

    # 1. Extract tabular highway schedule segments
    facts.extend(_extract_schedule_segments(project_id, document_id, original_filename, blocks))

    # 2. Extract TCS cross-section drawing specs & location tables
    facts.extend(_extract_tcs_drawing_facts(project_id, document_id, original_filename, blocks))

    # 3. Extract bridge/culvert/flyover/underpass prose & schedule facts
    current_section: str | None = None
    current_table: str | None = None
    active_entity: tuple[EntityType, str, str | None] | None = None
    active_chainage: CanonicalChainage | None = None
    active_entity_id: str | None = None

    for block in blocks:
        text = block.text.strip()
        if not text:
            continue

        if _SECTION_RE.match(text):
            current_section = text[:200]
        table_m = _TABLE_RE.match(text)
        if table_m:
            current_table = table_m.group(1)

        detected_entity = _detect_entity(text)
        detected_chainage = parse_chainage(text, context_text=text)

        if detected_entity is not None:
            active_entity = detected_entity
            active_entity_id = f"ent_{uuid4().hex[:12]}"
            active_chainage = detected_chainage
        elif detected_chainage is not None and active_entity is not None:
            active_chainage = detected_chainage

        if active_entity is None:
            continue

        etype, ename, scode = active_entity
        eid = active_entity_id or f"ent_{uuid4().hex[:12]}"
        source_ref = _make_ref(document_id, original_filename, block, current_section, current_table)

        if detected_chainage is not None:
            facts.append(
                EngineeringFactCreate(
                    project_id=project_id,
                    document_id=document_id,
                    entity_id=eid,
                    entity_type=etype,
                    entity_name=ename,
                    structure_code=scode,
                    chainage=detected_chainage,
                    quantity_type=QuantityType.CHAINAGE_LOCATION,
                    original_value=detected_chainage.raw_text,
                    original_unit="km",
                    normalised_value=detected_chainage.metres_value,
                    normalised_unit="m",
                    source_reference=source_ref,
                )
            )

        for qtype, qpattern in _QUANTITY_PATTERNS:
            for qmatch in qpattern.finditer(text):
                raw_val = qmatch.group(1)
                raw_unit = qmatch.group(2) if qmatch.lastindex and qmatch.lastindex >= 2 else "count"
                try:
                    norm_val, norm_unit = normalise_quantity(raw_val, raw_unit, qtype)
                except ValidationError:
                    continue

                facts.append(
                    EngineeringFactCreate(
                        project_id=project_id,
                        document_id=document_id,
                        entity_id=eid,
                        entity_type=etype,
                        entity_name=ename,
                        structure_code=scode,
                        chainage=active_chainage,
                        quantity_type=qtype,
                        original_value=raw_val,
                        original_unit=raw_unit,
                        normalised_value=norm_val,
                        normalised_unit=norm_unit,
                        source_reference=source_ref,
                    )
                )

    return facts
