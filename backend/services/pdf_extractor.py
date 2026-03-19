"""
PDF Extraction Engine — ESG Fraud Detection System
---------------------------------------------------
Extracts full text, page-wise text, and tables from corporate PDF reports.

Primary engine  : PyMuPDF (fitz)  — fast, accurate text + layout extraction
Table fallback  : pdfplumber       — handles bordered lattice tables that fitz misses

Usage:
    from services.pdf_extractor import extract_text, extract_pages, extract_tables
"""

import os
import re
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF
import pdfplumber

from utils.logger import app_logger

# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _validate_pdf_path(pdf_path: str) -> Path:
    """
    Validate that the given path exists and is a readable PDF file.

    Args:
        pdf_path: Absolute or relative path string to the PDF.

    Returns:
        Resolved pathlib.Path object.

    Raises:
        FileNotFoundError : Path does not exist.
        ValueError        : Path exists but is not a .pdf file.
    """
    path = Path(pdf_path).resolve()

    if not path.exists():
        raise FileNotFoundError(f"PDF not found: {path}")

    if path.suffix.lower() != ".pdf":
        raise ValueError(f"File is not a PDF: {path}")

    return path


def _clean_text(raw: str) -> str:
    """
    Normalize extracted raw text.

    Operations performed:
      - Collapse runs of 3+ blank lines into a single blank line
      - Strip leading / trailing whitespace per line
      - Remove null bytes or other non-printable control characters
      - Collapse multiple spaces inside a line to a single space

    Args:
        raw: Raw string from PyMuPDF extraction.

    Returns:
        Cleaned string.
    """
    # Remove null bytes and non-printable control chars (keep \n and \t)
    raw = re.sub(r"[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f]", "", raw)

    lines = raw.split("\n")
    cleaned_lines = []
    blank_count = 0

    for line in lines:
        line = re.sub(r" {2,}", " ", line).strip()
        if line == "":
            blank_count += 1
            if blank_count <= 2:          # allow at most 2 consecutive blanks
                cleaned_lines.append("")
        else:
            blank_count = 0
            cleaned_lines.append(line)

    return "\n".join(cleaned_lines).strip()


def _parse_fitz_table(table) -> list[list[str | None]]:
    """
    Convert a raw fitz table object (list of rows, each a list of cells)
    into a normalized 2-D list of strings.

    Args:
        table: Raw table from fitz Page.find_tables().

    Returns:
        2-D list where every cell is a str or None.
    """
    rows = []
    for row in table.extract():
        normalized_row = []
        for cell in row:
            if cell is None:
                normalized_row.append(None)
            else:
                normalized_row.append(re.sub(r"\s+", " ", str(cell)).strip() or None)
        rows.append(normalized_row)
    return rows


def _parse_pdfplumber_table(raw_table: list[list]) -> list[list[str | None]]:
    """
    Normalize a raw pdfplumber table (list of rows, cells may be None or str).

    Args:
        raw_table: Output of pdfplumber table.extract().

    Returns:
        2-D list where every cell is a cleaned str or None.
    """
    rows = []
    for row in raw_table:
        normalized_row = []
        for cell in row:
            if cell is None:
                normalized_row.append(None)
            else:
                normalized_row.append(re.sub(r"\s+", " ", str(cell)).strip() or None)
        rows.append(normalized_row)
    return rows


def _is_empty_table(rows: list[list]) -> bool:
    """
    Return True if every cell in a table is None or empty string.
    Used to discard ghost tables that extractors occasionally produce.
    """
    for row in rows:
        for cell in row:
            if cell is not None and str(cell).strip():
                return False
    return True


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def extract_text(pdf_path: str) -> dict[str, Any]:
    """
    Extract the full concatenated text from all pages of a PDF.

    Strategy:
      - Opens PDF with PyMuPDF using the "text" extraction mode.
      - Each page's text is extracted preserving reading order
        (sort=True maintains left-to-right, top-to-bottom flow).
      - Pages are joined with a form-feed character (\\f) so downstream
        code can split on \\f to recover individual pages if needed.

    Args:
        pdf_path: Path to the PDF file.

    Returns:
        {
            "full_text": "<cleaned concatenated text of all pages>",
            "pages":     [],   # empty — use extract_pages() for page-wise text
            "tables":    []    # empty — use extract_tables() for tables
        }

    Raises:
        FileNotFoundError : PDF path does not exist.
        ValueError        : Path is not a .pdf file.
        RuntimeError      : PyMuPDF could not open or parse the document.
    """
    path = _validate_pdf_path(pdf_path)
    app_logger.info(f"extract_text | starting | file={path.name}")

    try:
        doc = fitz.open(str(path))
        page_texts: list[str] = []

        for page_num, page in enumerate(doc, start=1):
            try:
                # sort=True: reading-order heuristic (left→right, top→bottom)
                raw = page.get_text("text", sort=True)
                page_texts.append(_clean_text(raw))
                app_logger.debug(f"extract_text | page {page_num}/{doc.page_count} | chars={len(raw)}")
            except Exception as page_err:
                app_logger.warning(
                    f"extract_text | page {page_num} extraction failed | error={page_err}"
                )
                page_texts.append("")   # keep page count consistent

        doc.close()
        full_text = "\f".join(page_texts)   # \f = form-feed page separator

        app_logger.info(
            f"extract_text | complete | pages={len(page_texts)} | total_chars={len(full_text)}"
        )

        return {
            "full_text": full_text,
            "pages": [],
            "tables": [],
        }

    except fitz.FileNotFoundError as exc:
        app_logger.error(f"extract_text | fitz could not open file | {exc}")
        raise RuntimeError(f"PyMuPDF failed to open: {path}") from exc
    except Exception as exc:
        app_logger.error(f"extract_text | unexpected error | {exc}")
        raise


