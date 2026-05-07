from __future__ import annotations

import argparse
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from tw_stock_screener.config import CONFIG
from tw_stock_screener.data_sources import fetch_institutional_data
from tw_stock_screener.data_sources.price_yfinance import fetch_price_data, normalize_ticker
from tw_stock_screener.screener import screen_stocks
from tw_stock_screener.utils import ensure_output_path, get_stock_universe, market_from_ticker, normalize_market


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Taiwan institutional + price/volume pre-breakout screener")
    parser.add_argument("--date", default=None, help="End date, YYYY-MM-DD. Default: today in Asia/Taipei.")
    parser.add_argument("--tickers", default=None, help="Comma separated tickers, e.g. 2330.TW,6488.TWO.")
    parser.add_argument("--markets", default="TWSE,TPEX", help="Comma separated markets: TWSE,TPEX.")
    parser.add_argument("--period", default=CONFIG["price_period"], help="yfinance period, e.g. 6mo, 1y.")
    parser.add_argument("--institution-mode", choices=["practical", "strict"], default=CONFIG["institution_mode"])
    parser.add_argument("--output-path", default=CONFIG["output_path"])
    parser.add_argument("--limit", type=int, default=None, help="Optional limit for quick tests.")
    parser.add_argument(
        "--include-non-equity",
        action="store_true",
        help="Also scan ETFs/ETNs and other non-four-digit symbols. Default scans ordinary stocks only.",
    )
    return parser.parse_args()


def _default_date() -> str:
    return datetime.now(ZoneInfo("Asia/Taipei")).date().isoformat()


def _resolve_tickers(args: argparse.Namespace) -> list[str]:
    if args.tickers:
        return [normalize_ticker(item.strip()) for item in args.tickers.split(",") if item.strip()]

    markets = [normalize_market(item) for item in args.markets.split(",") if item.strip()]
    universe = get_stock_universe(markets, equities_only=not args.include_non_equity)
    if args.limit:
        universe = universe.head(args.limit)
    return universe["ticker"].tolist()


def fetch_recent_institutional_data(end_date: str, markets: list[str], config: dict) -> pd.DataFrame:
    end = datetime.strptime(end_date, "%Y-%m-%d").date()
    frames: list[pd.DataFrame] = []
    sessions_seen: dict[str, set[pd.Timestamp]] = {market: set() for market in markets}

    for offset in range(int(config["institutional_lookback_calendar_days"])):
        query_date = end - timedelta(days=offset)
        if query_date.weekday() >= 5:
            continue

        for market in markets:
            if len(sessions_seen[market]) >= int(config["institutional_min_sessions"]):
                continue
            try:
                df = fetch_institutional_data(
                    query_date.isoformat(),
                    market,
                    csv_path=config["institutional_csv_path"],
                    allow_rollback=False,
                )
            except Exception:
                continue
            if df.empty:
                continue
            date_value = pd.to_datetime(df["date"].iloc[0]).normalize()
            if date_value in sessions_seen[market]:
                continue
            sessions_seen[market].add(date_value)
            frames.append(df)

        if all(len(sessions_seen[market]) >= int(config["institutional_min_sessions"]) for market in markets):
            break

    if not frames:
        raise RuntimeError("Unable to fetch recent institutional data from online sources or CSV fallback.")
    return pd.concat(frames, ignore_index=True).drop_duplicates(["stock_id", "date", "market"])


def main() -> None:
    args = parse_args()
    config = CONFIG.copy()
    config["institution_mode"] = args.institution_mode
    config["output_path"] = args.output_path

    end_date = args.date or _default_date()
    tickers = _resolve_tickers(args)
    markets = sorted({market_from_ticker(ticker) for ticker in tickers})

    print(f"Price tickers: {len(tickers)}")
    price_data = fetch_price_data(tickers, period=args.period)
    print(f"Price data loaded: {len(price_data)}")

    institutional_data = fetch_recent_institutional_data(end_date, markets, config)
    print(
        "Institutional sessions loaded:",
        institutional_data.groupby("market")["date"].nunique().to_dict(),
    )

    results = screen_stocks(price_data, institutional_data, config)
    output_path = ensure_output_path(Path(config["output_path"]))
    results.to_csv(output_path, index=False, encoding="utf-8-sig")

    print(f"符合條件股票數量: {len(results)}")
    print(f"完整結果 CSV: {output_path}")
    if results.empty:
        print("Top 20 股票表格: 無符合條件股票")
    else:
        display_cols = [
            "stock_id",
            "ticker",
            "name",
            "market",
            "close",
            "volume_ratio_20d",
            "turnover",
            "distance_to_weekly_ma",
            "foreign_net_buy_5d",
            "investment_trust_net_buy_5d",
            "score",
            "signal_reason",
        ]
        print("Top 20 股票表格:")
        print(results[display_cols].head(20).to_string(index=False))


if __name__ == "__main__":
    main()
