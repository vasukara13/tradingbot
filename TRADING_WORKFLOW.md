# Trading Bot Workflow and Operating Guide

## Purpose and boundaries

This project is an educational NSE equity research, backtesting, paper-trading,
and advisory tool. It has two distinct modes:

- **Simulation:** Replays historical market bars using virtual INR capital.
  It records trades, costs, holdings, P&L, and an equity curve.
- **Advisory:** Scans a selected universe and produces BUY/SELL ideas with an
  entry reference price, quantity, stop-loss, target, confidence, and rationale.
  It does **not** send orders to a broker.

It cannot guarantee profit. A backtest is evidence about one historical sample,
not a promise about the future. Losses, gaps, unavailable liquidity, changing
market regimes, data issues, and broker execution differences can all make live
results worse than the simulation.

Before using an idea with real money, confirm the signal yourself, use a
regulated broker, understand SEBI requirements, and trade only money you can
lose.

## 1. Starting the application

### Requirements

- Python 3.9 or later
- Internet connection for market data
- No broker account or API key is required for the default `yfinance` provider

From the project root:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app/dashboard.py
```

Open the address Streamlit prints, normally `http://localhost:8501`.

To stop the server, focus the terminal and press `Ctrl+C`.

For later sessions, only activate the environment and run the dashboard:

```bash
cd /Users/karav/Downloads/tradingbot
source .venv/bin/activate
streamlit run app/dashboard.py
```

## 2. Recommended first workflow

Start with a narrow, conservative configuration. It gives faster scans and
makes results easier to understand.

1. Open **Config**.
2. Set a virtual capital amount, for example `100000` INR.
3. Select `largecap` only and set `max_symbols` to 20 or 30.
4. Select `swing`, `1d`, and `ensemble`.
5. Set `risk_per_trade_pct` to `0.5` or `1.0`, `stop_loss_pct` to `5`,
   `target_pct` to `10`, and `max_alloc_pct` to `10` or `20`.
6. Click **Apply settings**.
7. Open **Backtest** and compare `ensemble`, `ma_crossover`, `rsi`, and
   `supertrend` against Buy & Hold over the same period.
8. Reject strategies with large drawdowns, unstable results, or poor performance
   after costs. Do not select a strategy solely because it had the highest return
   in one period.
9. Run **Simulation** with the selected configuration. Review trades, fees,
   drawdown, and open positions.
10. Use **Advisory** only after the strategy and risk settings have been tested.
    Treat its suggestions as a research shortlist, not an order instruction.

## 3. End-to-end trading workflow

```text
NSE price data
    |
    v
Data provider normalizes OHLCV bars
    |
    v
Indicators calculate RSI / EMA / MACD / ATR / etc.
    |
    v
Strategy creates a conviction score from -1 to +1
    |
    v
Position converter applies entry and exit thresholds
    |
    +--> Backtest: position is delayed one bar to prevent look-ahead bias
    |
    +--> Simulation: position is replayed bar-by-bar with a portfolio
    |
    +--> Advisory: current bullish symbols are ranked as possible BUY ideas
    |
    v
Risk manager calculates quantity, stop-loss, and target
    |
    v
Cost model applies slippage and Indian equity charges in simulation
    |
    v
Dashboard presents P&L, metrics, trade log, holdings, and recommendations
```

### 3.1 Market data

The default provider is `yfinance`, using Yahoo Finance NSE tickers such as
`RELIANCE.NS` and `TCS.NS`. The provider normalizes every downloaded dataset to:

```text
open, high, low, close, volume
```

Daily data works well for swing research. Yahoo Finance intraday data can be
limited and delayed, so it is not appropriate for production intraday execution.
The application caches downloads under `data/cache/` for the configured number
of minutes.

### 3.2 Indicators and scores

Strategies calculate a continuous score in the range $[-1, 1]$:

- Positive score: bullish evidence.
- Negative score: bearish evidence.
- Larger absolute score: stronger conviction.

A shared position converter uses a neutral zone (hysteresis): it enters a long
position above an entry threshold, exits below an exit threshold, and otherwise
keeps the current state. This reduces excessive trades when the signal hovers
near zero.

### 3.3 Backtest execution logic

The backtest has a deliberate anti-look-ahead rule:

