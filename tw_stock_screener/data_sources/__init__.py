from __future__ import annotations

from datetime import datetime, timedelta

import pandas as pd

from tw_stock_screener.data_sources.institutional_csv import load_institutional_csv
from tw_stock_screener.data_sources.institutional_tpex import fetch_tpex_institutional_data
from tw_stock_screener.data_sources.institutional_twse import fetch_twse_institutional_data
from tw_stock_screener.utils import normalize_market


def fetch_institutional_data(
    date: str,
    market: str,
    *,
    csv_path: str = "data/institutional.csv",
    max_rollback_days: int = 10,
    allow_rollback: bool = True,
) -> pd.DataFrame:
    """
    抓取指定日期、指定市場的法人買賣超資料。
    market: "TWSE" or "TPEX"
    若線上資料源失敗，允許 fallback 到本地 CSV。

    Public Taiwan exchange endpoints sometimes return an empty payload on
    weekends/holidays. With allow_rollback=True this function walks backward to
    the latest available trading day.
    """
    market = normalize_market(market)
    target = datetime.strptime(date.replace("/", "-"), "%Y-%m-%d").date()
    attempts = max_rollback_days + 1 if allow_rollback else 1
    errors: list[str] = []

    for offset in range(attempts):
        query_date = target - timedelta(days=offset)
        if query_date.weekday() >= 5:
            continue

        query = query_date.isoformat()
        try:
            if market == "TWSE":
                return fetch_twse_institutional_data(query)
            if market == "TPEX":
                return fetch_tpex_institutional_data(query)
            raise ValueError(f"Unsupported market: {market}")
        except Exception as exc:
            errors.append(f"{market} {query}: {exc}")

        try:
            return load_institutional_csv(csv_path, date=query, market=market)
        except Exception as exc:
            errors.append(f"CSV {query}: {exc}")

    joined = " | ".join(errors[-5:])
    raise RuntimeError(f"No institutional data found for {market} near {date}. {joined}")


__all__ = ["fetch_institutional_data"]
