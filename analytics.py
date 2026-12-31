"""Daily-bar statistics. Each output row uses only that row and its predecessors."""
from dataclasses import dataclass
from math import isfinite
import numpy as np
import pandas as pd

PERIODS = (7, 20, 30, 50, 100, 200)
MIX, RSI, BB, MACD = "Trend mix", "RSI 14", "Bollinger 20", "MACD 12/26/9"
RULES = [MIX, *(f"SMA {p}" for p in PERIODS), RSI, BB, MACD]
WINDOWS = {"30D": pd.DateOffset(days=30), "90D": pd.DateOffset(days=90),
           "180D": pd.DateOffset(days=180), "1Y": pd.DateOffset(years=1)}
FIELDS = ["Open", "High", "Low", "Close", "Volume"]
NA = "—"


def wilder_rsi(close, n=14):
    """Seed the first gain/loss with a simple mean of the first n changes."""
    delta = close.diff()

    def smooth(values):
        if len(values) <= n:
            return pd.Series(np.nan, index=values.index)
        seed = values.iloc[1:n+1].mean()
        values = values.copy()
        values.iloc[:n] = np.nan
        values.iloc[n] = seed
        return values.ewm(alpha=1/n, adjust=False).mean()

    gain, loss = smooth(delta.clip(lower=0)), smooth(-delta.clip(upper=0))
    return (100 * gain / (gain + loss)).mask((gain + loss) == 0, 50)


def classify(value, low, high, reverse=False):
    labels = ["SELL", "BUY"] if reverse else ["BUY", "SELL"]
    result = pd.Series(np.select([value > high, value < low], labels, default="HOLD"),
                       index=value.index)
    return result.mask(value.isna(), NA)


def calculate(bars):
    d = bars[FIELDS].copy()
    close = d.Close
    sig = {}
    for n in PERIODS:
        name = f"SMA {n}"
        d[name] = close.rolling(n).mean()
        sig[name] = classify((close / d[name] - 1).round(10), -.005, .005)
    d[RSI] = wilder_rsi(close)
    sig[RSI] = classify(d[RSI], 30, 70, reverse=True)
    spread = close.rolling(20).std(ddof=0) * 2
    d["Upper"], d["Lower"] = d["SMA 20"] + spread, d["SMA 20"] - spread
    sig[BB] = classify(close, d.Lower, d.Upper, reverse=True).mask(d.Lower.isna(), NA)
    d["MACD"] = (close.ewm(span=12, min_periods=12, adjust=False).mean()
                 - close.ewm(span=26, min_periods=26, adjust=False).mean())
    d["Trigger"] = d.MACD.ewm(span=9, min_periods=9, adjust=False).mean()
    d["Histogram"] = d.MACD - d.Trigger
    sig[MACD] = classify(d.Histogram.round(10), 0, 0)
    trend = np.sign((d["SMA 20"] - d["SMA 50"]).round(10))
    momentum = np.sign(d.Histogram.round(10))
    strength = (d[RSI] > 55).astype(int) - (d[RSI] < 45).astype(int)
    d["Score"] = trend + momentum + strength
    sig[MIX] = classify(d.Score, -1, 1)
    for name in RULES:
        d["Signal " + name] = sig[name]
    return d


def baseline(frame, window):
    target = frame.index[-1] - WINDOWS[window]
    i = frame.index.searchsorted(target, side="right") - 1
    if i < 0 or (target - frame.index[i]).days > 7:
        return None
    return frame.iloc[i]


def change(value, base):
    if base is not None and base > 0 and isfinite(base) and isfinite(value):
        return round((float(value) / float(base) - 1) * 100, 8)
    return None


def number(x, p=2):
    return NA if x is None or not isfinite(x) else f"{x:,.{p}f}"


def pct(x):
    return NA if x is None or not isfinite(x) else f"{x:+.2f}%"


@dataclass
class Quote:
    symbol: str
    frame: pd.DataFrame
    source: str
    fetched: str
    minute: str = ""

    def __post_init__(self):
        self.last = self.frame.iloc[-1]
        self.date = self.frame.index[-1].date()
        self.price = float(self.last.Close)
        self.day = change(self.price, self.frame.Close.iloc[-2]) if len(self.frame) > 1 else None
        self.bases = {name: baseline(self.frame, name) for name in WINDOWS}
        self.returns = {name: change(self.price, base.Close) if base is not None else None
                        for name, base in self.bases.items()}

    def signal(self, rule):
        return self.last["Signal " + rule]

    def explanation(self, rule):
        x = self.last
        if self.signal(rule) == NA:
            return "More daily history is needed for this rule."
        if rule == MIX:
            return f"Score {int(x.Score):+d}  ·  SMA 20 vs 50, MACD and RSI  ·  Buy ≥ +2, sell ≤ −2"
        if rule == RSI:
            return f"RSI {x[RSI]:.1f}  ·  Buy below 30, sell above 70"
        if rule == BB:
            return f"20 sessions  ·  Buy below {number(x.Lower)}, sell above {number(x.Upper)}"
        if rule == MACD:
            return f"MACD {x.MACD:.2f} vs signal {x.Trigger:.2f}  ·  Buy above, sell below"
        return f"{rule}  {number(x[rule])}  ·  Buy >0.5% above, sell >0.5% below"


def screen(quotes, members, rule, window, gain=None, signal="Any", search=""):
    matches = []
    for sym, name in members.items():
        q = quotes.get(sym)
        if q is None or search.strip().upper() not in (sym + " " + name).upper():
            continue
        ret = q.returns[window]
        if gain is not None and (ret is None or ret < gain):
            continue
        if signal != "Any" and q.signal(rule) != signal:
            continue
        base = q.bases[window]
        matches.append((sym, q.price, q.day, *(q.returns[w] for w in WINDOWS),
                        base.Close if base is not None else None,
                        change(q.last.Volume, base.Volume) if base is not None else None,
                        q.signal(rule), q.date.isoformat(), q.source,
                        base.name.date().isoformat() if base is not None else NA))
    return matches
