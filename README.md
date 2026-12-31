# PulseDesk | NIFTY 50

PulseDesk is a fullscreen Python and Tkinter desktop app for researching the 50 stocks in India's NIFTY 50 index. Search the watchlist, compare price returns, inspect daily candles and keep a local portfolio and trading journal.

**Try the demo on Windows** — Select **Code → Download ZIP**, extract the folder and double-click `Demo.cmd`. Switch to **Yahoo Finance** after installing the online dependencies with `Start.cmd`.

![PulseDesk demo chart with candlesticks, a 20-day average, trading volume and RSI](demo-chart.png)

*This example uses simulated prices. The markers illustrate the selected rule and do not represent actual market events.*

## Features

- **Screen for gainers** across 30, 90 or 180 days and one year, with minimum gains from 10% through 100%.
- **Explore technical signals** using six simple moving averages, RSI, Bollinger Bands, MACD and a combined trend score.
- **Inspect and export charts** as PNG, SVG or PDF, or export underlying daily bars and indicators as CSV.
- **Track holdings and notes** in separate local workspaces for Yahoo Finance, imported CSV files and the demo.

Prices from Yahoo Finance via `yfinance` may be delayed. Signals are statistical rules for personal research. PulseDesk does not place orders.

## Start here

1. Extract the entire ZIP to a normal folder. Keep the Python files and members.csv together.
2. Double-click **Start.cmd** to start with Yahoo Finance. A small console stays open while the app runs. The first run may take several minutes with an internet connection.
3. Choose a share from the left. Switch the indicator in the dropdown above the chart. Press **Esc** to leave fullscreen and **F11** to return. The **×** button exits.
4. To try the interface with synthetic prices, double-click **Demo.cmd**. Demo never requests stock quotes. If NumPy, pandas or Matplotlib are missing, the launcher needs internet once to install them. A standard full Anaconda installation usually includes these packages.

Use 64-bit Python 3.11–3.13 with Tk, or Anaconda with Python 3.10 or newer. On Windows the launcher checks an active Conda environment, the usual per-user Anaconda and Miniconda folders, then the py launcher and python on PATH. If packages are missing, it creates a private environment under %LOCALAPPDATA%\PulseDesk\ and installs dependencies there with pip. The base interpreter is left alone. If setup cannot install yfinance but the chart libraries are present, the launcher opens Demo. Check the data source in the header and footer.

### Anaconda Prompt alternative

Open Anaconda Prompt in the extracted folder. Either use the launcher with your current interpreter or create your own isolated environment.

    python launch.py

For a separate Conda environment instead, run the following commands once.

    conda create -n pulsedesk python=3.13 tk pip
    conda activate pulsedesk
    python -m pip install -r requirements.txt
    python app.py

To start offline or in a window from a prepared environment, run python app.py --demo --windowed. Use python app.py --data-dir "D:\MyPulseData" to select a different writable folder. The application runs as a normal desktop program. Run it outside a notebook's embedded plotting window.

## Workspaces and sources

Use the source dropdown in the upper right. Each workspace has separate local portfolios, saved shares, journal and settings. Changing the source does not copy records across modes.

**Yahoo Finance** gets NSE-listed .NS symbols and ^NSEI through yfinance. This is a polling client using Yahoo Finance, not an exchange-authorised tick feed. Prices can lag, be absent or be revised. Confirm important prices independently. Yahoo Finance data access through yfinance is intended for personal research. Review applicable terms before any other use.