```text
signal observed at bar t -> position applied at bar t + 1
```

This prevents a strategy from trading using information that only exists at the
end of the current bar. The backtest applies the strategy's exposure to the
next-bar return and deducts configured slippage plus any explicit `cost_bps`.

The backtest page can run:

- A single-stock test.
- An equal-weight universe test, splitting initial capital across valid symbols.
- A Buy & Hold benchmark for comparison.

### 3.4 Simulation execution logic

Simulation is a multi-symbol historical paper-trading replay. For each bar it:

1. Updates the latest known prices.
2. Checks each open position's stop-loss first.
3. Checks its target second.
4. Exits a position if the strategy has become neutral or bearish.
5. Sorts new bullish candidates by score.
6. Opens the highest-conviction candidates until `max_positions` is reached.
7. Uses risk-based quantity sizing and records simulated charges and slippage.
8. Records the portfolio equity for the chart.

The stop-loss receives priority if a bar crosses both the stop and target. This
is conservative but is still an approximation: a single OHLCV bar cannot reveal
the exact intrabar sequence or real order-fill price.

### 3.5 Advisory logic

Advisory downloads current history for every selected symbol, evaluates the
latest signal, and returns a BUY candidate only when:

- the strategy's target position is long, and
- its score is positive and meets the confidence filter.

Candidates are sorted by score. Quantity, stop-loss, and target are generated
from the configured capital and risk settings. The generated price is a market
reference, not a guaranteed execution price.

**Important current dashboard limitation:** the Advisory page does not yet have
an input for your existing real holdings. Its SELL section is only populated
when code calls `Advisor.recommend(..., current_holdings=...)`. The dashboard
therefore currently serves as a BUY shortlist, not a complete personal
portfolio exit manager.

### 3.6 Implementation-level execution walkthrough

This section maps the user-facing flow to the modules that actually run. It is
the complete current execution path, not an intended future design.

#### Application startup and configuration state

1. The command `streamlit run app/dashboard.py` starts Streamlit and renders
  [app/dashboard.py](app/dashboard.py).
2. Every dashboard page imports [app/common.py](app/common.py), which makes the
  project root importable and calls `get_config()` when it needs settings.
3. The first `get_config()` call loads [config.yaml](config.yaml) through
  [src/config.py](src/config.py), producing a typed `Config` object.
4. That object is stored in `st.session_state["config"]`. The Config page edits
  the same in-memory object and **Apply settings** stores it back in session
  state.
5. The change applies to other pages in the current browser session, but it
  does not write the values back into `config.yaml`. To make a setting the
  default after restarting the dashboard, edit `config.yaml` directly.

#### Universe construction and data retrieval

When Backtest, Simulation, or Advisory needs symbols, it calls
`current_symbols(cfg)` in [app/common.py](app/common.py). That calls
`get_universe()` in [src/data/universe.py](src/data/universe.py), which:

1. Takes the selected `largecap`, `midcap`, and/or `smallcap` lists.
2. Adds any custom Yahoo tickers entered in Config.
3. Removes duplicates while preserving the order.
4. Applies `max_symbols` as the final cap.

`build_provider(cfg)` then calls the provider factory in
[src/data/provider.py](src/data/provider.py). With the default `yfinance`
provider, the exact history flow is:

```text
symbol + interval + lookback
   -> cache lookup in data/cache/
   -> yfinance download when cache is absent/stale
   -> flatten yfinance MultiIndex columns when needed
   -> rename columns to lowercase
   -> keep open/high/low/close/volume only
   -> convert values to numeric, remove invalid rows and duplicate timestamps
   -> sort by time and cache the normalized DataFrame
```

For intraday requests, the provider clamps the lookback to Yahoo's approximate
availability limits: 7 days for `1m`, 60 days for `5m`, `15m`, and `30m`, and
730 days for `1h`. A symbol that cannot be downloaded is skipped by
multi-symbol calls instead of failing the whole scan.

#### Signal calculation and state transition

All strategies inherit from `Strategy` in
[src/strategies/base.py](src/strategies/base.py). The engine calls
`strategy.score(df)` to obtain one score per OHLCV bar. The base class then
converts it into an exposure state:

