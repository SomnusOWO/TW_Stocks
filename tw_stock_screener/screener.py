from __future__ import annotations

import pandas as pd

from tw_stock_screener.indicators import calculate_indicators
from tw_stock_screener.scoring import score_stocks
from tw_stock_screener.utils import market_from_ticker, ticker_to_stock_id


OUTPUT_COLUMNS = [
    "stock_id",
    "ticker",
    "name",
    "market",
    "close",
    "volume",
    "turnover",
    "avg_volume_20d",
    "volume_ratio_20d",
    "volume_percentile_60d",
    "weekly_ma_5",
    "distance_to_weekly_ma",
    "foreign_net_buy_1d",
    "investment_trust_net_buy_1d",
    "dealer_net_buy_1d",
    "total_institution_net_buy_1d",
    "foreign_net_buy_5d",
    "investment_trust_net_buy_5d",
    "dealer_net_buy_5d",
    "total_institution_net_buy_5d",
    "return_5d",
    "return_20d",
    "high_20d",
    "low_60d",
    "score",
    "signal_reason",
]


def _institution_snapshot(
    institutional_data: pd.DataFrame,
    stock_id: str,
    market: str,
    latest_price_date: pd.Timestamp,
) -> dict[str, object] | None:
    if institutional_data.empty:
        return None

    df = institutional_data.copy()
    df["date"] = pd.to_datetime(df["date"]).dt.normalize()
    target = df[
        (df["stock_id"] == stock_id)
        & (df["market"].str.upper() == market)
        & (df["date"] <= latest_price_date.normalize())
    ].sort_values("date")

    if target.empty:
        return None

    target = target.drop_duplicates("date", keep="last").tail(5)
    if len(target) < 5:
        return None

    latest = target.iloc[-1]
    sums = target[
        [
            "foreign_net_buy",
            "investment_trust_net_buy",
            "dealer_net_buy",
            "total_institution_net_buy",
        ]
    ].sum(numeric_only=True)

    return {
        "institution_date": latest["date"],
        "name": latest.get("name", ""),
        "foreign_net_buy_1d": float(latest["foreign_net_buy"]),
        "investment_trust_net_buy_1d": float(latest["investment_trust_net_buy"]),
        "dealer_net_buy_1d": float(latest["dealer_net_buy"]),
        "total_institution_net_buy_1d": float(latest["total_institution_net_buy"]),
        "foreign_net_buy_5d": float(sums["foreign_net_buy"]),
        "investment_trust_net_buy_5d": float(sums["investment_trust_net_buy"]),
        "dealer_net_buy_5d": float(sums["dealer_net_buy"]),
        "total_institution_net_buy_5d": float(sums["total_institution_net_buy"]),
    }


def _passes_institution_mode(snapshot: dict[str, object], mode: str) -> bool:
    if mode == "strict":
        return (
            snapshot["foreign_net_buy_1d"] > 0
            and snapshot["investment_trust_net_buy_1d"] > 0
            and snapshot["dealer_net_buy_1d"] > 0
            and snapshot["total_institution_net_buy_5d"] > 0
        )
    if mode == "practical":
        return (
            snapshot["foreign_net_buy_1d"] > 0
            and snapshot["investment_trust_net_buy_1d"] > 0
            and snapshot["foreign_net_buy_5d"] > 0
            and snapshot["investment_trust_net_buy_5d"] > 0
            and snapshot["total_institution_net_buy_5d"] > 0
        )
    raise ValueError("institution_mode must be 'strict' or 'practical'")


def _signal_reason(row: dict[str, object]) -> str:
    turnover_yi = row["turnover"] / 100_000_000
    distance_pct = abs(row["distance_to_weekly_ma"]) * 100
    return (
        f"外資與投信近 5 日同步買超，今日量為 20 日均量 {row['volume_ratio_20d']:.1f} 倍，"
        f"成交金額 {turnover_yi:.1f} 億，價格低於 5 週均線 {distance_pct:.1f}%，"
        "尚未突破但籌碼與量能條件改善，進入突破前觀察名單。"
    )


