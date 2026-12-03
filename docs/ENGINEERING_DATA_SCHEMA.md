# InfraAudit AI — Canonical Engineering Data Schema

Defined in `backend/app/schemas/common.py` and `backend/app/schemas/engineering.py`.

- **Entities (`EntityType`):** `HIGHWAY_PROJECT`, `ROAD_SEGMENT`, `TCS`, `BRIDGE`, `CULVERT`, `FLYOVER`, `UNDERPASS`, `INTERCHANGE`, `CARRIAGEWAY`, `PAVEMENT_LAYER`, `MEDIAN`, `SHOULDER`, `EMBANKMENT`, `BOQ_ITEM`, `SCHEDULE_ENTRY`.
- **Quantities (`QuantityType`):** `OVERALL_BRIDGE_LENGTH`, `SPAN_LENGTH`, `EFFECTIVE_LENGTH`, `DECK_WIDTH`, `CARRIAGEWAY_WIDTH`, `MEDIAN_WIDTH`, `PAVED_SHOULDER_WIDTH`, `EARTHEN_SHOULDER_WIDTH`, `SERVICE_ROAD_WIDTH`, `CAMBER_PERCENT`, `BC_THICKNESS`, `DBM_THICKNESS`, `WMM_THICKNESS`, `GSB_THICKNESS`, `SUBGRADE_THICKNESS`, `EFFECTIVE_CBR_PERCENT`, `LANE_COUNT`, `DESIGN_SPEED`, `CHAINAGE_LOCATION`, `SEGMENT_START_M`, `SEGMENT_END_M`, `SEGMENT_LENGTH`, `CULVERT_SPAN`.
- **Chainage (`CanonicalChainage`):** Preserves `raw_text`, `chainage_type` (`existing | proposed | design | unspecified`), `km_value` (`Decimal`), `metres_value` (`Decimal`).
- **Provenance (`SourceReference` + `BoundingBox`):** Every fact and finding stores `document_id`, `original_filename`, `page_number` (1-indexed), `printed_page_label`, `section`, `table_or_drawing_id`, `bounding_box` (`pdf_points_top_left`), `source_text`, and `extraction_method`.
