"""Assay validator (Sprint 2 Part 2 directive §7) -- the first
scientific-domain validator. Conservative by design: it flags and preserves,
it never interprets. A qualified value like "<0.01" is reported as
QUALIFIED_ASSAY_VALUE with the original text kept in value_reference --
it is never converted to 0.01 or 0.
"""
from __future__ import annotations

import re

import pandas as pd

from app.validation.data_quality_validator import looks_numeric
from app.validation.rules import make_finding
from app.validation.types import Finding

SAMPLE_ID_COLUMN_NAMES = {"sample_id", "sampleid", "sample id", "sample_no", "sampleno"}
ELEMENT_COLUMN_NAMES = {"au", "ag", "cu", "pb", "zn", "as", "sb", "fe", "s", "mo", "ni", "co"}

# Qualified/censored value patterns -- must be recognized and preserved
# verbatim, never silently converted (directive §7, explicit example: "<0.01"
# must not become 0.01 or 0).
QUALIFIER_PATTERN = re.compile(r"^\s*[<>]\s*[\d.]+\s*$")
CENSORED_TOKENS = {"bdl", "nd", "n/a", "na", "-", "--"}


def _find_sample_id_column(df: pd.DataFrame) -> str | None:
    for col in df.columns:
        if str(col).strip().lower() in SAMPLE_ID_COLUMN_NAMES:
            return col
    return None


def _find_element_columns(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if str(c).strip().lower() in ELEMENT_COLUMN_NAMES]


def classify_value(raw: str) -> str:
    """Returns 'empty' | 'qualified' | 'numeric' | 'non_numeric'."""
    v = (raw or "").strip()
    if v == "":
        return "empty"
    if QUALIFIER_PATTERN.match(v) or v.lower() in CENSORED_TOKENS:
        return "qualified"
    if looks_numeric(v):
        return "numeric"
    return "non_numeric"


def validate_assay(df: pd.DataFrame) -> list[Finding]:
    findings: list[Finding] = []

    sample_id_col = _find_sample_id_column(df)
    if sample_id_col is None:
        findings.append(make_finding(
            "MISSING_SAMPLE_ID",
            "No column matching a recognized sample identifier name (e.g. Sample_ID) was found.",
        ))
    else:
        ids = df[sample_id_col].astype(str).str.strip()
        for row_number, value in ids.items():
            if value == "":
                findings.append(make_finding(
                    "MISSING_SAMPLE_ID", f"Row {row_number + 1} has an empty sample identifier.",
                    field_name=str(sample_id_col), row_number=int(row_number) + 1,
                ))
        non_empty_ids = ids[ids != ""]
        dup_ids = non_empty_ids[non_empty_ids.duplicated(keep=False)]
        for dup_id in sorted(set(dup_ids)):
            findings.append(make_finding(
                "DUPLICATE_SAMPLE_ID", f"Sample identifier '{dup_id}' appears more than once.",
                field_name=str(sample_id_col), value_reference=str(dup_id),
            ))

    for col in _find_element_columns(df):
        for row_number, raw in df[col].astype(str).items():
            kind = classify_value(raw)
            if kind == "empty":
                findings.append(make_finding(
                    "EMPTY_ASSAY_VALUE", f"Row {row_number + 1}, column '{col}' is empty.",
                    field_name=str(col), row_number=int(row_number) + 1,
                ))
            elif kind == "qualified":
                findings.append(make_finding(
                    "QUALIFIED_ASSAY_VALUE",
                    f"Row {row_number + 1}, column '{col}' contains a censored/qualified value, preserved as-is.",
                    field_name=str(col), row_number=int(row_number) + 1, value_reference=raw.strip(),
                ))
            elif kind == "non_numeric":
                findings.append(make_finding(
                    "NON_NUMERIC_ASSAY_VALUE",
                    f"Row {row_number + 1}, column '{col}' contains a non-numeric, non-qualifier value.",
                    field_name=str(col), row_number=int(row_number) + 1, value_reference=raw.strip(),
                ))
            # 'numeric' -> no finding; a plain valid number is not noteworthy.

    return findings
