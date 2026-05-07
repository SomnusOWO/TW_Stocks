from __future__ import annotations

import contextlib
import io
import logging

import pandas as pd

from tw_stock_screener.config import CONFIG
from tw_stock_screener.utils import market_from_ticker, normalize_stock_id, stock_id_to_ticker


def normalize_ticker(ticker: str, default_market: str = "TWSE") -> str:
    text = str(ticker).strip().upper()
    if text.endswith(".TW") or text.endswith(".TWO"):
        return text
    return stock_id_to_ticker(normalize_stock_id(text), default_market)


def _chunks(values: list[str], size: int) -> list[list[str]]:
    return [values[index : index + size] for index in range(0, len(values), size)]


def fetch_price_data(
    tickers: list[str],
    period: str = "6mo",
    *,
    batch_size: int | None = None,
) -> dict[str, pd.DataFrame]:
    """
    使用 yfinance 抓取臺股日 OHLCV。
    回傳格式：
    {
        "2330.TW": DataFrame,
        "6488.TWO": DataFrame
    }
    """
    try:
        import yfinance as yf
    except ImportError as exc:
        raise ImportError("Please install yfinance: pip install yfinance") from exc
    logging.getLogger("yfinance").setLevel(logging.CRITICAL)

    cleaned = [normalize_ticker(ticker, market_from_ticker(str(ticker))) for ticker in tickers]
    cleaned = list(dict.fromkeys(cleaned))
    if not cleaned:
        return {}

    result: dict[str, pd.DataFrame] = {}
    required = ["Open", "High", "Low", "Close", "Volume"]
    batch_size = int(batch_size or CONFIG.get("yfinance_batch_size", 80))

    # yfinance starts many internal worker threads when threads=True. Passing
    # the whole TWSE/TPEx universe at once can hit OS thread limits, so we keep
    # requests chunked and run each chunk without yfinance's thread fan-out.
    downloaded_batches: list[tuple[list[str], pd.DataFrame]] = []
    for batch in _chunks(cleaned, max(batch_size, 1)):
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                downloaded = yf.download(
                    batch,
                    period=period,
                    interval="1d",
                    group_by="ticker",
                    auto_adjust=False,
                    progress=False,
                    threads=False,
                )
        except Exception as exc:
            print(f"Price batch failed ({batch[0]}..{batch[-1]}): {exc}")
            continue
        downloaded_batches.append((batch, downloaded))

    for batch, downloaded in downloaded_batches:
        for ticker in batch:
            try:
                if isinstance(downloaded.columns, pd.MultiIndex):
                    if ticker not in downloaded.columns.get_level_values(0):
                        continue
                    df = downloaded[ticker].copy()
                else:
                    df = downloaded.copy()

                if df.empty:
                    continue

                if "Close" not in df.columns and "Adj Close" in df.columns:
                    df["Close"] = df["Adj Close"]

                missing = [column for column in required if column not in df.columns]
                if missing:
                    continue

                df = df[required].dropna(how="all")
                df.index = pd.to_datetime(df.index).tz_localize(None).normalize()
                df = df.sort_index()
                df = df[df["Close"].notna()]
                if df.empty:
                    continue

                for column in required:
                    df[column] = pd.to_numeric(df[column], errors="coerce")

                result[ticker] = df
            except Exception:
                continue

    return result
