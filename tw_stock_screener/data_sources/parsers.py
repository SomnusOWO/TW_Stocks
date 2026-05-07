from __future__ import annotations

import pandas as pd

from tw_stock_screener.utils import clean_date, first_present, normalize_market, normalize_stock_id, parse_number


STANDARD_COLUMNS = [
    "stock_id",
    "date",
    "market",
    "name",
    "foreign_net_buy",
    "investment_trust_net_buy",
    "dealer_net_buy",
    "total_institution_net_buy",
]


COLUMN_CANDIDATES = {
    "stock_id": ["證券代號", "代號", "股票代號", "Code", "SecuritiesCompanyCode", "stock_id"],
    "name": ["證券名稱", "名稱", "股票名稱", "Name", "CompanyName", "name"],
    "foreign": [
        "外陸資買賣超股數(不含外資自營商)",
        "外資及陸資買賣超股數(不含外資自營商)",
        "外資買賣超股數",
        "外資買賣超",
        "外資及陸資",
        "foreign_net_buy",
    ],
    "trust": ["投信買賣超股數", "投信買賣超", "投信", "investment_trust_net_buy"],
    "dealer": [
        "自營商買賣超股數",
        "自營商買賣超",
        "自營商",
        "dealer_net_buy",
    ],
    "total": [
        "三大法人買賣超股數合計",
        "三大法人買賣超股數",
        "三大法人買賣超",
        "合計買賣超股數",
        "合計買賣超",
        "total_institution_net_buy",
    ],
}


def normalize_institutional_frame(raw: pd.DataFrame, *, date: str, market: str) -> pd.DataFrame:
    if raw.empty:
        raise ValueError("No institutional rows")

    rows: list[dict[str, object]] = []
    for _, row in raw.iterrows():
        try:
            stock_id = normalize_stock_id(first_present(row, COLUMN_CANDIDATES["stock_id"]))
        except Exception:
            continue

        name = str(first_present(row, COLUMN_CANDIDATES["name"], "")).strip()
        foreign = parse_number(first_present(row, COLUMN_CANDIDATES["foreign"]))
        trust = parse_number(first_present(row, COLUMN_CANDIDATES["trust"]))
        dealer = parse_number(first_present(row, COLUMN_CANDIDATES["dealer"]))
        total = parse_number(first_present(row, COLUMN_CANDIDATES["total"]))

        if pd.isna(total):
            total = sum(value for value in [foreign, trust, dealer] if pd.notna(value))

        # TWSE/TPEx public columns are usually shares, while traders discuss
        # institutional net buy in lots. Store lots in the standardized schema.
        rows.append(
            {
                "stock_id": stock_id,
                "date": clean_date(date),
                "market": normalize_market(market),
                "name": name,
                "foreign_net_buy": foreign / 1000 if pd.notna(foreign) else pd.NA,
                "investment_trust_net_buy": trust / 1000 if pd.notna(trust) else pd.NA,
                "dealer_net_buy": dealer / 1000 if pd.notna(dealer) else pd.NA,
                "total_institution_net_buy": total / 1000 if pd.notna(total) else pd.NA,
            }
        )

    df = pd.DataFrame(rows)
    if df.empty:
        raise ValueError("No usable institutional rows after normalization")

    for column in [
        "foreign_net_buy",
        "investment_trust_net_buy",
        "dealer_net_buy",
        "total_institution_net_buy",
    ]:
        df[column] = pd.to_numeric(df[column], errors="coerce").fillna(0.0)

    return df[STANDARD_COLUMNS].drop_duplicates(["stock_id", "date", "market"])
