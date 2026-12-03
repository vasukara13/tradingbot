# 📊 Indian Stock Market Trading Bot

A Python trading bot for NSE equities with two modes:

1. **Simulation (paper trading)** — trades multiple strategies with virtual ₹
   capital on real market data, modelling brokerage, slippage, stop-loss and
   targets, and tracks live P&L.
2. **Advisory (alerts only)** — scans your universe and tells you *what* to buy/
   sell, *how many* units, with entry, stop-loss and target. **It never places
   real orders — you do.**

A simple **Streamlit dashboard** lets you configure the virtual capital and
compare strategies and profits.

> ⚠️ **Disclaimer — read this first.** This project is for **education and
> research**. It is **not** investment advice and does **not** place real
> orders. Algorithmic trading carries real financial risk; backtested or
> simulated results **do not** guarantee future returns. If you trade real
> money, you do so at your own risk and must comply with **SEBI** regulations
> and your broker's terms. No profits are promised or implied.

---

## 🚀 Quick start

**Prerequisites:** Python 3.9+ and an internet connection (for market data).
You need **no** broker account and **no** API key to begin.

```bash
# 1. Go into the project folder
cd tradingbot

# 2. Create & activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Launch the dashboard
streamlit run app/dashboard.py
```

Your browser opens at **http://localhost:8501** — you're running. 🎉

> The first run downloads price history, so pages take a few seconds; data is
> cached afterwards. To stop the app, press `Ctrl+C` in the terminal. Next time,
> just `source .venv/bin/activate` and re-run step 4.

---

## Features

- **Simple Swing & Intraday Stock Finder** right on the home screen — pick
  **Swing** or **Intraday**, choose **NIFTY 50**, **NIFTY 500**, or **All NSE
  (~2,400+ stocks)**, enter your capital, and see ranked stocks with **Est. Net
  Profit (₹ after charges)**, **Confidence %**, **R:R**, and candlestick charts.
- **10 strategies** on a unified conviction-score framework: dedicated
  **`swing`** (EMA + 200-SMA regime + Supertrend + MACD + ADX + volume) and
  **`intraday`** (session-reset VWAP + Opening Range Breakout + fast EMA/Supertrend
  + volume surge + 15:10 IST cutoff), plus MA crossover, RSI, MACD, Bollinger,
  Supertrend, Momentum, VWAP, and **Ensemble**.
- **Full NSE equity catalog** (`data/nse_equities.csv`, auto-refreshable from
  NSE archives) with fast batched Yahoo Finance downloads and liquidity filtering.
- **Realistic costs & risk controls** — Zerodha-style brokerage, STT, exchange +
  SEBI charges, GST, stamp duty, slippage, ATR-adaptive stop-loss & targets,
  trailing stops, daily loss circuit-breaker, and 15:15 IST intraday square-off.
- **Backtesting & Paper Simulation** with no-lookahead and Buy & Hold benchmark.

## Project structure

```
tradingbot/
├─ app/                     # Streamlit dashboard
│  ├─ dashboard.py          #   home page  (run this)
│  ├─ common.py             #   shared helpers / charts
│  └─ pages/                #   Config, Simulation, Advisory, Backtest
├─ src/
│  ├─ config.py             # typed config loader (config.yaml + .env)
│  ├─ data/                 # provider interface, yfinance, angelone, universe, cache
│  ├─ indicators/           # RSI, MACD, EMA, Bollinger, ATR, Supertrend, VWAP...
│  ├─ strategies/           # base + 8 strategies + ensemble + registry
│  ├─ backtest/             # engine + metrics
│  ├─ portfolio/            # portfolio accounting, broker cost model, risk sizing
│  ├─ simulation/           # paper-trading engine (replay + live step)
│  ├─ advisory/             # recommendation engine + alert formatting
│  └─ utils/                # IST market calendar, logging
├─ tests/                   # pytest suite (offline + headless page smoke tests)
├─ config.yaml              # your settings
├─ .env.example             # secrets template (only for Angel One realtime)
└─ requirements.txt
```

## 📖 Guide: how to use it

### Your first session (about 5 minutes)

Work through the pages left-to-right in the sidebar:

1. **⚙️ Config** — set your **Virtual capital** (e.g. ₹1,00,000), choose
   **segments** (start with `largecap`), leave **strategy = ensemble**, then
   click **💾 Apply settings**.
2. **🧪 Backtest** — select `ensemble` (add more to compare), scope
   **Whole universe**, click **▶️ Run backtest**. Read the equity curves and the
   metrics table *vs* **Buy & Hold** — this tells you if a strategy is worth
   trusting.
