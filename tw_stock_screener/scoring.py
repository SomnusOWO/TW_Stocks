from __future__ import annotations

import numpy as np
import pandas as pd


def _rank01(series: pd.Series) -> pd.Series:
    numeric = pd.to_numeric(series, errors="coerce").replace([np.inf, -np.inf], np.nan)
    if numeric.dropna().empty:
        return pd.Series(0.0, index=series.index)
    return numeric.rank(pct=True).fillna(0.0)


def score_stocks(screened_df: pd.DataFrame) -> pd.DataFrame:
    """
    建立 score 並排序。
    """
    if screened_df.empty:
        screened_df["score"] = pd.Series(dtype=float)
        return screened_df

    df = screened_df.copy()
    avg_volume = pd.to_numeric(df["avg_volume_20d"], errors="coerce").replace(0, np.nan)
    institution_strength = pd.to_numeric(df["total_institution_net_buy_5d"], errors="coerce") * 1000 / avg_volume
    volume_ratio = pd.to_numeric(df["volume_ratio_20d"], errors="coerce")
    turnover = np.log1p(pd.to_numeric(df["turnover"], errors="coerce"))

    distance = pd.to_numeric(df["distance_to_weekly_ma"], errors="coerce")
    normalized_distance = ((distance + 0.10) / 0.10).clip(lower=0, upper=1).fillna(0)

    # Prefer stop-falling or moderate 5-day strength; extremely sharp moves are
    # less aligned with the "pre-breakout watchlist" intent.
    return_5d = pd.to_numeric(df["return_5d"], errors="coerce")
    normalized_return = (1 - (return_5d - 0.03).abs() / 0.12).clip(lower=0, upper=1).fillna(0)

    df["normalized_total_institution_net_buy_5d"] = _rank01(institution_strength.clip(lower=0))
    df["normalized_volume_ratio_20d"] = _rank01(volume_ratio)
    df["normalized_turnover"] = _rank01(turnover)
    df["normalized_distance_to_weekly_ma"] = normalized_distance
    df["normalized_return_5d"] = normalized_return

    df["score"] = (
        0.30 * df["normalized_total_institution_net_buy_5d"]
        + 0.25 * df["normalized_volume_ratio_20d"]
        + 0.20 * df["normalized_turnover"]
        + 0.15 * df["normalized_distance_to_weekly_ma"]
        + 0.10 * df["normalized_return_5d"]
    )
    return df.sort_values("score", ascending=False).reset_index(drop=True)
