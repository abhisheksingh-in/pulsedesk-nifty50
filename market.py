"""Market data adapter. All network and indicator work runs outside Tk."""
import csv
import io
import logging
import pathlib
import re
from datetime import datetime, timedelta, timezone
from urllib.request import urlopen
from zlib import crc32

import numpy as np
import pandas as pd

from analytics import FIELDS, Quote, calculate

IST = timezone(timedelta(hours=5, minutes=30), name="IST")
INDEX = "NIFTY 50"
SEED = pathlib.Path(__file__).with_name("members.csv")
LIST_URLS = (
    "https://www.niftyindices.com/IndexConstituent/ind_nifty50list.csv",
    "https://nsearchives.nseindia.com/content/indices/ind_nifty50list.csv",
)


def now():
    return datetime.now(IST)


def during_session(t):
    return t.weekday() < 5 and 555 <= t.hour * 60 + t.minute < 930


def parse_members(raw):
    records = csv.DictReader(io.StringIO(raw.lstrip("\ufeff")))
    out = {}
    for row in records:
        row = {k.strip(): (v or "").strip() for k, v in row.items() if k}
        sym = row.get("Symbol", "").upper()
        name = row.get("Company Name", "")
        if re.fullmatch("[A-Z0-9][A-Z0-9&.-]{0,24}", sym) and name and name[0].isalnum():
            out[sym] = name[:100]
    if len(out) != 50:
        raise ValueError("Expected 50 distinct NSE symbols. Previous list retained.")
    return dict(sorted(out.items()))


def seed_members():
    return parse_members(SEED.read_text("utf-8-sig"))


def official_members():
    for url in LIST_URLS:
        try:
            with urlopen(url, timeout=6) as response:
                return parse_members(response.read(120000).decode("utf-8-sig"))
        except Exception as exc:
            logging.warning("Index list %s: %s", url, exc)
    return None


def ticker(symbol):
    return "^NSEI" if symbol == INDEX else symbol + ".NS"


def clean(frame, intraday=False):
    """Normalize OHLCV. Reject invalid or empty records, keep missing volume unknown."""
    df = frame.copy()
    df.columns = [str(c).strip().title() for c in df.columns]
    if "Volume" not in df:
        df["Volume"] = np.nan
    df = df[FIELDS].apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], np.nan)
    df.index = pd.to_datetime(df.index, errors="coerce")
    if df.index.tz is not None:
        df.index = df.index.tz_convert(IST).tz_localize(None)
    if not intraday:
        df.index = df.index.normalize()
    df = df[df.index.notna()].dropna(subset=FIELDS[:4]).sort_index(kind="stable")
    df = df[(df.Low > 0) & (df.High >= df[["Open", "Close"]].max(axis=1))
            & (df.Low <= df[["Open", "Close"]].min(axis=1))]
    df.loc[df.Volume < 0, "Volume"] = np.nan
    df.index.name = "Date"
    return df[~df.index.duplicated(keep="last")]


def extract(data, key, single=False, intraday=False):
    if data is None or data.empty:
        return None
    if isinstance(data.columns, pd.MultiIndex):
        for level in range(data.columns.nlevels):
            if key in data.columns.get_level_values(level):
                part = data.xs(key, axis=1, level=level)
                break
        else:
            return None
    elif single:
        part = data
    else:
        return None  # Never attribute a flat multi-symbol response to every ticker.
    return clean(part, intraday)


def merge_minutes(history, minutes, t):
    """Replace this session's provisional daily row. Never double count volume."""
    day = pd.Timestamp(t.date())
    m = minutes.loc[(minutes.index.normalize() == day) &
                    (minutes.index <= pd.Timestamp(t.replace(tzinfo=None)))]
    m = m.between_time("09:15", "15:29")
    if m.empty or history.empty or history.index[-1] > day:
        return None
    if m.index[0].strftime("%H:%M") != "09:15":
        return None
    row = [m.Open.iloc[0], m.High.max(), m.Low.min(), m.Close.iloc[-1], m.Volume.sum(min_count=1)]
    out = history[FIELDS].copy().astype(float)
    out.loc[day] = row
    out.index.name = "Date"
    return out, m.index[-1].strftime("%H:%M")


def demo_frame(sym, end=None):
    """Synthetic histories only. Stable per symbol and separate from the online cache."""
    idx = pd.bdate_range(end=end or now().date(), periods=522, name="Date")
    seed = crc32(sym.encode())
    r = np.random.default_rng(seed)
    base = 22500 if sym == INDEX else (150 + seed % 3200)
    scale = .006 if sym == INDEX else .015
    returns = r.normal(.00035, scale, len(idx))
    if sym == "TATASTEEL":
        returns[-120:] += .0065
    if sym == "RELIANCE":
        returns[-64:] += .0026
    close = base * np.exp(returns.cumsum())
    opening = np.r_[base, close[:-1]] * r.uniform(.993, 1.007, len(idx))
    high = np.maximum(opening, close) * r.uniform(1.001, 1.015, len(idx))
    low = np.minimum(opening, close) * r.uniform(.985, .999, len(idx))
    volume = r.integers(350000, 19500000, len(idx))
    return pd.DataFrame(dict(Open=opening, High=high, Low=low, Close=close, Volume=volume),
                        index=idx).round(2)


def download(yf, symbols, minutes):
    return yf.download([ticker(s) for s in symbols], period="1d" if minutes else "2y",
                       interval="1m" if minutes else "1d", auto_adjust=False,
                       group_by="ticker", ignore_tz=not minutes, threads=4, progress=False,
                       multi_level_index=True, timeout=10)