3. **📈 Simulation** — click **▶️ Run simulation** to paper-trade that strategy
   bar-by-bar with your virtual money. Review total P&L, the equity curve, open
   holdings and the trade log.
4. **🔔 Advisory** — click **🔍 Scan now** to get today's ranked buy/sell ideas
   with suggested quantity, stop-loss and target. These are the actions *you*
   would take in your own broker account.

### Page-by-page reference

**⚙️ Config — the control center.** Every other page uses these settings.
- *Virtual capital* — starting money (₹); also the base for position sizing.
- *Segments / max symbols / custom tickers* — which stocks get scanned.
- *Data provider / interval / style* — free `yfinance` vs realtime `angelone`;
  daily vs intraday bars; swing vs intraday.
- *Strategy* — pick one (`ensemble` blends all of them).
- *Risk* — risk per trade, stop-loss %, target %, max positions, max allocation
  per stock.
- *Costs* — delivery/intraday, slippage and brokerage, for realistic P&L.
- Click **💾 Apply settings** to save them for the session.

**🧪 Backtest — validate before you trust.**
- Compare one or more strategies on real history.
- Scope = whole universe (equal-weight) or a single stock.
- Output: equity curves (including a Buy & Hold benchmark) and a metrics table.
- Prefer strategies with a **higher Sharpe and smaller max drawdown** — not just
  the biggest headline return.

**📈 Simulation — paper trade with virtual money.**
- Runs the chosen strategy bar-by-bar, applying position sizing, stop-loss,
  targets and realistic costs.
- Shows total equity & P&L, CAGR, Sharpe, max drawdown, win rate, the equity
  curve, open holdings and recent trades.

**🔔 Advisory — what to do now (alerts only).**
- Ranks **buy** ideas (quantity, entry, stop-loss, target, confidence) and
  **sell/exit** ideas across your universe.
- Open the expander to copy a plain-text alert. **You place the orders
  yourself** — the bot never trades for you.

### Tips

- The most robust starting combo: `largecap` + `swing` + `ensemble` + `1d`.
- Fewer symbols = faster scans.
- After changing anything on **Config → Apply**, re-run the page you're viewing.
- Always **Backtest first**; only rely on a strategy that holds up on history.
- Markets are closed on weekends/holidays — Advisory still works on the latest
  available data.

## Configuration

Edit [config.yaml](config.yaml) or change everything live on the Config page.
Key settings: `capital`, `universe.segments`, `strategy.name`, `risk.*`,
`costs.*`, `data.interval` and `trading.style` (swing/intraday).

## Strategies (quick reference)

| Name | Type | Idea |
|------|------|------|
| `swing` | Swing (recommended) | EMA20/50 + 200-SMA regime + Supertrend + MACD + ADX + volume |
| `intraday` | Intraday (recommended) | Session VWAP + Opening Range Breakout + EMA9/21 + Supertrend + volume |
| `ensemble` | Blend | Weighted average of classic trend + mean-reversion strategies |
| `ma_crossover` | Trend | Fast EMA vs slow EMA |
| `macd` | Trend/Momentum | MACD histogram strength |
| `supertrend` | Trend | ATR-based trend direction |
| `momentum` | Trend | Rate-of-change with long-MA filter |
| `rsi` | Mean-reversion | Buy oversold, exit on recovery |
| `bollinger` | Mean-reversion | Buy near lower band, exit toward mean |
| `vwap` | Intraday trend | Price vs session-reset VWAP |

Each strategy emits a conviction score in [-1, 1]; a shared converter turns
scores into positions with a neutral hysteresis band to reduce churn.

## Upgrading to realtime data (Angel One SmartAPI)

The default yfinance data is free but delayed ~15 min. For realtime:

1. Open a free Angel One demat account and create SmartAPI credentials.
2. `cp .env.example .env` and fill in `ANGELONE_*` values.
3. `pip install smartapi-python pyotp websocket-client`
4. Set `data.provider: angelone` in `config.yaml`, and finish the two
   `NotImplementedError` stubs in
   [src/data/angelone_provider.py](src/data/angelone_provider.py).

## Testing

```bash
pytest -q
```

The suite is offline (uses synthetic data) and includes headless smoke tests
that render every dashboard page without a browser.

## Limitations & roadmap

- Advisory is **alerts only** by design (no auto-execution).
- yfinance intraday is delayed; use Angel One for true realtime.
- Universe lists are curated samples — extend them in
  [src/data/universe.py](src/data/universe.py) or via `universe.custom`.
- Possible next steps: Telegram alerts, walk-forward optimization, true
  websocket ticks, F&O strategies, and (with care) broker order execution.

---

**Trade responsibly. Never risk money you can't afford to lose.**
