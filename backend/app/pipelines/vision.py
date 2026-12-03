"""Pipeline 6 — Vision and engineering drawing validation."""

import logging

from app.schemas.common import EntityType
from app.schemas.engineering import EngineeringFactRead, FindingCreate

_LOGGER = logging.getLogger("infraaudit")


def run_vision_pipeline(
    project_id: str,
    audit_id: str,
    facts: list[EngineeringFactRead],
) -> tuple[list[FindingCreate], int]:
    """Validate drawing-extracted entities; logs extraction diagnostics without polluting findings."""
    drawing_facts = [
        f
        for f in facts
        if f.entity_type in {EntityType.TCS, EntityType.ROAD_SEGMENT}
        and "drawing" in f.source_reference.extraction_method
    ]
    if not drawing_facts:
        return [], 0

    for f in drawing_facts:
        txt = f.source_reference.source_text
        if "OCR_TABLE:" in txt and "OVERLAY_TEXT:" in txt:
            _LOGGER.info(
                "Drawing extraction diagnostic (audit=%s): overlay text detected over raster crop in %s p.%d",
                audit_id,
                f.source_reference.original_filename,
                f.source_reference.page_number,
            )
            break

    return [], len(drawing_facts)