- On a full refresh the app requests up to two years of daily OHLCV and asks for one-minute bars during regular trading hours. It combines available session minutes into one provisional daily candle. A missing opening bar or empty minute response leaves the daily or cached data in place. The displayed minute is the start of the latest available one-minute bar in IST. A daily date alone does not establish a real-time quote.
- Refresh runs in background batches. Pick Manual, 1, 5 or 15 minutes. Automatic polling is scheduled on weekdays from 09:15 through 16:00 IST, with minute requests before 15:30. There is no holiday or special-session calendar. An interval starts after the previous refresh finishes. F5 requests a full refresh at any time. Frequent polling can trigger a provider rate limit.
- Yahoo identifies a response from the provider, even if the trading date is old. Cache identifies previously downloaded bars that have not been refreshed. The status clock is local IST. An update time indicates when a request completed, not when a trade took place. Check the bar date and source. Market breadth and leaders use the newest session date among priced constituents. The watchlist, screener and portfolio can include older data. A single missing share is not treated as a zero price.
- The online list is requested from NSE Indices or the NSE archive on startup when due. A valid list contains 50 unique equity symbols. If retrieval fails, the last accepted list or the included 29 December 2026 snapshot stays in use. **List…** imports a replacement constituents CSV containing Symbol and Company Name. A manually imported list in the Yahoo workspace can be refreshed from NSE on a later day. Existing holdings remain recorded if a symbol drops out.

**CSV files** works without a price connection. Choose **Import…** to open a daily CSV, including an NSE equity history download. Use the Date, Open, High, Low and Close headers. Volume and Symbol are optional. A file without Symbol prompts for its NSE symbol. An EQ series is chosen when Series is present. Use a period as the decimal separator. Dates may be ISO year-month-day or day first, such as 30-Dec-2026. When a Symbol column is present, multiple constituents can share one file. Import merges by symbol and date, with newer imports replacing duplicate dates. Rows for unknown symbols or invalid prices are skipped. Reimport a fresh file to update. Only import data you trust and have permission to use.

**Demo** creates fictional histories for testing, including simulated moves for TATASTEEL. These prices have no relationship to actual market prices. Demo chart CSV exports are labelled and rejected by the price importer.

## Market and charts

- Type a symbol or company name on the left. Press Enter for the first result. Click a column heading to sort. The star saves the selected share. **Saved** restricts the list to your favourites.
- Select a range from 30 days to two years and choose Candles or Line. Bars always represent trading days. The lookback can include the incomplete current day. Scroll over the chart to zoom around the pointer. Double-click the plot or reselect a range to reset. Hover to read the session's open, high, low, close, volume and signal.
- A green upward triangle marks entry into a BUY state. A red downward triangle marks entry into SELL. A state can persist across many days. No repeated marker is drawn until a new transition occurs. The bottom strip explains the latest state for the stock, even when zooming into older bars. The hover readout follows the historical bar.
- **Export…** saves the visible chart to PNG, PDF or SVG or writes the visible daily prices, indicator values and signals to CSV. Chart files include the symbol, date range, rule and data source. Press Ctrl+S to export the active view.

### How to interpret the dropdown

These are transparent statistical rules applied to the latest daily bar. They do not estimate future prices, probabilities or investment suitability. No machine-learning model was trained. The thresholds are heuristic and have not been optimised or validated for trading. A dash indicates insufficient history. The current daily candle can change the signal before the close.

| Choice | BUY | SELL | Otherwise |
| --- | --- | --- | --- |
| SMA 7, 20, 30, 50, 100 or 200 | Price more than 0.5% above the selected simple moving average | Price more than 0.5% below it | HOLD |
| RSI 14 | Below 30 | Above 70 | HOLD |
| Bollinger 20 | Close below the lower band | Close above the upper band | HOLD |
| MACD 12/26/9 | MACD above the signal line | MACD below it | HOLD on equality |
| Trend mix | Net score at least +2 | Net score at most −2 | HOLD |

RSI starts with the mean gains and losses over 14 price changes and uses Wilder smoothing. Flat prices give RSI 50. Bands use a 20-session mean plus or minus twice the population standard deviation. MACD uses the 12-session EMA less the 26-session EMA, with a nine-session EMA signal. EMAs use recursive smoothing from the first available observation, with warm-up rows suppressed. Minor differences from other chart providers are possible.