```text
score >= entry_threshold  -> state = +1 (long)
score <= exit_threshold   -> state =  0 (exit, because strategies are long-only)
otherwise                 -> keep prior state
```

The default base thresholds are `+0.20` to enter and `-0.20` to exit. The
ensemble uses `+0.15` and `-0.15`. A state transition between the final two bars
determines the displayed action:

```text
previous state 0, current state +1 -> BUY
previous state +1, current state 0 -> SELL
unchanged state                    -> HOLD
```

This distinction matters: an Advisory row can be bullish while its action is
`HOLD` because the strategy is already long; it is still a candidate under the
current advisory logic if its score is positive.

#### Exact Backtest button flow

Clicking **Run backtest** in [app/pages/4_Backtest.py](app/pages/4_Backtest.py)
does the following:

1. Builds a provider and downloads history for either one selected symbol or
  every selected symbol.
2. Builds one fresh strategy instance per test/symbol.
3. Calls `run_backtest()` for one symbol or `run_backtest_universe()` for an
  equal-weight portfolio.
4. `run_backtest()` generates target positions, then shifts the entire position
  series by one bar. A signal generated at a daily close therefore only earns
  or loses return starting on the following daily bar.
5. It calculates `close.pct_change()`, multiplies it by the shifted position,
  subtracts turnover cost, compounds returns into equity, and reconstructs
  closed round trips for trade metrics.
6. The page saves results in Streamlit session state and plots the equity curves
  with Plotly.

The Backtest engine is vectorized and uses a simplified cost deduction:

$$
	ext{cost per unit of turnover} =
\frac{\text{cost\_bps} + \text{slippage\_bps}}{10{,}000}
$$

The dashboard currently supplies `slippage_bps`; it does **not** pass the full
Indian brokerage/STT/GST cost model to the Backtest engine. Simulation is the
mode that uses the fuller `CostModel`. Treat Backtest results as a useful signal
comparison, not an exact broker-contract-note calculation.

For a whole-universe backtest, each valid symbol receives an equal portion of
initial capital. Individual equity curves are aligned to a shared time index,
forward-filled across missing dates, and summed into the portfolio curve.

#### Exact Simulation button flow

Clicking **Run simulation** in [app/pages/2_Simulation.py](app/pages/2_Simulation.py)
does the following:

1. Builds `SimulationEngine(config, provider, strategy)`.
2. Converts config values into `RiskParams`, constructs `CostModel`, and starts
  a fresh `Portfolio` with `capital` as cash.
3. Downloads data for all selected symbols and discards symbols with 60 bars or
  fewer.
4. Calculates each symbol's positions and scores, then shifts both by one bar
  before replay. This prevents an entry from acting on the same bar that
  created its signal.
5. Creates a sorted union of timestamps across symbols and skips the first 60
  timestamps as indicator warmup.
6. At every remaining timestamp, updates the last price of every symbol that
  has a bar, processes exits, processes entries, and records portfolio equity.

The exit/entry order is deliberately fixed:

```text
For each existing position:
   1. if bar low <= stop-loss: sell at stop-loss, reason = stop-loss
   2. else if bar high >= target: sell at target, reason = target
   3. else if shifted strategy position <= 0: sell at current close, reason = signal

For each symbol not held:
   4. keep only shifted bullish candidates
   5. rank them by shifted score, highest first
   6. buy until max_positions or cash/risk cap prevents another position
```

The simulator uses close prices as order references. `Portfolio.buy()` applies
unfavourable buy slippage, calculates charges, checks that cash covers price
plus charges, reduces cash, and records a buy trade. `Portfolio.sell()` applies
unfavourable sell slippage, deducts charges, increases cash, realizes P&L, and
records the reason. At every point:

$$
	ext{equity} = \text{cash} + \sum(\text{position quantity} \times \text{latest price})
$$

At the end, Simulation returns its equity curve, metric dictionary, portfolio
summary, order-leg trade log, and holdings DataFrame to the page. The page keeps
that result in `st.session_state["sim_result"]` until it is cleared or replaced
by another run.

#### Exact Advisory button flow

Clicking **Scan now** in [app/pages/3_Advisory.py](app/pages/3_Advisory.py)
does the following:

