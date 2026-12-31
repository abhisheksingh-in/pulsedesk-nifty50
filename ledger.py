"""Local SQLite persistence. Store only normalized numeric bars, never unpickle data."""
import csv
import io
import json
import logging
import math
import sqlite3
import zlib
from pathlib import Path

import pandas as pd

from analytics import FIELDS, Quote, calculate, change, pct, number, NA, RSI
from market import clean, now


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=5)
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS preferences (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS prices (sym TEXT PRIMARY KEY, fetched TEXT, minute TEXT, bars BLOB);
        CREATE TABLE IF NOT EXISTS books (name TEXT PRIMARY KEY COLLATE NOCASE);
        INSERT OR IGNORE INTO books VALUES ('My portfolio');
        CREATE TABLE IF NOT EXISTS holdings (
          book TEXT, sym TEXT, qty INTEGER, cost REAL, PRIMARY KEY(book, sym));
        CREATE TABLE IF NOT EXISTS journal (
          id INTEGER PRIMARY KEY, sym TEXT, stamp TEXT, author TEXT, body TEXT);
        """)

    def get(self, key, default=None):
        row = self.db.execute("SELECT value FROM preferences WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set(self, key, val):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO preferences VALUES (?,?)", (key, json.dumps(val)))

    def save_prices(self, quotes):
        with self.db:
            for q in quotes:
                if q.source not in ("Yahoo", "CSV"):
                    continue
                data = q.frame[FIELDS].to_csv(date_format="%Y-%m-%d", index_label="Date")
                self.db.execute("INSERT OR REPLACE INTO prices VALUES (?,?,?,?)",
                                (q.symbol, q.fetched, q.minute, zlib.compress(data.encode())))

    def prices(self, wanted, source="Cache"):
        for sym, stamp, minute, data in self.db.execute("SELECT * FROM prices"):
            if sym not in wanted:
                continue
            try:
                frame = clean(pd.read_csv(io.BytesIO(zlib.decompress(data)), index_col="Date"))
                yield Quote(sym, calculate(frame), source, stamp, minute)
            except Exception:
                logging.exception("Unreadable cached bars for %s", sym)

    def books(self):
        return [r[0] for r in self.db.execute("SELECT name FROM books ORDER BY name")]

    def new_book(self, name):
        name = name.strip()
        if not 1 <= len(name) <= 32 or not name[0].isalnum():
            raise ValueError("Use 1–32 characters, starting with a letter or number.")
        with self.db:
            self.db.execute("INSERT INTO books VALUES (?)", (name,))

    def put(self, book, sym, qty, cost):
        try:
            qty, cost = int(str(qty)), float(cost)
        except (ValueError, TypeError, OverflowError):
            raise ValueError("Enter whole shares and a numeric average cost.") from None
        if not 1 <= qty <= 100000000 or not .01 <= cost <= 100000000:
            raise ValueError("Use a positive quantity and cost of at least ₹0.01.")
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO holdings VALUES (?,?,?,?)", (book, sym, qty, cost))

    def positions(self, book):
        return list(self.db.execute("SELECT sym, qty, cost FROM holdings WHERE book=? ORDER BY sym", (book,)))

    def held(self):
        return {r[0] for r in self.db.execute("SELECT DISTINCT sym FROM holdings")}

    def remove(self, book, sym):
        with self.db:
            self.db.execute("DELETE FROM holdings WHERE book=? AND sym=?", (book, sym))

    def note(self, sym, body, author="Me"):
        if body.strip():
            with self.db:
                self.db.execute("INSERT INTO journal(sym,stamp,author,body) VALUES(?,?,?,?)",
                                (sym, now().strftime("%d %b %Y  %H:%M IST"), author, body.strip()))

    def messages(self, sym):
        return list(self.db.execute("SELECT stamp,author,body FROM journal WHERE sym=? ORDER BY id", (sym,)))

    def noted(self):
        return [r[0] for r in self.db.execute("SELECT DISTINCT sym FROM journal ORDER BY sym")]

    def close(self):
        self.db.close()


def portfolio(positions, quotes):
    rows = []
    cost_all = marked = basis = 0
    missing = 0
    for sym, qty, cost in positions:
        cost_all += qty * cost
        q = quotes.get(sym)
        price = q.price if q else None
        if q:
            value = qty * price
            marked += value
            basis += qty * cost
            profit = value - qty * cost
        else:
            value = profit = None
            missing += 1
        rows.append((sym, qty, cost, price, qty * cost, value, profit,
                     change(price, cost) if q else None, q.date.isoformat() if q else NA,
                     q.source if q else "Missing"))
    return rows, (cost_all, marked, marked-basis, change(marked, basis), missing)


def answer(q, rule, prompt):
    if q is None:
        return "No price history for this symbol yet. Refresh the market data first."
    prefix = f"{q.source}  ·  {q.date} {q.minute}  ·  ₹{number(q.price)}\n"
    question = prompt.lower()
    if any(word in question for word in ("return", "gain", "performance", "rise")):
        return prefix + "   |   ".join(f"{w}  {pct(v)}" for w, v in q.returns.items())
    if "volume" in question:
        return prefix + "Latest session volume: " + number(q.last.Volume, 0)
    if "rsi" in question:
        rule = RSI
    if "macd" in question:
        rule = "MACD 12/26/9"
    if any(word in question for word in ("signal", "why", "rsi", "macd", "buy", "sell")):
        return prefix + f"{rule}  •  {q.signal(rule)}\n{q.explanation(rule)}"
    if "price" in question or "change" in question:
        return prefix + f"Change since the previous session: {pct(q.day)}"
    return "I can look up price, volume, returns, signal, RSI or MACD. Use Save note for your own observations."


def csv_file(path, headings, rows):
    """Write numeric cells as numbers and prevent user text becoming an Excel formula."""
    def safe(v):
        if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + v
        if isinstance(v, float) and not math.isfinite(v):
            return ""
        return v
    with Path(path).open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(headings)
        writer.writerows([safe(v) for v in row] for row in rows)
