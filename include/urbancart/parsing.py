"""T3: parse the POS values. Every function raises ValueError for a value it can't accept."""
from __future__ import annotations

import datetime as dt
import re
from decimal import Decimal
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Tashkent")


def parse_sold_at(text: str) -> dt.datetime:
    """'2026-12-05 14:40:47', '05.12.2026 14:40:47' (Tashkent), '2026-12-05T09:40:47Z',
    '2026-12-05T14:40:47+05:00'  ->  timezone-aware datetime in Asia/Tashkent."""

    if re.fullmatch(r"[0-9]{2}\.[0-9]{2}\.[0-9]{4} [0-9]{2}:[0-9]{2}:[0-9]{2}", text):
        ts = dt.datetime.strptime(text, "%d.%m.%Y %H:%M:%S")
    elif re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}[ T][0-9]{2}:[0-9]{2}:[0-9]{2}(Z|[+-][0-9]{2}:[0-9]{2})?", text):
        ts = dt.datetime.fromisoformat(text)
    else:
        raise ValueError(f"bad timestamp: {text!r}")
    if ts.tzinfo is None:
        return ts.replace(tzinfo=TZ)
    return ts.astimezone(TZ)


def business_date_of(ts: dt.datetime) -> dt.date:
    """The business day of a timestamp: it runs from 04:00 to 03:59:59 next day, Tashkent time."""
    return (ts.astimezone(TZ) - dt.timedelta(hours=4)).date()


def parse_decimal(text: str) -> Decimal:
    """'12500' -> 12500, '0,848' -> 0.848, '-2' -> -2. Anything else -> ValueError."""

    if not re.fullmatch(r"-?[0-9]+([.,][0-9]+)?", text):
        raise ValueError(f"not a number: {text!r}")
    return Decimal(text.replace(",", "."))


def parse_qty(text: str, unit: str) -> Decimal:
    """Not 0; a whole number when unit == 'pcs'. Negative = refund."""
    qty = parse_decimal(text)
    if qty == 0:
        raise ValueError("qty is zero")
    if unit == "pcs" and qty % 1 != 0:
        raise ValueError("pcs must be whole")
    return qty


def parse_price(text: str) -> Decimal:
    """Greater than 0."""
    price = parse_decimal(text)
    if price <= 0:
        raise ValueError("bad price")
    return price


def parse_discount(text: str) -> Decimal:
    """'' -> 0, '0.15' / '0,15' / '15%' -> 0.15. Must be >= 0 and < 1."""
    if text == "":
        return Decimal("0")
    if text.endswith("%"):
        discount = parse_decimal(text[:-1]) / 100
    else:
        discount = parse_decimal(text)
    if discount < 0 or discount >= 1:        # меньше 0  ИЛИ  больше либо равно 1
        raise ValueError("bad discount")
    return discount
