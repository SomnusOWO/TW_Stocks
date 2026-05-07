# 臺股法人價量週線篩選器

這是一個研究用途的臺股觀察名單篩選器，使用 `yfinance` 抓日價量，並串接 TWSE T86 / TPEx 公開法人資料。策略目標不是追高或產生買進建議，而是找出法人籌碼與量能改善、但價格仍低於 5 週均線的「突破前觀察名單」。

## 安裝

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 執行

全市場：

```bash
python -m tw_stock_screener.main
```

小範圍測試：

```bash
python -m tw_stock_screener.main --tickers 2330.TW,6488.TWO,2454.TW --period 6mo
```

嚴格模式：

```bash
python -m tw_stock_screener.main --institution-mode strict
```

若公開法人資料源失敗，可建立 `tw_stock_screener/data/institutional.csv` 或以 `CONFIG["institutional_csv_path"]` 指向本地資料。欄位需包含：

```text
stock_id,date,market,name,foreign_net_buy,investment_trust_net_buy,dealer_net_buy,total_institution_net_buy
```

法人買賣超欄位單位為「張」。
