"""T1-T2: find the POS files of a business day and decide whether enough stores have arrived."""
from __future__ import annotations

import csv
import datetime as dt
import re
from pathlib import Path


def list_sales_files(landing_dir, business_date: dt.date) -> dict[str, Path]:
    """T1. {store_id: path} of the files that count for this business day (DATASET.md §2)."""
    folder = Path(landing_dir) / "sales" / business_date.isoformat()
    if not folder.is_dir():
        return {}
    best = {}
    for path in folder.iterdir():
        match = re.fullmatch(r"(S\d+)(?:_v(\d+))?\.csv", path.name, re.IGNORECASE)
        if not match or not path.is_file() or path.stat().st_size == 0:
            continue
        store = match.group(1).upper()
        version = int(match.group(2) or 1)
        if store not in best or version > best[store][0]:
            best[store] = (version, path)
    return {store: path for store, (version, path) in best.items()}


def expected_stores(landing_dir, business_date: dt.date) -> list[str]:
    """T2. Sorted ids of the stores that are open on this business day (landing/stores.csv)."""
    result = []
    with open(Path(landing_dir) / "stores.csv", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            opened = dt.date.fromisoformat(row["opened_on"])
            closed = row["closed_on"]
            if opened <= business_date and (not closed or business_date < dt.date.fromisoformat(closed)):
                result.append(row["store_id"].upper())
    return sorted(result)


def sales_ready(landing_dir, business_date: dt.date, min_share: float) -> bool:
    """T2. True when files from at least `min_share` of the expected stores have arrived."""
    expected = expected_stores(landing_dir, business_date)
    if not expected:
        return True
    found = list_sales_files(landing_dir, business_date)
    arrived = 0
    for store in expected:
        if store in found:
            arrived += 1
    return arrived / len(expected) >= min_share