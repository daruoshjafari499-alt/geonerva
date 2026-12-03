"""Drillhole validator -- foundation only (Sprint 2 Part 2 directive §9).
Only Hole ID / From / To checks. No geological interpretation, no 3D model.
"""
from __future__ import annotations

import pandas as pd

from app.validation.data_quality_validator import looks_numeric
from app.validation.rules import make_finding
from app.validation.types import Finding

HOLE_ID_NAMES = {"hole_id", "holeid", "hole id"}
FROM_NAMES = {"from"}
TO_NAMES = {"to"}


def _find_column(df: pd.DataFrame, names: set[str]) -> str | None:
    for col in df.columns:
        if str(col).strip().lower() in names:
            return col
    return None


def validate_drillhole(df: pd.DataFrame) -> list[Finding]:
    findings: list[Finding] = []

    hole_id_col = _find_column(df, HOLE_ID_NAMES)
    from_col = _find_column(df, FROM_NAMES)
    to_col = _find_column(df, TO_NAMES)

    if hole_id_col is None:
        findings.append(make_finding("MISSING_HOLE_ID", "No column matching a recognized Hole ID name was found."))
    else:
        for row_number, value in df[hole_id_col].astype(str).items():
            if value.strip() == "":
                findings.append(make_finding(
                    "MISSING_HOLE_ID", f"Row {row_number + 1} has an empty Hole ID.",
                    field_name=str(hole_id_col), row_number=int(row_number) + 1,
                ))

    if from_col is None or to_col is None:
        return findings  # can't check intervals without both columns

    intervals: list[tuple[str, float, float, int]] = []  # (hole_id, from, to, row_number)
    for row_number in df.index:
        from_raw = str(df.at[row_number, from_col]).strip()
        to_raw = str(df.at[row_number, to_col]).strip()
        hole_id = str(df.at[row_number, hole_id_col]).strip() if hole_id_col else ""

        if not looks_numeric(from_raw) or not looks_numeric(to_raw):
            for col, raw in ((from_col, from_raw), (to_col, to_raw)):
                if not looks_numeric(raw):
                    findings.append(make_finding(
                        "NON_NUMERIC_INTERVAL", f"Row {row_number + 1}, column '{col}' is not numeric.",
                        field_name=str(col), row_number=int(row_number) + 1, value_reference=raw,
                    ))
            continue

        from_val, to_val = float(from_raw), float(to_raw)
        if from_val > to_val:
            findings.append(make_finding(
                "DRILL_FROM_GREATER_THAN_TO",
                f"Row {row_number + 1}: From ({from_val}) is greater than To ({to_val}).",
                row_number=int(row_number) + 1,
            ))
        else:
            intervals.append((hole_id, from_val, to_val, int(row_number) + 1))

    # Overlap check: only compared within the same hole_id, only when
    # clearly detectable (simple O(n^2) per-hole is fine at foundation scale;
    # this is not a full desurvey/compositing engine).
    by_hole: dict[str, list[tuple[float, float, int]]] = {}
    for hole_id, f, t, rn in intervals:
        by_hole.setdefault(hole_id, []).append((f, t, rn))

    for hole_id, ivs in by_hole.items():
        ivs_sorted = sorted(ivs)
        for i in range(len(ivs_sorted) - 1):
            f1, t1, rn1 = ivs_sorted[i]
            f2, t2, rn2 = ivs_sorted[i + 1]
            if f2 < t1:
                findings.append(make_finding(
                    "OVERLAPPING_INTERVAL",
                    f"Hole '{hole_id}': interval at row {rn1} ({f1}-{t1}) overlaps row {rn2} ({f2}-{t2}).",
                    metadata={"hole_id": hole_id, "rows": [rn1, rn2]},
                ))

    return findings
