from __future__ import annotations

import pandas as pd

from tw_stock_screener.data_sources.parsers import normalize_institutional_frame
from tw_stock_screener.utils import exchange_get_json, extract_table_from_exchange_json


def _normalize_tpex_position_table(fields: list[str], data: list[list[object]], date: str) -> pd.DataFrame | None:
    if len(fields) < 24:
        return None

    # TPEx dailyTrade uses repeated column labels. The stable layout is:
    # 0 code, 1 name, 8-10 foreign total, 11-13 investment trust,
    # 20-22 dealer total, 23 three-institution total.
    rows = []
    for row in data:
        if len(row) < 24:
            continue
        rows.append(
            {
                "代號": row[0],
                "名稱": row[1],
                "外資買賣超股數": row[10],
                "投信買賣超股數": row[13],
                "自營商買賣超股數": row[22],
                "三大法人買賣超股數合計": row[23],
            }
        )
    if not rows:
        return None
    return normalize_institutional_frame(pd.DataFrame(rows), date=date, market="TPEX")


def fetch_tpex_institutional_data(date: str) -> pd.DataFrame:
    slash_date = date.replace("-", "/")
    endpoints = [
        (
            "https://www.tpex.org.tw/www/zh-tw/insti/dailyTrade",
            {"date": slash_date, "type": "Daily", "response": "json"},
        ),
        (
            "https://www.tpex.org.tw/web/stock/3insti/daily_trade/3itrade_hedge_result.php",
            {"l": "zh-tw", "o": "json", "se": "EW", "t": "D", "d": slash_date},
        ),
    ]

    errors: list[str] = []
    for url, params in endpoints:
        try:
            payload = exchange_get_json(url, params=params)
            fields, data = extract_table_from_exchange_json(payload)
            if not fields or not data:
                raise ValueError("empty table")
            positioned = _normalize_tpex_position_table(fields, data, date)
            if positioned is not None:
                return positioned
            raw = pd.DataFrame(data, columns=fields)
            return normalize_institutional_frame(raw, date=date, market="TPEX")
        except Exception as exc:
            errors.append(f"{url}: {exc}")

    raise RuntimeError("TPEx institutional fetch failed. " + " | ".join(errors))
