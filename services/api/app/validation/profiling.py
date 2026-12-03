"""Lightweight dataset profiling (Sprint 2 Part 2 directive §5). Stores
derived metadata only -- never the dataset itself. The source file remains
the single source of truth; this profile is disposable and regenerable."""
from __future__ import annotations

import pandas as pd

from app.validation.data_quality_validator import looks_numeric

MAX_SAMPLE_VALUES = 3


def profile_dataframe(df: pd.DataFrame) -> dict:
    columns_profile = []
    for col in df.columns:
        series = df[col].astype(str)
        non_empty = series[series.str.strip() != ""]
        inferred_type = "numeric" if len(non_empty) > 0 and non_empty.map(looks_numeric).all() else "text"
        columns_profile.append({
            "name": str(col),
            "inferred_type": inferred_type,
            "null_count": int((series.str.strip() == "").sum()),
            "unique_count": int(non_empty.nunique()),
            "sample_values": non_empty.unique()[:MAX_SAMPLE_VALUES].tolist(),
        })

    return {
        "row_count": int(df.shape[0]),
        "column_count": int(df.shape[1]),
        "columns": columns_profile,
        "duplicate_row_count": int(df.duplicated(keep=False).sum()),
    }
