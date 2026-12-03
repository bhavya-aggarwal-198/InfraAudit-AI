"""Programmatic synthetic DPR PDF generators for testing (zero restricted data)."""

import pymupdf


def build_pdf_bytes(pages_lines: list[list[str]]) -> bytes:
    """Create a multi-page native-text PDF in memory using PyMuPDF."""
    doc = pymupdf.open()
    try:
        for page_lines in pages_lines:
            page = doc.new_page(width=595, height=842)  # A4 in points
            y = 60
            for line in page_lines:
                page.insert_text((50, y), line, fontsize=11)
                y += 20
        return doc.tobytes()
    finally:
        doc.close()


def create_synthetic_dpr_pair() -> tuple[bytes, bytes]:
    """Return (dpr_chapter_pdf_bytes, technical_schedule_pdf_bytes).

    Contains:
    - Planted discrepancy: Major Bridge MJB-01 Overall Bridge Length 120.0 m vs 145.0 m.
    - Equivalent measurement: Carriageway Width 12000 mm vs 12.0 m (must NOT flag).
    - Distinct semantic quantity: Deck Width 15.5 m (must NOT compare to Carriageway Width).
    - Similar-named distinct structures: Ganga Minor Bridge 1 (MNB-01 at Km 12+200) vs
      Ganga Minor Bridge 2 (MNB-02 at Km 48+900) (must NOT match).
    """
    doc1_pages = [
        [
            "Section 3.1: Major Structures Inventory",
            "Table 3.1: Proposed Major Bridges",
            "Structure: Major Bridge MJB-01",
            "Location: Proposed Ch. 25+500 km",
            "Overall Bridge Length: 120.0 m",
            "Span Length: 30.0 m",
            "Carriageway Width: 12000 mm",
            "No. of Lanes: 4",
        ],
        [
            "Section 3.2: Minor Structures",
            "Structure: Minor Bridge Ganga Minor Bridge 1 (MNB-01)",
            "Location: Proposed Ch. 12+200 km",
            "Overall Bridge Length: 45.0 m",
        ],
    ]

    doc2_pages = [
        [
            "Schedule B: Technical Schedule of Bridges",
            "Table B.1: Major Bridge Parameters",
            "Structure: Major Bridge MJB-01",
            "Location: Proposed Ch. 25.500 km",
            "Overall Bridge Length: 145.0 m",
            "Span Length: 30.0 m",
            "Carriageway Width: 12.0 m",
            "Deck Width: 15.5 m",
            "No. of Lanes: 4",
        ],
        [
            "Schedule B: Minor Bridges",
            "Structure: Minor Bridge Ganga Minor Bridge 2 (MNB-02)",
            "Location: Proposed Ch. 48+900 km",
            "Overall Bridge Length: 60.0 m",
        ],
    ]

    return build_pdf_bytes(doc1_pages), build_pdf_bytes(doc2_pages)
