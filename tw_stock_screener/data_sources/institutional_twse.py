from __future__ import annotations

import pandas as pd

from tw_stock_screener.data_sources.parsers import normalize_institutional_frame
from tw_stock_screener.utils import exchange_get_json, extract_table_from_exchange_json


def fetch_twse_institutional_data(date: str) -> pd.DataFrame:
    yyyymmdd = date.replace("-", "").replace("/", "")
    payload = exchange_get_json(
        "https://www.twse.com.tw/rwd/zh/fund/T86",
        params={"date": yyyymmdd, "selectType": "ALLBUT0999", "response": "json"},
    )

    stat = str(payload.get("stat", "")).lower()
    if stat and "ok" not in stat and "很抱歉" in str(payload):
        raise ValueError(payload.get("stat"))

    fields, data = extract_table_from_exchange_json(payload)
    if not fields or not data:
        raise ValueError(f"TWSE T86 returned no rows for {date}")

    raw = pd.DataFrame(data, columns=fields)
    return normalize_institutional_frame(raw, date=date, market="TWSE")
