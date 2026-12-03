"""Per-table Trust Gate: verifies extraction invariants before allowing Critical/Major findings."""

import re
from dataclasses import dataclass, field
from decimal import Decimal

from app.schemas.common import EntityType, QuantityType
from app.schemas.engineering import EngineeringFactRead

_TOTAL_LEN_RE = re.compile(r"TOTAL(?:\s+LENGTH)?\s*[:=\-]?\s*(\d{3,6})\b", re.IGNORECASE)


@dataclass
class SourceTrustStatus:
    document_id: str
    page_number: int
    table_or_source: str
    total_rows: int
    valid_rows: int
    table_total_ok: bool | None
    status: str  # VERIFIED | EXTRACTION_SUSPECT
    reason: str | None = None


@dataclass
class TrustGateReport:
    sources: list[SourceTrustStatus] = field(default_factory=list)
    suspect_document_ids: set[str] = field(default_factory=set)
    suspect_tables: set[tuple[str, int, str]] = field(default_factory=set)

    @property
    def has_suspect_sources(self) -> bool:
        return len(self.suspect_tables) > 0


def evaluate_trust_gate(facts: list[EngineeringFactRead]) -> TrustGateReport:
    """Check extraction checksums per (document_id, page_number, table_or_drawing_id).

    Verifies:
    1. Row invariant: end_m - start_m == segment_length
    2. Table total invariant (when TOTAL LENGTH is present): sum(row_lengths) == stated_total
    """
    by_seg: dict[tuple[str, int, str, str], dict[QuantityType, EngineeringFactRead]] = {}
    for f in facts:
        if f.entity_type == EntityType.ROAD_SEGMENT:
            tbl = f.source_reference.table_or_drawing_id or f.source_reference.extraction_method
            by_seg.setdefault((f.document_id, f.source_reference.page_number, tbl, f.entity_id), {})[
                f.quantity_type
            ] = f

    table_stats: dict[tuple[str, int, str], list[tuple[bool, Decimal, str, str]]] = {}
    table_structure: dict[tuple[str, int, str], str | None] = {}
    for (doc_id, page_num, tbl, _), qmap in by_seg.items():
        if (
            QuantityType.SEGMENT_START_M in qmap
            and QuantityType.SEGMENT_END_M in qmap
            and QuantityType.SEGMENT_LENGTH in qmap
        ):
            s_val = qmap[QuantityType.SEGMENT_START_M].normalised_value
            e_val = qmap[QuantityType.SEGMENT_END_M].normalised_value
            l_fact = qmap[QuantityType.SEGMENT_LENGTH]
            l_val = l_fact.normalised_value
            method = l_fact.source_reference.extraction_method
            ok = abs((e_val - s_val) - l_val) <= Decimal(1)
            table_stats.setdefault((doc_id, page_num, tbl), []).append(
                (ok, l_val, method, l_fact.source_reference.source_text)
            )
            table_structure[(doc_id, page_num, tbl)] = l_fact.structure_code

    union_totals: dict[tuple[str, int, str], tuple[Decimal, Decimal]] = {}
    failed_union_tables: set[tuple[str, int, str]] = set()
    for table_key, rows in table_stats.items():
        doc_id, page_num, tbl = table_key
        code = table_structure.get(table_key)
        member_keys = [table_key]
        union_row_sum = sum((r[1] for r in rows), Decimal(0))

        if code:
            member_keys = [
                key
                for key, member_code in table_structure.items()
                if key[0] == doc_id and key[1] == page_num and member_code == code
            ]
            union_row_sum = sum(
                (sum((r[1] for r in table_stats[key]), Decimal(0)) for key in member_keys),
                Decimal(0),
            )

        stated_total: Decimal | None = None
        for key in member_keys:
            for _, _, _, src_txt in table_stats[key]:
                tm = _TOTAL_LEN_RE.search(src_txt)
                if tm:
                    stated_total = Decimal(tm.group(1))
                    break
            if stated_total is not None:
                break

        if stated_total is not None:
            union_ok = abs(union_row_sum - stated_total) <= Decimal(1)
            union_totals[table_key] = (union_row_sum, stated_total)
            if not union_ok:
                failed_union_tables.update(member_keys)

    report = TrustGateReport()
    for (doc_id, page_num, tbl), rows in table_stats.items():
        total = len(rows)
        valid = sum(1 for r in rows if r[0])
        method = rows[0][2]
        row_sum = sum((r[1] for r in rows), Decimal(0))
        table_total_ok: bool | None = None
        union_result = union_totals.get((doc_id, page_num, tbl))
        if union_result is not None:
            union_row_sum, stated_total = union_result
            table_total_ok = abs(union_row_sum - stated_total) <= Decimal(1)

        row_ratio_bad = "drawing" in method and total >= 2 and (valid / total) < 0.8
        total_bad = table_total_ok is False or (doc_id, page_num, tbl) in failed_union_tables

        if row_ratio_bad or total_bad:
            reasons = []
            if row_ratio_bad:
                reasons.append(f"{valid}/{total} rows passed end-start==length")
            if total_bad:
                reasons.append(f"sum(rows)={row_sum} != stated table total")
            reason_str = "; ".join(reasons)
            report.sources.append(
                SourceTrustStatus(
                    document_id=doc_id,
                    page_number=page_num,
                    table_or_source=tbl,
                    total_rows=total,
                    valid_rows=valid,
                    table_total_ok=table_total_ok,
                    status="EXTRACTION_SUSPECT",
                    reason=reason_str,
                )
            )
            report.suspect_document_ids.add(doc_id)
            report.suspect_tables.add((doc_id, page_num, tbl))
        else:
            report.sources.append(
                SourceTrustStatus(
                    document_id=doc_id,
                    page_number=page_num,
                    table_or_source=tbl,
                    total_rows=total,
                    valid_rows=valid,
                    table_total_ok=table_total_ok,
                    status="VERIFIED",
                )
            )

    return report
