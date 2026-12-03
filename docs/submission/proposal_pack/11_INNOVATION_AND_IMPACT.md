# 11 — Innovation and Operational Impact

## Core Technical Innovations
1. **Neuro-Symbolic Verification:** Separates untrusted document parsing from deterministic engineering verification (`Decimal` arithmetic, `Pint` unit conversions, canonical chainage separation).
2. **Bounded Multi-Agent Reflection & Independent Criticism:** LangGraph workflow challenges candidate findings and applies cross-model criticism (`qwen2.5:7b` + `gemma3:4b`) before an independent deterministic verifier gates publication.
3. **False-Positive Prevention by Design:** Refuses to merge structures solely on fuzzy name similarity, keeps `existing` vs `proposed` vs `design` chainages separate, and distinguishes `overall_bridge_length` from `span_length` and `deck_width` from `carriageway_width`.
4. **Traceable Provenance & Human Authority:** Every finding retains physical PDF page numbers and top-left PDF point bounding boxes (`pdf_points_top_left`), with human appraisal officers retaining final `APPROVED`/`REJECTED`/`ESCALATED` authority.