def extract_pages(pdf_path: str) -> dict[str, Any]:
    """
    Extract page-wise text, metadata, and basic structure from a PDF.

    Each page entry includes:
      - page_number   : 1-based integer
      - char_count    : number of characters on the page (after cleaning)
      - word_count    : whitespace-split word count
      - text          : cleaned page text
      - has_images    : True if the page contains at least one embedded image
      - rotation      : page rotation in degrees (0, 90, 180, 270)

    Args:
        pdf_path: Path to the PDF file.

    Returns:
        {
            "full_text": "",   # empty — use extract_text() for full text
            "pages":     [
                {
                    "page_number": 1,
                    "char_count":  1240,
                    "word_count":  198,
                    "text":        "...",
                    "has_images":  True,
                    "rotation":    0
                },
                ...
            ],
            "tables": []       # empty — use extract_tables() for tables
        }

    Raises:
        FileNotFoundError : PDF path does not exist.
        ValueError        : Path is not a .pdf file.
        RuntimeError      : PyMuPDF could not open or parse the document.
    """
    path = _validate_pdf_path(pdf_path)
    app_logger.info(f"extract_pages | starting | file={path.name}")

    try:
        doc = fitz.open(str(path))
        pages: list[dict[str, Any]] = []

        for page_num, page in enumerate(doc, start=1):
            try:
                raw = page.get_text("text", sort=True)
                cleaned = _clean_text(raw)
                words = cleaned.split()

                # Detect images on the page
                image_list = page.get_images(full=False)
                has_images = len(image_list) > 0

                page_data: dict[str, Any] = {
                    "page_number": page_num,
                    "char_count":  len(cleaned),
                    "word_count":  len(words),
                    "text":        cleaned,
                    "has_images":  has_images,
                    "rotation":    page.rotation,
                }
                pages.append(page_data)

                app_logger.debug(
                    f"extract_pages | page {page_num} | words={len(words)} | images={has_images}"
                )

            except Exception as page_err:
                app_logger.warning(
                    f"extract_pages | page {page_num} failed | error={page_err}"
                )
                pages.append({
                    "page_number": page_num,
                    "char_count":  0,
                    "word_count":  0,
                    "text":        "",
                    "has_images":  False,
                    "rotation":    0,
                })

        doc.close()
        app_logger.info(f"extract_pages | complete | total_pages={len(pages)}")

        return {
            "full_text": "",
            "pages":     pages,
            "tables":    [],
        }

    except fitz.FileNotFoundError as exc:
        app_logger.error(f"extract_pages | fitz could not open file | {exc}")
        raise RuntimeError(f"PyMuPDF failed to open: {path}") from exc
    except Exception as exc:
        app_logger.error(f"extract_pages | unexpected error | {exc}")
        raise


