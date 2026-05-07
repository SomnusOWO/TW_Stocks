from __future__ import annotations


CONFIG = {
    "weekly_ma_window": 5,
    "volume_ratio_threshold": 1.5,
    "volume_percentile_threshold": 0.8,
    "min_turnover": 300_000_000,
    "min_avg_turnover_20d": 100_000_000,
    "max_distance_below_weekly_ma": -0.10,
    "min_distance_below_weekly_ma": 0.00,
    "min_price": 10,
    "max_20d_drawdown": -0.15,
    "avoid_new_low_buffer": 1.05,
    "institution_mode": "practical",
    "lookback_days": 120,
    "price_period": "6mo",
    "yfinance_batch_size": 80,
    "equities_only": True,
    "output_path": "output/results.csv",
    "institutional_csv_path": "data/institutional.csv",
    "institutional_lookback_calendar_days": 21,
    "institutional_min_sessions": 5,
}
