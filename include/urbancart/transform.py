"""T4: read one POS file into valid rows and rejects."""
from __future__ import annotations

import csv
import datetime as dt
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from . import parsing


@dataclass
class Batch:
    """The result of reading one POS file (given: don't change it)."""
    file_name: str
    rows: list[dict] = field(default_factory=list)       # valid, de-duplicated lines
    rejects: list[tuple[int, str]] = field(default_factory=list)   # (line_number, reason)
    rows_read: int = 0
    duplicates: int = 0


def load_catalog(landing_dir) -> dict[str, str]:
    """sku -> unit ('pcs' or 'kg'). Given."""
    with open(Path(landing_dir) / "catalog" / "products.csv", newline="", encoding="utf-8") as f:
        return {r["sku"].strip().upper(): r["unit"].strip() for r in csv.DictReader(f)}


def check_row(raw: dict, business_date: dt.date, catalog: dict[str, str]):
    """Check one CSV row. Returns (row, None) when it is valid, else (None, reason)."""
    try:
        sold_at = parsing.parse_sold_at(raw["sold_at"] or "")
    except ValueError:
        return None, "BAD_TIMESTAMP"
    if parsing.business_date_of(sold_at) != business_date:
        return None, "WRONG_DATE"
    sku = "".join((raw["sku"] or "").split()).upper()
    if sku not in catalog:
        return None, "UNKNOWN_SKU"
    try:
        qty = parsing.parse_qty(raw["qty"] or "", catalog[sku])
    except ValueError:
        return None, "BAD_QTY"
    try:
        price = parsing.parse_price(raw["unit_price"] or "")
    except ValueError:
        return None, "BAD_PRICE"          
    try:
        discount = parsing.parse_discount(raw["discount"] or "")
    except ValueError:
        return None, "BAD_DISCOUNT"
    amount = qty * price * (1-discount)                 
    row = {
        "receipt_id": raw["receipt_id"],
        "line_no": int(raw["line_no"]),
        "sold_at": sold_at,
        "sku": sku,
        "qty": qty,
        "unit_price": price,
        "discount": discount,
        "amount": amount.quantize(Decimal("0.01"), ROUND_HALF_UP),
        "payment": (raw["payment"] or "").upper(),
    }
    return row, None


def read_sales_file(path, business_date: dt.date, catalog: dict[str, str]) -> Batch:
    """T4. Read one POS file: valid de-duplicated rows, rejects with line numbers (DATASET.md §2)."""
    path = Path(path)
    batch = Batch(file_name=path.name)
    seen = set()
    with open(path, newline="", encoding="utf-8-sig") as f:
        header = f.readline()
        f.seek(0)
        delimiter = ";" if ";" in header else ","
        reader = csv.DictReader(f, delimiter=delimiter)
        for raw in reader:
            batch.rows_read += 1
            row, reason = check_row(raw, business_date, catalog)
            if reason:
                batch.rejects.append((reader.line_num, reason))
                continue
            key = (row["receipt_id"], row["line_no"])
            if key in seen:
                batch.duplicates += 1
                continue
            seen.add(key)
            batch.rows.append(row)
    return batch