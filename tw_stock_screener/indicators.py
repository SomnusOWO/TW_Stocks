from __future__ import annotations

import pandas as pd

from tw_stock_screener.config import CONFIG


def _latest_percentile(values: pd.Series) -> float:
    if values.isna().any() or len(values) == 0:
        return float("nan")
    return float(values.rank(pct=True).iloc[-1])


def calculate_indicators(price_df: pd.DataFrame, weekly_ma_window: int | None = None) -> pd.DataFrame:
    """
    計算：
    - 20 日均量
    - 60 日量能分位數
    - 今日成交金額
    - 5 週均線
    - 價格距離週均線
    - 5 日報酬
    - 20 日報酬
    - 60 日低點
    """
    weekly_ma_window = int(weekly_ma_window or CONFIG["weekly_ma_window"])
    df = price_df.copy().sort_index()
    for column in ["Open", "High", "Low", "Close", "Volume"]:
        df[column] = pd.to_numeric(df[column], errors="coerce")

    df["turnover"] = df["Close"] * df["Volume"]
    df["avg_volume_20d"] = df["Volume"].rolling(20, min_periods=20).mean()
    df["volume_ratio_20d"] = df["Volume"] / df["avg_volume_20d"]
    df["avg_turnover_20d"] = df["turnover"].rolling(20, min_periods=20).mean()
    df["volume_percentile_60d"] = df["Volume"].rolling(60, min_periods=60).apply(_latest_percentile, raw=False)

    week_period = df.index.to_period("W-FRI")
    weekly_close = df.groupby(week_period)["Close"].last()
    weekly_ma = weekly_close.rolling(weekly_ma_window, min_periods=weekly_ma_window).mean()
    df[f"weekly_ma_{weekly_ma_window}"] = week_period.map(weekly_ma).astype(float)
    df["weekly_ma_5"] = df[f"weekly_ma_{weekly_ma_window}"]
    df["distance_to_weekly_ma"] = df["Close"] / df[f"weekly_ma_{weekly_ma_window}"] - 1

    df["return_1d"] = df["Close"] / df["Close"].shift(1) - 1
    df["return_5d"] = df["Close"] / df["Close"].shift(5) - 1
    df["return_20d"] = df["Close"] / df["Close"].shift(20) - 1
    df["high_20d"] = df["High"].rolling(20, min_periods=20).max()
    df["low_60d"] = df["Low"].rolling(60, min_periods=60).min()
    df["close_20d_ago"] = df["Close"].shift(20)
    return df