def refresh(send, current, selected, extra, update_list, demo=False, previous=None,
            stopped=lambda: False, provider=None):
    """Send incremental results using a queue. A full refresh always gets daily history.
    Automatic in-session refreshes may reuse a history downloaded today.
    """
    try:
        if demo:
            symbols = list(dict.fromkeys([selected, INDEX, *current, *extra]))
            send("quotes", [Quote(s, calculate(demo_frame(s)), "Demo", "Synthetic") for s in symbols])
            send("finish", (len(symbols), len(symbols), "Simulated prices only"))
            return
        if provider is None:
            try:
                import yfinance as provider
            except ImportError:
                send("error", "yfinance is missing. Run Start.cmd for setup or choose Demo.")
                return
        if update_list:
            send("progress", "Checking the NIFTY 50 list…")
            members = official_members()
            if members:
                current = members
                send("members", members)
            else:
                send("list_failed", None)
        symbols = list(dict.fromkeys([selected, INDEX, *extra, *current]))
        previous = previous or {}
        fresh = set()
        missed_minute = 0
        for start in range(0, len(symbols), 12):
            group = symbols[start:start+12]
            if stopped():
                return
            send("progress", f"Updating {start+1}–{start+len(group)} of {len(symbols)}…")
            histories = {s: previous[s].frame[FIELDS] for s in group if s in previous}
            need = [s for s in group if s not in histories]
            result = {}
            if need:
                data = download(provider, need, False)
                for s in need:
                    try:
                        history = extract(data, ticker(s), single=len(need) == 1)
                        if history is not None and not history.empty:
                            histories[s] = history
                            result[s] = Quote(s, calculate(history), "Yahoo", now().isoformat(timespec="seconds"))
                    except Exception:
                        logging.exception("Daily bars for %s", s)
                if result:
                    send("quotes", list(result.values()))
                    fresh.update(result)
            if stopped():
                return
            if during_session(now()) and histories:
                keys = list(histories)
                updates = []
                try:
                    data = download(provider, keys, True)
                    for s in keys:
                        try:
                            m = extract(data, ticker(s), len(keys) == 1, intraday=True)
                            combined = merge_minutes(histories[s], m, now()) if m is not None else None
                            if combined:
                                bars, stamp = combined
                                if (s in previous and previous[s].date == now().date()
                                        and previous[s].minute > stamp):
                                    continue
                                updates.append(Quote(s, calculate(bars), "Yahoo",
                                                     now().isoformat(timespec="seconds"), stamp))
                                fresh.add(s)
                        except Exception:
                            logging.exception("Minute bars for %s", s)
                except Exception:
                    logging.exception("Intraday batch")
                missed_minute += len(keys) - len(updates)
                if updates:
                    send("quotes", updates)
        if fresh:
            note = f"No new minute bar for {missed_minute}" if missed_minute else ""
            send("finish", (len(fresh), len(symbols), note))
        else:
            send("error", "No new quotes. Check the connection or retry later. Cached prices may be stale.")
    except Exception as exc:
        logging.exception("Refresh")
        send("error", f"Refresh incomplete ({type(exc).__name__}). Retry later or use Demo.")


def file_histories(path, members, fallback=None):
    """Read daily prices in NSE quote history or standard OHLCV format."""
    df = pd.read_csv(path, dtype=str, encoding="utf-8-sig", skipinitialspace=True)
    names = {"TIMESTAMP": "Date", "DATE": "Date", "SYMBOL": "Symbol", "SERIES": "Series",
             "OPEN": "Open", "HIGH": "High", "LOW": "Low", "CLOSE": "Close",
             "VOLUME": "Volume", "TOTTRDQTY": "Volume", "SOURCE": "Source",
             "OPEN PRICE": "Open", "HIGH PRICE": "High", "LOW PRICE": "Low",
             "CLOSE PRICE": "Close", "TOTAL TRADED QUANTITY": "Volume"}
    df.rename(columns=lambda x: names.get(x.strip().upper(), x.strip()), inplace=True)
    if not {"Date", *FIELDS[:4]}.issubset(df.columns):
        raise ValueError("Expected Date, Open, High, Low and Close columns.")
    if "Source" in df and df.Source.str.lower().str.strip().eq("demo").any():
        raise ValueError("Demo exports are synthetic. Use the Demo workspace instead.")
    if "Series" in df:
        df = df.loc[df.Series.str.strip().str.upper() == "EQ"].copy()
    if "Symbol" not in df:
        if not fallback:
            raise ValueError("Choose a symbol first or use a CSV with a Symbol column.")
        df["Symbol"] = fallback
    df["Symbol"] = df.Symbol.str.strip().str.upper().str.removesuffix(".NS")
    for col in FIELDS:
        if col in df:
            df[col] = df[col].str.replace(",", "", regex=False).str.strip()
    dates = df.Date.str.strip()
    iso = dates.str.match(r"^\d{4}[-/]").fillna(False)
    df["Date"] = pd.to_datetime(dates.where(iso), format="mixed", errors="coerce").fillna(
        pd.to_datetime(dates.where(~iso), dayfirst=True, format="mixed", errors="coerce"))
    result = {}
    for sym, group in df.groupby("Symbol"):
        if sym in members or sym == INDEX:
            bars = clean(group.set_index("Date"))
            if not bars.empty:
                result[sym] = bars
    if not result:
        raise ValueError("No valid daily bars for the current stock list.")
    return result