Trend mix assigns +1 or −1 for SMA 20 above or below SMA 50 and again for MACD above or below its signal. Equality scores zero. RSI above 55 contributes +1, RSI below 45 contributes −1 and the middle range contributes zero. Signals are based on available bars only.

## Screener

Select 30D, 90D, 180D or 1Y and a minimum rise of 10%, 15%, 25%, 35%, 50% or 100%. The minimum is inclusive. Reset removes gain and signal filters. No limit includes declining shares too. The indicator choice is shared with the Market tab. Double-click a row to open the chart.

The reference date is the latest available session for that stock minus the selected calendar period. One year means the same calendar date a year earlier, adjusted for leap day. The base is the last trading session on or before that reference, provided the gap is at most seven days. There is no estimate for missing history. All four price-return columns use 100 × (latest close / base close − 1). Base ₹, Base date and Vol Δ refer to the selected period. Vol Δ uses the equivalent formula on the two session volumes. A zero base volume or missing data gives a dash. Intraday volumes may be partial. CSV export includes the filtered rows, the selected rule and the screen settings. Numeric returns in the CSV are percentage points, so 15 means 15%.

Yahoo data is requested with auto_adjust=False. Calculations use the supplied Close field, excluding cash dividend reinvestment. Check splits, demergers, ticker changes and other corporate actions before interpreting large moves.

## Portfolio and journal

Create a named portfolio, then use **+ Add holding**. Enter whole shares and the average purchase price in rupees. Saving the same symbol replaces the total quantity and average cost. To reflect a sale, edit the current position or remove it. Unrealised P&L equals quantity times the difference between latest price and average cost. Charges, taxes, dividends, cash, realised gains and transaction history are excluded. If a price is missing, the app withholds aggregate market value, profit and return. **Export CSV** saves the displayed holdings.

The journal stores conversations by symbol. Use Enter or **Save note** for a personal entry. **Ask data** recognises price, change, returns, volume, signal, RSI and MACD. Replies are local lookups, with no external chatbot or API key. **Export chat** saves text. No holding quantities, costs or notes are sent to the quote service. The requested ticker symbols are transmitted to Yahoo.

## Troubleshooting and verification

- **No prices** — Check your connection, check the source, wait after rate limiting and use Refresh. Try CSV files or Demo while offline. For missing libraries, run Start.cmd and inspect its console. An incomplete member list never replaces the current list.
- **Local files** — Windows uses %LOCALAPPDATA%\PulseDesk by default. Back up research.sqlite3, files.sqlite3 and demo.sqlite3 with the application closed. Their contents are unencrypted. Do not share them or the diagnostic log pulsedesk.log publicly.
- **Shortcuts** — F1 opens help, F5 requests a refresh or import, F11 toggles fullscreen, Esc returns to windowed mode, Ctrl+F focuses search and Ctrl+S exports.
- **Offline tests** — In an environment with the core packages installed, run python -m unittest -v test_core test_gui. GUI checks require a desktop. They use temporary sample databases, mock provider responses and simulated prices. No live-network check is implied.

## Reference links

- [NSE Indices NIFTY 50, including the Index Constituent download](https://www.niftyindices.com/indices/equity/broad-based-indices/nifty--50)
- [Constituent snapshot for 29 December 2026](https://stratlab.studio/stocks/in/index/nifty-50)
- [yfinance package, intended use and limitations](https://pypi.org/project/yfinance/)
- [yfinance download parameters](https://ranaroussi.github.io/yfinance/reference/api/yfinance.download.html)
- [NSE market data subscription information](https://www.nseindia.com/market-data/real-time-data-subscription)
- [Overview of technical indicators and limitations](https://www.fidelity.com/learning-center/trading-investing/technical-analysis/what-is-technical-analysis)

PulseDesk is independent software. It has no affiliation with NSE, Yahoo Finance or Investar.
