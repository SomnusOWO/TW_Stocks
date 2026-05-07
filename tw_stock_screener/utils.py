from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Iterable

import pandas as pd


MARKET_SUFFIX = {
    "TWSE": ".TW",
    "TPEX": ".TWO",
}


def normalize_market(market: str) -> str:
    value = str(market).strip().upper()
    aliases = {
        "TW": "TWSE",
        "TSE": "TWSE",
        "上市": "TWSE",
        "OTC": "TPEX",
        "TPEx": "TPEX",
        "TWO": "TPEX",
        "上櫃": "TPEX",
    }
    return aliases.get(value, value)


def normalize_stock_id(value: object) -> str:
    text = str(value).strip().upper()
    text = re.sub(r"\.(TW|TWO)$", "", text)
    match = re.search(r"\d+", text)
    if not match:
        raise ValueError(f"Invalid stock_id: {value}")
    stock_id = match.group(0)
    return stock_id.zfill(4) if len(stock_id) < 4 else stock_id


def ticker_to_stock_id(ticker: str) -> str:
    return normalize_stock_id(ticker)


def market_from_ticker(ticker: str) -> str:
    ticker = ticker.strip().upper()
    if ticker.endswith(".TWO"):
        return "TPEX"
    return "TWSE"


def stock_id_to_ticker(stock_id: object, market: str) -> str:
    market = normalize_market(market)
    return f"{normalize_stock_id(stock_id)}{MARKET_SUFFIX[market]}"


def is_common_equity_stock_id(stock_id: object) -> bool:
    """Keep ordinary Taiwan stock codes and exclude ETF/ETN/warrant-like ids."""
    try:
        value = normalize_stock_id(stock_id)
    except ValueError:
        return False
    return bool(re.fullmatch(r"[1-9]\d{3}", value))


def ensure_output_path(path: str | Path) -> Path:
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    return output_path


def parse_number(value: object) -> float:
    if value is None:
        return math.nan
    text = str(value).strip()
    if text in {"", "--", "-", "nan", "NaN", "None"}:
        return math.nan
    text = text.replace(",", "").replace("%", "")
    text = text.replace("(", "-").replace(")", "")
    try:
        return float(text)
    except ValueError:
        return math.nan


def clean_date(value: object) -> pd.Timestamp:
    text = str(value).strip().replace("/", "-")
    if re.match(r"^\d{8}$", text):
        text = f"{text[:4]}-{text[4:6]}-{text[6:8]}"
    return pd.to_datetime(text).normalize()


def first_present(row: pd.Series, candidates: Iterable[str], default: object = math.nan) -> object:
    for name in candidates:
        if name in row and pd.notna(row[name]):
            return row[name]
    return default


def extract_table_from_exchange_json(payload: dict) -> tuple[list[str], list[list[object]]]:
    """Handle both classic TWSE/TPEX JSON and newer nested table wrappers."""
    if "fields" in payload and "data" in payload:
        return payload["fields"], payload["data"]

    tables = payload.get("tables")
    if isinstance(tables, list) and tables:
        table = tables[0]
        fields = table.get("fields") or table.get("headers") or []
        data = table.get("data") or table.get("aaData") or []
        return fields, data

    if "aaData" in payload:
        return payload.get("fields", []), payload["aaData"]

    if isinstance(payload.get("data"), list) and payload["data"] and isinstance(payload["data"][0], dict):
        rows = payload["data"]
        fields = list(rows[0].keys())
        data = [[row.get(field) for field in fields] for row in rows]
        return fields, data

    raise ValueError("Exchange payload does not contain a recognizable table")


def exchange_get_json(url: str, *, params: dict | None = None, timeout: int = 20) -> object:
    import requests

    headers = {"User-Agent": "Mozilla/5.0"}
    try:
        resp = requests.get(url, params=params, timeout=timeout, headers=headers)
    except requests.exceptions.SSLError:
        import urllib3

        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        resp = requests.get(url, params=params, timeout=timeout, headers=headers, verify=False)

    resp.raise_for_status()
    return resp.json()


def load_universe_csv(path: str | Path = "data/universe.csv", *, equities_only: bool = True) -> pd.DataFrame:
    source = Path(path)
    if not source.exists():
        raise FileNotFoundError(f"Universe CSV not found: {source}")
    df = pd.read_csv(source, dtype={"stock_id": str})
    if "ticker" not in df.columns:
        df["ticker"] = [stock_id_to_ticker(sid, mkt) for sid, mkt in zip(df["stock_id"], df["market"])]
    df["stock_id"] = df["stock_id"].map(normalize_stock_id)
    df["market"] = df["market"].map(normalize_market)
    if equities_only:
        df = df[df["stock_id"].map(is_common_equity_stock_id)]
    return df[["stock_id", "ticker", "name", "market"]].drop_duplicates("ticker")


def get_stock_universe(
    include_markets: Iterable[str] = ("TWSE", "TPEX"),
    *,
    equities_only: bool = True,
) -> pd.DataFrame:
    rows: list[dict[str, str]] = []
    markets = {normalize_market(market) for market in include_markets}

    if "TWSE" in markets:
        try:
            payload = exchange_get_json("https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL")
            for item in payload:
                stock_id = normalize_stock_id(item.get("Code") or item.get("證券代號"))
                if equities_only and not is_common_equity_stock_id(stock_id):
                    continue
                name = str(item.get("Name") or item.get("證券名稱") or "").strip()
                rows.append(
                    {
                        "stock_id": stock_id,
                        "ticker": stock_id_to_ticker(stock_id, "TWSE"),
                        "name": name,
                        "market": "TWSE",
                    }
                )
        except Exception:
            pass

    if "TPEX" in markets:
        tpex_sources = [
            "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_quotes",
            "https://www.tpex.org.tw/web/stock/aftertrading/otc_quotes_no1430/stk_wn1430.php?l=zh-tw&o=json",
        ]
        for url in tpex_sources:
            try:
                payload = exchange_get_json(url)
                if isinstance(payload, list):
                    for item in payload:
                        raw_id = (
                            item.get("SecuritiesCompanyCode")
                            or item.get("Code")
                            or item.get("代號")
                            or item.get("證券代號")
                        )
                        raw_name = item.get("CompanyName") or item.get("Name") or item.get("名稱") or ""
                        if raw_id:
                            stock_id = normalize_stock_id(raw_id)
                            if equities_only and not is_common_equity_stock_id(stock_id):
                                continue
                            rows.append(
                                {
                                    "stock_id": stock_id,
                                    "ticker": stock_id_to_ticker(stock_id, "TPEX"),
                                    "name": str(raw_name).strip(),
                                    "market": "TPEX",
                                }
                            )
                else:
                    _, data = extract_table_from_exchange_json(payload)
                    for row in data:
                        if len(row) >= 2:
                            stock_id = normalize_stock_id(row[0])
                            if equities_only and not is_common_equity_stock_id(stock_id):
                                continue
                            rows.append(
                                {
                                    "stock_id": stock_id,
                                    "ticker": stock_id_to_ticker(stock_id, "TPEX"),
                                    "name": str(row[1]).strip(),
                                    "market": "TPEX",
                                }
                            )
                if rows:
                    break
            except Exception:
                continue

    df = pd.DataFrame(rows)
    if df.empty:
        return load_universe_csv(equities_only=equities_only)

    return df.drop_duplicates(["stock_id", "market"]).sort_values(["market", "stock_id"]).reset_index(drop=True)