1. Builds `Advisor(config, provider, strategy)`.
2. Downloads available history for every selected symbol.
3. Skips symbols with fewer than 60 bars.
4. Calls `strategy.latest(df)` for every remaining symbol.
5. Adds a BUY recommendation only if the latest target position is long and the
  score is positive and at least the confidence filter value.
6. Calculates quantity, stop-loss, and target from configured capital and risk.
7. Sorts recommendations from highest to lowest score and renders the table.

The page stores the result in `st.session_state["advisory"]`. It neither calls
`Portfolio.buy()` nor accesses a broker. No live order is placed anywhere in
this flow.

#### Live-step code versus dashboard behavior

`SimulationEngine.step_live()` exists in
[src/simulation/paper_engine.py](src/simulation/paper_engine.py). It can fetch
latest prices, check open paper positions, and make a single buy/sell simulation
step. The current Streamlit dashboard does **not** schedule or call this method,
does not persist its portfolio across restarts, and has no true realtime loop.
The dashboard's Simulation page is historical replay, not a continuously
running market-hours paper account.

#### Metrics and their data source

`compute_metrics()` in [src/backtest/metrics.py](src/backtest/metrics.py) takes
an equity series and returns:

- Total return: final equity divided by initial equity, minus one.
- CAGR: annualized compounded return using the configured bars per year.
- Sharpe: mean periodic return divided by total-return volatility, annualized.
- Sortino: mean periodic return divided by downside volatility, annualized.
- Maximum drawdown: worst percentage fall from the equity high-water mark.
- Volatility: annualized standard deviation of periodic returns.
- Win rate and profit factor: computed only from completed trade records.

An open position contributes to equity and total return, but not to the
completed-trade win rate or profit factor until it closes.

#### Module responsibility map

| Module or package | Current responsibility |
| --- | --- |
| `app/` | Streamlit pages, session-state results, tables, and Plotly charts |
| `src/config.py` | YAML/default configuration loaded into dataclasses |
| `src/data/` | Universe lists, cache, provider abstraction, Yahoo download, Angel One scaffold |
| `src/indicators/` | Vectorized EMA, SMA, RSI, MACD, Bollinger, ATR, Supertrend, VWAP, and momentum helpers |
| `src/strategies/` | Score-producing strategy classes, position conversion, ensemble, registry |
| `src/backtest/` | Vectorized single/universe historical backtests and metrics |
| `src/portfolio/` | Positions, cash/P&L accounting, risk sizing, slippage, and approximate charges |
| `src/simulation/` | Bar-by-bar historical paper replay plus unused one-step live-paper method |
| `src/advisory/` | Ranked BUY/SELL recommendations and text formatting |
| `tests/` | Offline synthetic-data unit/integration tests and headless page smoke tests |

## 4. Dashboard guide

### Config

Config settings are held for the current Streamlit session. Use **Apply
settings** after changing values, then rerun Backtest, Simulation, or Advisory.
The file [config.yaml](config.yaml) supplies startup defaults.

| Setting | What it controls | Conservative starting point |
| --- | --- | --- |
| `capital` | Virtual starting capital and advisory sizing base | `100000` |
| `segments` | Large, mid, and/or small-cap symbol lists | `largecap` |
| `max_symbols` | Maximum number of stocks to scan | `20` to `30` |
| `interval` | Bar size used by signals and tests | `1d` for swing |
| `lookback_days` | History downloaded | `730` |
| `strategy.name` | Strategy to run | `ensemble` initially |
| `risk_per_trade_pct` | Capital risked if stop is hit | `0.5` to `1.0` |
| `stop_loss_pct` | Distance from entry to stop | `5.0` |
| `target_pct` | Distance from entry to target | `10.0` |
| `max_positions` | Concurrent holdings cap | `5` to `10` |
| `max_alloc_pct` | Maximum capital allocation to one stock | `10` to `20` |
| `slippage_bps` | Simulated fill degradation | `5` or more |
| `segment` | Delivery or intraday charge model | `delivery` for swing |

### Backtest

Use this page to decide which strategy merits further research.

1. Select a strategy or several strategies.
2. Select a single symbol or the whole universe.
3. Run the backtest.
4. Compare the equity chart with Buy & Hold.
5. Inspect metrics and repeat using a different history length, time period,
   interval, and universe.

