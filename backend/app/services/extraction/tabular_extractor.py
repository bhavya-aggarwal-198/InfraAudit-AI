"""Tabular extraction for CSV and XLSX engineering schedules."""

from pathlib import Path

import pandas as pd

from app.core.exceptions import IngestionError
from app.schemas.engineering import ExtractedBlock
from app.services.extraction.pdf_extractor import ExtractedPageData


def extract_tabular_file(file_path: Path, extension: str) -> list[ExtractedPageData]:
    """Extract rows from CSV or XLSX sheets as structured page blocks."""
    try:
        if extension == ".csv":
            sheets: dict[str, pd.DataFrame] = {"Sheet1": pd.read_csv(file_path)}
        elif extension == ".xlsx":
            sheets = pd.read_excel(file_path, sheet_name=None, engine="openpyxl")
        else:
            raise IngestionError(f"Unsupported tabular extension '{extension}'.")
    except IngestionError:
        raise
    except Exception as exc:
        raise IngestionError(f"Failed to parse tabular file '{file_path.name}': {exc}") from exc

    pages: list[ExtractedPageData] = []
    for idx, (sheet_name, df) in enumerate(sheets.items(), start=1):
        df = df.fillna("")
        blocks: list[ExtractedBlock] = []
        lines: list[str] = []
        headers = [str(c).strip() for c in df.columns]
        for row_idx, row in df.iterrows():
            pairs = [f"{h}: {str(row[col]).strip()}" for h, col in zip(headers, df.columns) if str(row[col]).strip()]
            row_text = " | ".join(pairs)
            if not row_text:
                continue
            blocks.append(
                ExtractedBlock(
                    text=row_text,
                    page_number=idx,
                    printed_page_label=sheet_name,
                    bounding_box=None,
                    block_type="table_row",
                    table_or_drawing_id=f"{sheet_name}:row_{row_idx + 2}",
                    extraction_method="pandas_tabular",
                )
            )
            lines.append(row_text)

        pages.append(
            ExtractedPageData(
                page_number=idx,
                printed_page_label=sheet_name,
                page_type="TABULAR",
                page_width=0.0,
                page_height=0.0,
                rotation=0,
                raw_text="\n".join(lines),
                blocks=blocks,
                extraction_method="pandas_tabular",
            )
        )

    if not pages:
        raise IngestionError(f"Tabular file '{file_path.name}' contains no sheets.")
    return pages
