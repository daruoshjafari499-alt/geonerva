"""Basic data quality checks (Sprint 2 Part 2 directive §4C). Detects and
reports only -- never deletes, fills, or rewrites a value."""
from __future__ import annotations

import pandas as pd

from app.validation.rules import make_finding
from app.validation.types import Finding


def validate_data_quality(df: pd.DataFrame) -> list[Finding]:
    findings: list[Finding] = []

    for col in df.columns:
        series = df[col].astype(str)
        null_count = int((series.str.strip() == "").sum())
        if null_count > 0:
            findings.append(make_finding(
                "NULL_VALUES_PRESENT",
                f"Column '{col}' has {null_count} empty/blank value(s).",
                field_name=str(col),
                metadata={"null_count": null_count},
            ))

    duplicate_mask = df.duplicated(keep=False)
    duplicate_rows = df.index[duplicate_mask].tolist()
    if duplicate_rows:
        findings.append(make_finding(
            "DUPLICATE_ROW",
            f"{len(duplicate_rows)} row(s) are fully identical to another row.",
            metadata={"row_numbers": [int(r) + 1 for r in duplicate_rows]},
        ))

    return findings


def looks_numeric(value: str) -> bool:
    """Used by domain validators too -- centralized so 'is this numeric'
    means the same thing everywhere in the engine."""
    if value is None:
        return False
    v = str(value).strip()
    if v == "":
        return False
    try:
        float(v)
        return True
    except ValueError:
        return False