A strategy that only works for one symbol, one date range, or one parameter set
is likely overfit and should not be trusted.

### Simulation

Use this page to see a fuller portfolio implementation of the strategy.

- **Total equity / total P&L:** Ending virtual account value and return.
- **Realized / unrealized P&L:** Closed-trade outcome versus value change of
  currently open holdings.
- **Fees paid:** Simulated charges already deducted from cash.
- **CAGR, Sharpe, max drawdown, win rate:** Risk and consistency diagnostics.
- **Open holdings:** Current simulated positions, average price, LTP, stop,
  target, and P&L.
- **Recent trades:** Buy and sell records, including charges and exit reason.

### Advisory

Use this page after configuring the same strategy and capital you have tested.
For each row:

- **Price:** Latest market reference price.
- **Qty:** Suggested units based on the risk-sizing formula.
- **Investment:** Approximate capital required before charges.
- **Stop-Loss / Target:** Precomputed exit levels.
- **Confidence / Rationale:** Strategy score and its indicator explanation.
- **Fresh:** Indicates a new BUY state on the most recent bar.

Do not blindly submit all rows. Check liquidity, corporate actions, news, price
gaps, your existing exposures, and whether the market is open.

## 5. Strategies

| Strategy | Style | Main signal | Better suited to | Main weakness |
| --- | --- | --- | --- | --- |
| `ma_crossover` | Trend following | EMA fast/slow relationship | Sustained trends | Whipsaws in ranges |
| `macd` | Trend/momentum | MACD histogram | Medium-term momentum | Late entries/exits |
| `supertrend` | Trend following | ATR-based direction | Volatile, trending names | Reversals in choppy markets |
| `momentum` | Trend following | Rate of change plus long-MA filter | Persistent leaders | Sudden trend reversals |
| `rsi` | Mean reversion | Oversold/overbought RSI | Range-bound liquid stocks | Can keep buying a falling trend |
| `bollinger` | Mean reversion | Position within bands | Stable range regimes | Bands can be ridden during breakouts |
| `vwap` | Intraday trend | Price relative to VWAP | Intraday, liquid names | Not meaningful with daily bars |
| `ensemble` | Combined | Weighted average of six strategies | General research starting point | Can dilute a strong single-regime signal |

The default ensemble combines MA crossover, MACD, Supertrend, Momentum, RSI,
and Bollinger. Trend members have weight `1.0`; RSI and Bollinger each have
weight `0.75`. The ensemble enters above score `+0.15` and exits below `-0.15`.

### Selecting a strategy

There is no globally best strategy. Select by market behavior:

- In a persistent uptrend, compare `ma_crossover`, `supertrend`, and `momentum`.
- In a sideways large-cap market, compare `rsi` and `bollinger`.
- For a general, less opinionated starting point, test `ensemble`.
- For intraday research, use `vwap` only with intraday bars and sufficiently
  current, liquid data.

Use out-of-sample validation: choose parameters on an older period, then check
them once on a later untouched period. Do not keep modifying parameters until
the entire historical result looks perfect.

## 6. Position sizing, risk, and costs

### Quantity formula

The application calculates quantity by taking the smallest of three caps:

$$
\text{quantity} = \left\lfloor
\min\left(
\frac{\text{capital} \times \text{risk\%}}{\text{entry price} \times \text{stop-loss\%}},
\frac{\text{capital} \times \text{max allocation\%}}{\text{entry price}},
\frac{\text{available cash}}{\text{entry price}}
\right)
\right\rfloor
$$

Example: capital = Rs. 100,000, risk = 1%, entry = Rs. 100, stop = 5%, and max
allocation = 20%.

- Risk amount = Rs. 1,000.
- Loss per unit at stop = Rs. 5.
- Risk-based quantity = 200.
- Allocation-based quantity = 200.
- Suggested quantity = 200 units, before accounting for order charges.

This does not guarantee the loss stays at 1%. A stock can gap below the stop and
slippage can make the exit worse.

### Costs included in simulation

The simulated cost model approximates a discount broker's charges:

- Delivery: STT both on buy and sell, buy-side stamp duty, exchange transaction
  charge, SEBI charge, and GST.
- Intraday: broker charge up to the configured cap, sell-side STT, buy-side
  stamp duty, exchange transaction charge, SEBI charge, and GST.
