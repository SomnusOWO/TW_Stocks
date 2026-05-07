from __future__ import annotations

from pathlib import Path

import pandas as pd

from tw_stock_screener.data_sources.parsers import STANDARD_COLUMNS
from tw_stock_screener.utils import clean_date, normalize_market, normalize_stock_id


def load_institutional_csv(
    path: str | Path = "data/institutional.csv",
    *,
    date: str | None = None,
    market: str | None = None,
) -> pd.DataFrame:
    source = Path(path)
    if not source.exists():
        raise FileNotFoundError(f"Institutional CSV not found: {source}")

    df = pd.read_csv(source, dtype={"stock_id": str})
    missing = [column for column in STANDARD_COLUMNS if column not in df.columns]
    if missing:
        raise ValueError(f"CSV missing required columns: {missing}")

    df = df.copy()
    df["stock_id"] = df["stock_id"].map(normalize_stock_id)
    df["date"] = df["date"].map(clean_date)
    df["market"] = df["market"].map(normalize_market)

    if date is not None:
        df = df[df["date"] == clean_date(date)]
    if market is not None:
        df = df[df["market"] == normalize_market(market)]
    if df.empty:
        raise ValueError(f"No CSV rows for date={date}, market={market}")

    return df[STANDARD_COLUMNS].copy()
