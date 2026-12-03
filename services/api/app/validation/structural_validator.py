"""Structural validation (Sprint 2 Part 2 directive §4B) -- shape of a
tabular file, never its scientific meaning. Does not decide that a column
is Au, Sample_ID, Easting, etc.; that's domain/detection.py's job, and even
that only *suggests*, never asserts.
"""
from __future__ import annotations

import io
import csv

import pandas as pd

from app.validation.rules import make_finding
from app.validation.types import Finding


def parse_tabular_file(content: bytes, extension: str) -> pd.DataFrame:
    """Raises ValueError on anything unparseable -- the caller (engine.py)
    turns that into a MALFORMED_TABULAR_STRUCTURE finding rather than
    letting an exception escape to the API layer.

    Stashes the *original* header (before pandas' automatic dedup-mangling,
    e.g. "Au" + "Au" -> "Au" + "Au.1") in df.attrs["raw_columns"], since
    pandas always renames duplicate CSV/Excel column names on read and would
    otherwise make DUPLICATE_COLUMN_NAME undetectable.
    """
    if b"\x00" in content:
        # A NUL byte essentially never appears in a genuine CSV/Excel export
        # -- almost always means a binary file was mistakenly uploaded as
        # tabular data.
        raise ValueError("File contains a NUL byte; not valid text/CSV content")

    try:
        if extension == "csv":
            raw_header = next(csv.reader(io.StringIO(content.decode("utf-8", errors="replace"))))
            df = pd.read_csv(io.BytesIO(content), dtype=str, keep_default_na=False)
            df.attrs["raw_columns"] = raw_header
            return df
        if extension in ("xlsx", "xls"):
            df = pd.read_excel(io.BytesIO(content), dtype=str)
            df.attrs["raw_columns"] = [str(c) for c in df.columns]
            return df
    except Exception as exc:  # pandas raises many different exception types
        raise ValueError(f"Could not parse as {extension}: {exc}") from exc
    raise ValueError(f"Unsupported extension for structural validation: {extension}")


def validate_structure(df: pd.DataFrame) -> list[Finding]:
    findings: list[Finding] = []

    if df.shape[1] == 0:
        findings.append(make_finding("NO_COLUMNS_DETECTED", "No columns were detected in the file."))
        return findings

    if df.shape[0] == 0:
        findings.append(make_finding("NO_ROWS_DETECTED", "The file has a header row but no data rows."))

    columns = list(df.attrs.get("raw_columns") or df.columns)
    seen: dict[str, int] = {}
    for col in columns:
        seen[col] = seen.get(col, 0) + 1
    for col, count in seen.items():
        if count > 1:
            findings.append(make_finding(
                "DUPLICATE_COLUMN_NAME",
                f"Column name '{col}' appears {count} times.",
                field_name=str(col),
            ))

    for col in columns:
        series = df[col]
        # dtype=str + keep_default_na=False means "empty" is an empty string,
        # not NaN -- checked explicitly rather than relying on isna().
        if (series.astype(str).str.strip() == "").all():
            findings.append(make_finding(
                "EMPTY_COLUMN", f"Column '{col}' contains no non-empty values.", field_name=str(col),
            ))

    empty_row_mask = df.apply(lambda row: all(str(v).strip() == "" for v in row), axis=1)
    for row_number in df.index[empty_row_mask]:
        findings.append(make_finding(
            "EMPTY_ROW", f"Row {row_number + 1} contains no non-empty values.", row_number=int(row_number) + 1,
        ))

    return findings