- Slippage: buys fill above the displayed price and sells below it by the
  configured basis points.

These are approximations, not your broker's official contract note. Use a higher
slippage value when testing less-liquid mid- or small-cap stocks.

### Current configuration gaps

The following settings exist in `config.yaml` but are not yet enforced by the
paper-trading or live-step engine:

- `trailing_stop_pct`
- `daily_loss_limit_pct`

Do not rely on these as safety controls until they are implemented and tested.
The currently enforced controls are stop-loss, fixed target, maximum concurrent
positions, allocation cap, available-cash cap, and the stop/target exit order.

## 7. Improving results responsibly

The goal is not to "make the most profit" from a single backtest. The better
goal is to find a method with acceptable risk that remains useful across
multiple markets and time periods.

### A disciplined improvement loop

1. Start with a broad, liquid universe such as NIFTY large caps.
2. Run baseline backtests with default settings.
3. Compare more than one strategy and Buy & Hold.
4. Test several non-overlapping windows: bullish, bearish, and sideways periods.
5. Include realistic slippage and costs; make them stricter for small caps.
6. Prefer stable metrics over peak return: positive returns, manageable drawdown,
   reasonable Sharpe/Sortino, and enough trades to be meaningful.
7. Keep an untouched final period as an out-of-sample test.
8. Paper trade before considering any manual real-money use.
9. Change only one input at a time and record the result.

### What not to do

- Do not optimize every parameter until the historical chart is perfect.
- Do not judge a strategy from a single stock or a single year.
- Do not ignore fees, slippage, liquidity, taxes, and price gaps.
- Do not use a larger position because a strategy had a recent winning streak.
- Do not assume the advisory score is a probability of profit.
- Do not use intraday strategies with delayed data for time-sensitive trading.

### Practical optimization ideas

- Test large, mid, and small caps separately; their volatility and liquidity are
  different.
- Test one strategy per market regime, then compare its risk-adjusted results.
- Lower `max_alloc_pct` to reduce single-stock concentration.
- Use a smaller `risk_per_trade_pct` before increasing capital.
- Require a higher Advisory confidence filter to reduce the number of ideas;
  then verify whether the remaining trades actually improve out-of-sample.
- Keep parameters simple. Fewer degrees of freedom usually means less overfit.

## 8. How to modify the bot

### Change startup defaults

Edit [config.yaml](config.yaml), then restart the application. Typical examples:

```yaml
capital: 250000

data:
  interval: 1d
  lookback_days: 1095

universe:
  segments: [largecap, midcap]
  max_symbols: 50

strategy:
  name: supertrend

risk:
  risk_per_trade_pct: 0.5
  stop_loss_pct: 4.0
  target_pct: 8.0
  max_positions: 8
  max_alloc_pct: 12.5
```

### Change the stocks scanned

- Edit the curated lists in [src/data/universe.py](src/data/universe.py).
- Or add Yahoo Finance-format symbols in the Config page, such as
  `RELIANCE.NS, TATAMOTORS.NS`.
- Use liquid symbols first. Data quality and executable prices matter more than
  universe size.

### Change a strategy's defaults

Each strategy has a constructor in [src/strategies](src/strategies). For
example, `MACrossoverStrategy` is in
[src/strategies/ma_crossover.py](src/strategies/ma_crossover.py) and defines
its default fast and slow EMA periods.

The strategy registry is [src/strategies/registry.py](src/strategies/registry.py).
To add a completely new strategy:

1. Add a module that subclasses `Strategy` from
   [src/strategies/base.py](src/strategies/base.py).
2. Implement `score(df)` to return a pandas Series in $[-1, 1]$.
3. Optionally implement `indicator_snapshot()` and `_rationale()` for dashboard
   explanations.
4. Register the class in `_REGISTRY` in
   [src/strategies/registry.py](src/strategies/registry.py).
5. Add focused tests in `tests/`.
6. Backtest the new strategy across multiple conditions before using it.

**Implementation note:** `strategy.params` is present in `config.yaml`, but the
current dashboard constructs a strategy from its name only. Editing
`strategy.params` alone therefore does not yet modify dashboard strategy
behavior. Change the constructor defaults or update the dashboard builder to
pass `cfg.strategy.params` when parameter configuration is needed.