def screen_stocks(
    price_data: dict[str, pd.DataFrame],
    institutional_data: pd.DataFrame,
    config: dict,
) -> pd.DataFrame:
    """
    套用所有選股條件，回傳符合條件的股票。

    This screener is intentionally a research watchlist, not a chase-high or
    direct buy signal. It looks for institutional accumulation, volume
    expansion, and price still below the weekly moving average, which may
    indicate pre-breakout consolidation that still requires price confirmation.
    """
    candidates: list[dict[str, object]] = []
    weekly_col = f"weekly_ma_{int(config['weekly_ma_window'])}"
    distance_low = min(config["max_distance_below_weekly_ma"], config["min_distance_below_weekly_ma"])
    distance_high = max(config["max_distance_below_weekly_ma"], config["min_distance_below_weekly_ma"])

    for ticker, raw_price in price_data.items():
        if raw_price is None or raw_price.empty or len(raw_price) < int(config["lookback_days"]):
            continue

        ticker = ticker.upper()
        stock_id = ticker_to_stock_id(ticker)
        market = market_from_ticker(ticker)
        indicators = calculate_indicators(raw_price, weekly_ma_window=int(config["weekly_ma_window"])).dropna(
            subset=["Close", "Volume"]
        )
        if indicators.empty:
            continue

        latest = indicators.iloc[-1]
        latest_date = indicators.index[-1]
        if latest["Volume"] <= 0 or pd.isna(latest.get(weekly_col)):
            continue

        inst = _institution_snapshot(institutional_data, stock_id, market, latest_date)
        if inst is None or not _passes_institution_mode(inst, config["institution_mode"]):
            continue

        volume_ok = latest["Volume"] > latest["avg_volume_20d"] * config["volume_ratio_threshold"]
        turnover_ok = latest["turnover"] > config["min_turnover"]
        percentile_ok = latest["volume_percentile_60d"] >= config["volume_percentile_threshold"]
        liquidity_ok = latest["avg_turnover_20d"] > config["min_avg_turnover_20d"]
        distance_ok = distance_low <= latest["distance_to_weekly_ma"] <= distance_high
        drawdown_ok = latest["return_20d"] > config["max_20d_drawdown"]
        candle_ok = latest["Close"] >= latest["Open"] or latest["return_1d"] > -0.03
        new_low_ok = latest["Close"] > latest["low_60d"] * config["avoid_new_low_buffer"]
        price_ok = latest["Close"] >= config["min_price"]

        if not all(
            [
                volume_ok,
                turnover_ok,
                percentile_ok,
                liquidity_ok,
                distance_ok,
                drawdown_ok,
                candle_ok,
                new_low_ok,
                price_ok,
            ]
        ):
            continue

        row = {
            "stock_id": stock_id,
            "ticker": ticker,
            "name": inst.get("name", ""),
            "market": market,
            "close": float(latest["Close"]),
            "volume": int(latest["Volume"]),
            "turnover": float(latest["turnover"]),
            "avg_volume_20d": float(latest["avg_volume_20d"]),
            "volume_ratio_20d": float(latest["volume_ratio_20d"]),
            "volume_percentile_60d": float(latest["volume_percentile_60d"]),
            "weekly_ma_5": float(latest[weekly_col]),
            "distance_to_weekly_ma": float(latest["distance_to_weekly_ma"]),
            "return_5d": float(latest["return_5d"]),
            "return_20d": float(latest["return_20d"]),
            "high_20d": float(latest["high_20d"]),
            "low_60d": float(latest["low_60d"]),
            **inst,
        }
        row["signal_reason"] = _signal_reason(row)
        candidates.append(row)

    screened = pd.DataFrame(candidates)
    if screened.empty:
        return pd.DataFrame(columns=OUTPUT_COLUMNS)

    scored = score_stocks(screened)
    return scored.reindex(columns=OUTPUT_COLUMNS)