def extract_tables(pdf_path: str) -> dict[str, Any]:
    """
    Extract all tables from a PDF using a two-pass strategy.

    Pass 1 — PyMuPDF (fitz):
        Uses `page.find_tables()` which relies on line-segment detection.
        Best for borderless / whitespace-separated tables common in
        ESG reports (e.g. GRI index tables, emissions data grids).

    Pass 2 — pdfplumber (fallback, per-page):
        Applied only to pages where fitz found zero tables.
        pdfplumber uses explicit ruling lines and is stronger on
        fully-bordered lattice tables (financial appendices, regulatory forms).

    Deduplication:
        If both engines extract tables on the same page, pdfplumber results
        are skipped to avoid duplicates.

    Each table entry includes:
      - page_number  : 1-based integer
      - table_index  : 0-based index of table on that page
      - row_count    : number of rows
      - col_count    : number of columns in the widest row
      - source       : "fitz" or "pdfplumber"
      - data         : 2-D list of strings (rows × columns), None for empty cells

    Args:
        pdf_path: Path to the PDF file.

    Returns:
        {
            "full_text": "",   # empty — use extract_text() for full text
            "pages":     [],   # empty — use extract_pages() for page text
            "tables":    [
                {
                    "page_number": 3,
                    "table_index": 0,
                    "row_count":   12,
                    "col_count":   5,
                    "source":      "fitz",
                    "data":        [["Header1", "Header2", ...], [...], ...]
                },
                ...
            ]
        }

    Raises:
        FileNotFoundError : PDF path does not exist.
        ValueError        : Path is not a .pdf file.
        RuntimeError      : Both extraction engines failed on a page.
    """
    path = _validate_pdf_path(pdf_path)
    app_logger.info(f"extract_tables | starting | file={path.name}")

    tables: list[dict[str, Any]] = []
    pages_with_fitz_tables: set[int] = set()   # track which pages fitz already handled

    # ------------------------------------------------------------------
    # Pass 1: PyMuPDF — fast, layout-aware table finder
    # ------------------------------------------------------------------
    try:
        doc = fitz.open(str(path))

        for page_num, page in enumerate(doc, start=1):
            try:
                tab_finder = page.find_tables()
                fitz_tables = tab_finder.tables if tab_finder else []

                if not fitz_tables:
                    app_logger.debug(f"extract_tables | fitz | page {page_num} | no tables found")
                    continue

                pages_with_fitz_tables.add(page_num)

                for t_idx, table in enumerate(fitz_tables):
                    try:
                        rows = _parse_fitz_table(table)

                        if _is_empty_table(rows):
                            app_logger.debug(
                                f"extract_tables | fitz | page {page_num} table {t_idx} | skipped (empty)"
                            )
                            continue

                        col_count = max((len(r) for r in rows), default=0)
                        entry: dict[str, Any] = {
                            "page_number": page_num,
                            "table_index": t_idx,
                            "row_count":   len(rows),
                            "col_count":   col_count,
                            "source":      "fitz",
                            "data":        rows,
                        }
                        tables.append(entry)
                        app_logger.debug(
                            f"extract_tables | fitz | page {page_num} table {t_idx} "
                            f"| rows={len(rows)} cols={col_count}"
                        )

                    except Exception as cell_err:
                        app_logger.warning(
                            f"extract_tables | fitz | page {page_num} table {t_idx} "
                            f"parse error | {cell_err}"
                        )

            except Exception as page_err:
                app_logger.warning(
                    f"extract_tables | fitz | page {page_num} failed | {page_err}"
                )

        doc.close()

    except Exception as fitz_err:
        app_logger.error(f"extract_tables | fitz global error | {fitz_err}")
        # Do NOT re-raise — fallback to pdfplumber below

    # ------------------------------------------------------------------
    # Pass 2: pdfplumber — lattice table fallback for missed pages
    # ------------------------------------------------------------------
    try:
        with pdfplumber.open(str(path)) as pdf:
            for page_num, page in enumerate(pdf.pages, start=1):

                if page_num in pages_with_fitz_tables:
                    app_logger.debug(
                        f"extract_tables | pdfplumber | page {page_num} | skipped (fitz handled)"
                    )
                    continue

                try:
                    raw_tables = page.extract_tables()

                    if not raw_tables:
                        app_logger.debug(
                            f"extract_tables | pdfplumber | page {page_num} | no tables found"
                        )
                        continue

                    for t_idx, raw_table in enumerate(raw_tables):
                        try:
                            rows = _parse_pdfplumber_table(raw_table)

                            if _is_empty_table(rows):
                                app_logger.debug(
                                    f"extract_tables | pdfplumber | page {page_num} table {t_idx} "
                                    f"| skipped (empty)"
                                )
                                continue

                            col_count = max((len(r) for r in rows), default=0)
                            entry = {
                                "page_number": page_num,
                                "table_index": t_idx,
                                "row_count":   len(rows),
                                "col_count":   col_count,
                                "source":      "pdfplumber",
                                "data":        rows,
                            }
                            tables.append(entry)
                            app_logger.debug(
                                f"extract_tables | pdfplumber | page {page_num} table {t_idx} "
                                f"| rows={len(rows)} cols={col_count}"
                            )

                        except Exception as cell_err:
                            app_logger.warning(
                                f"extract_tables | pdfplumber | page {page_num} table {t_idx} "
                                f"parse error | {cell_err}"
                            )

                except Exception as page_err:
                    app_logger.warning(
                        f"extract_tables | pdfplumber | page {page_num} failed | {page_err}"
                    )

    except Exception as plumber_err:
        app_logger.error(f"extract_tables | pdfplumber global error | {plumber_err}")
        if not tables:
            # Both engines failed completely — surface the error
            raise RuntimeError(
                f"All table extraction engines failed for: {path}"
            ) from plumber_err

    app_logger.info(
        f"extract_tables | complete | total_tables={len(tables)} | "
        f"fitz_pages={len(pages_with_fitz_tables)}"
    )

    return {
        "full_text": "",
        "pages":     [],
        "tables":    tables,
    }