### Change portfolio/risk behavior

- Position sizing: [src/portfolio/risk.py](src/portfolio/risk.py)
- Brokerage, taxes, and slippage: [src/portfolio/broker_sim.py](src/portfolio/broker_sim.py)
- Cash, holdings, and P&L accounting: [src/portfolio/portfolio.py](src/portfolio/portfolio.py)
- Simulation event order: [src/simulation/paper_engine.py](src/simulation/paper_engine.py)

Any changes here affect reported P&L. Add or update tests first, and re-run the
entire test suite before trusting results.

### Upgrade the data provider

The provider abstraction is in [src/data/provider.py](src/data/provider.py).
The default is [src/data/yfinance_provider.py](src/data/yfinance_provider.py).
An Angel One scaffold exists in
[src/data/angelone_provider.py](src/data/angelone_provider.py), but it has
`NotImplementedError` placeholders for instrument-token lookup and candle/LTP
calls. It is not a completed realtime integration.

## 9. Testing and validation

### Run the suite

```bash
source .venv/bin/activate
pytest -q
```

The test suite is intentionally offline. It uses deterministic synthetic OHLCV
data rather than relying on live price downloads. It covers:

- Indicator calculations and bounds.
- Strategy score and position validity.
- Score-to-position hysteresis.
- Portfolio cash, P&L, charges, and sizing.
- No-look-ahead backtest shifting.
- Backtest metric coverage and universe aggregation.
- Simulation replay and advisory logic.
- Headless rendering of every Streamlit page.

Run a syntax check as well after code changes:

```bash
python -m compileall -q src app conftest.py tests
```

### Manual acceptance checks

After changing code or strategy logic:

1. Run `pytest -q`.
2. Start the dashboard.
3. Run a one-symbol backtest and verify an equity chart and metrics appear.
4. Run a small-universe simulation and inspect each trade's entry, exit, fees,
   stop, and target.
5. Run Advisory and verify all BUY rows have a positive score, a positive
   quantity, `stop-loss < price < target`, and an understandable rationale.
6. Compare results with different lookback periods and higher slippage.

## 10. Known limitations and safe next improvements

Current limitations:

- No broker order placement; this is intentional.
- Default market data may be delayed and limited for intraday use.
- The Angel One provider is a scaffold, not a finished connection.
- Advisory does not track live personal holdings through the dashboard.
- Trailing stops and daily loss limits are configured but not enforced.
- No corporate-action, dividend, split, or survivorship-bias adjustment.
- No exchange calendar that is guaranteed complete for every NSE holiday.

Strong next engineering improvements:

1. Implement and test trailing-stop and daily-loss enforcement.
2. Add persistent paper-portfolio storage so a session survives a restart.
3. Add holdings import/manual holdings entry to Advisory for exit suggestions.
4. Complete an authenticated realtime data provider with token lookup, retry,
   rate limiting, and websocket handling.
5. Add walk-forward and out-of-sample evaluation reports.
6. Add configurable strategy parameters in the dashboard and validation against
   overfitting.
7. Add Telegram or email notifications for advisory alerts.

Do not add automatic real-order execution until paper results are stable,
monitoring and safety controls are implemented, broker API behavior is tested,
and legal/regulatory requirements have been reviewed.

## 11. Useful commands

```bash
# Activate the environment
source .venv/bin/activate

# Start the dashboard
streamlit run app/dashboard.py

# Run all tests
pytest -q

# Check syntax
python -m compileall -q src app conftest.py tests

# Clear downloaded cache (optional; forces fresh downloads)
rm -rf data/cache
```

## Final checklist before manually acting on an advisory idea

- Is the market open and the displayed price current enough for the decision?
- Does the symbol have sufficient liquidity for the suggested quantity?
- Does the strategy pass backtests across several independent time windows?
- Is the simulated maximum drawdown acceptable to you?
- Are costs and slippage stricter than you expect in real execution?
- Does the proposed quantity respect your own risk limit and existing exposure?
- Have you checked recent company news, results, corporate actions, and broader
  market conditions?
- Can you accept the full loss if the stop is crossed through by a gap?

If any answer is no, do not treat the alert as a trade instruction.
