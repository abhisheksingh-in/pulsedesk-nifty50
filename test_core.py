"""Network-free regression tests. Run python -m unittest -v test_core."""
import io
import math
import unittest
from datetime import datetime
from unittest.mock import patch

import pandas as pd
import numpy as np

from analytics import (MIX, RSI, BB, MACD, NA, WINDOWS, RULES, Quote,
                       FIELDS, calculate, screen, baseline, change, wilder_rsi)
from ledger import Store, portfolio, answer
from market import (IST, INDEX, demo_frame, seed_members, ticker, clean, merge_minutes,
                    extract, parse_members, refresh, file_histories, during_session)


def series(values, dates=None):
    if dates is None:
        dates = pd.bdate_range("2024-01-01", periods=len(values))
    return pd.DataFrame({k: values for k in FIELDS}, index=dates).rename_axis("Date")


def example(sym="TATASTEEL", source="Demo"):
    return Quote(sym, calculate(demo_frame(sym, "2026-12-30")), source, "2026-12-30T13:00:00+05:30")


class Rules(unittest.TestCase):
    def test_moving_averages(self):
        d = calculate(series(range(1, 221)))
        for n in (7, 20, 30, 50, 100, 200):
            self.assertAlmostEqual(d[f"SMA {n}"].iloc[-1], 220 - (n-1)/2)
            self.assertEqual(d[f"Signal SMA {n}"].iloc[n-2], NA)
            self.assertEqual(d[f"Signal SMA {n}"].iloc[-1], "BUY")
        self.assertEqual(calculate(series(list(range(80, 0, -1))))["Signal SMA 7"].iloc[-1], "SELL")

    def test_flat(self):
        d = calculate(series([10.]*240))
        self.assertTrue(all(d["Signal "+r].iat[-1] == "HOLD" for r in RULES))
        self.assertEqual(d[RSI].iat[-1], 50)

    def test_rsi(self):
        self.assertEqual(wilder_rsi(pd.Series(range(20))).iloc[-1], 100)
        self.assertEqual(wilder_rsi(pd.Series(range(20, 0, -1))).iloc[-1], 0)
        # Wilder's first 14 price changes: 7 one-point gains and 7 one-point losses.
        r = wilder_rsi(pd.Series([1, 2]*7+[1, 2]))
        self.assertAlmostEqual(r.iloc[14], 50)
        self.assertAlmostEqual(r.iloc[15], 100 * 7.5 / 14)

    def test_macd_and_band_values(self):
        d = calculate(series([50]*60+[75]))
        self.assertAlmostEqual(d["MACD"].iat[-1], 25*(2/13-2/27))
        self.assertAlmostEqual(d.Trigger.iat[-1], d.MACD.iat[-1]*.2)
        self.assertEqual(d["Signal "+MACD].iat[-1], "BUY")
        self.assertAlmostEqual(d.Upper.iat[-1], 51.25+2*np.std([50]*19+[75]))
        self.assertEqual(d["Signal "+BB].iat[-1], "SELL")
        self.assertEqual(d["Signal "+MIX].iat[-1], "BUY")

    def test_no_future_information(self):
        raw = demo_frame("INFY", "2026-12-30")
        a, b = calculate(raw.iloc[:350]), calculate(raw)
        pd.testing.assert_frame_equal(a, b.iloc[:350])

    def test_insufficient(self):
        short = calculate(series([10]))
        for r in RULES:
            self.assertEqual(short["Signal "+r].iat[0], NA)
        self.assertIsNone(baseline(short, "30D"))
        self.assertIsNone(change(100, 0))

    def test_calendar_thresholds_and_weekends(self):
        idx = pd.to_datetime(["2026-01-02", "2026-01-05", "2026-02-03"])
        # 30 days earlier is Sunday 4 January; base is Friday 2 January.
        q = Quote("X", calculate(series([100, 140, 115], idx)), "Demo", "x")
        self.assertEqual(q.returns["30D"], 15)
        for minimum in (10, 15, 25, 35, 50, 100):
            matches = screen({"X":q}, {"X":"Test"}, RSI, "30D", minimum)
            self.assertEqual(bool(matches), minimum <= 15)
        self.assertFalse(screen({"X":q}, {"X":"Test"}, RSI, "1Y", 10))
        self.assertFalse(screen({"X":q}, {"X":"Test"}, RSI, "30D", 10, "BUY"))
        self.assertEqual(screen({"X":q}, {"X":"Test"}, RSI, "30D", 10)[0][-1], "2026-01-02")

    def test_leap_day_and_missing_base(self):
        f = series([100, 124], pd.to_datetime(["2023-02-28", "2024-02-29"]))
        self.assertEqual(baseline(f, "1Y").Close, 100)
        self.assertIsNone(baseline(f, "180D"))


class Provider(unittest.TestCase):
    def test_members(self):
        names = seed_members()
        self.assertEqual(len(names), 50)
        self.assertIn("M&M", names)
        self.assertEqual(ticker("M&M"), "M&M.NS")
        self.assertEqual(ticker(INDEX), "^NSEI")
        with self.assertRaises(ValueError):
            parse_members("Symbol,Company Name\nX,Foo\n")

    def test_multiindex_and_one_ticker(self):
        raw = demo_frame("TEST")
        yf = pd.concat({"RELIANCE.NS":raw, "BSE.NS":raw*2}, axis=1)
        self.assertEqual(extract(yf, "BSE.NS").Close.iloc[-1], 2*raw.Close.iloc[-1])
        self.assertEqual(extract(yf.swaplevel(axis=1), "BSE.NS").Close.iloc[-1], 2*raw.Close.iloc[-1])
        self.assertIsNone(extract(yf, "OTHER.NS"))
        self.assertIsNone(extract(raw, "TEST.NS"))
        self.assertEqual(len(extract(raw, "TEST.NS", True)), 522)

    def test_intraday(self):
        t = datetime(2026, 12, 30, 9, 17, tzinfo=IST)
        m = clean(series([10, 11, 9, 14], pd.date_range("2026-12-30 03:45", periods=4,
                                                      freq="min", tz="UTC")), True)
        history = series([10, 12], pd.to_datetime(["2026-12-29","2026-12-30"]))
        out, stamp = merge_minutes(history, m, t)
        self.assertEqual(stamp, "09:17")
        self.assertEqual(out.iloc[-1].tolist(), [10, 11, 9, 9, 30])
        self.assertEqual(len(out), 2)
        self.assertIsNone(merge_minutes(history, m.iloc[1:], t))
        self.assertTrue(during_session(t))
        self.assertFalse(during_session(t.replace(hour=16)))

    def test_missing_bad_rows(self):
        d = series([0, 1, 2, 3])
        d.iloc[2, 0] = 100
        d.Volume = np.nan
        self.assertEqual(len(clean(d)), 2)

    def test_csv(self):
        csv = ("Date ,series ,OPEN ,HIGH ,LOW ,close ,VOLUME \n"
               '30-Dec-2026,EQ,"1,000",1020,988,1005,"31,000"\n')
        bars = file_histories(io.StringIO(csv), seed_members(), "INFY")["INFY"]
        self.assertEqual(bars.Volume.iat[0], 31000)
        self.assertEqual(bars.index[0].year, 2026)
        csv2 = ("Symbol,Date,Open,High,Low,Close\nINFY,2026-02-05,100,105,90,102\n"
                "BSE.NS,30/12/2026,120,120,119,119\n")
        result = file_histories(io.StringIO(csv2), seed_members())
        self.assertEqual(len(result), 2)
        self.assertEqual(result["INFY"].index[0].month, 2)
        with self.assertRaises(ValueError):
            file_histories(io.StringIO("Symbol,Source,Date,Open,High,Low,Close\nBSE,Demo,2025-05-01,1,2,1,2"), seed_members())

    def test_batch_partial_and_minute(self):
        class MockYF:
            def download(self, symbols, **kwargs):
                self.assertions = kwargs
                if kwargs["interval"] == "1m":
                    frame = series([10, 11], pd.date_range("2026-12-30 09:15", periods=2, freq="min"))
                else:
                    frame = demo_frame("INFY", "2026-12-29")
                return pd.concat({"INFY.NS":frame}, axis=1)

        records = []
        yf = MockYF()
        with patch("market.now", return_value=datetime(2026, 12, 30, 10, 30, tzinfo=IST)):
            refresh(lambda *a: records.append(a), {"INFY":"Infosys", "BSE":"BSE"},
                    "INFY", [], False, provider=yf)
        self.assertFalse(yf.assertions["auto_adjust"])
        self.assertEqual(records[-1][1][:2], (1, 3))
        q = [item for kind, qs in records if kind == "quotes" for item in qs][-1]
        self.assertEqual(q.minute, "09:16")
        self.assertEqual(q.price, 11)
        self.assertEqual(q.symbol, "INFY")

    def test_empty_download(self):
        class MockYF:
            def download(self, *args, **kwargs):
                return pd.DataFrame()
        records = []
        refresh(lambda *a: records.append(a), {}, "BSE", [], False, provider=MockYF())
        self.assertEqual(records[-1][0], "error")


class LocalRecords(unittest.TestCase):
    def setUp(self):
        self.db = Store(":memory:")
        self.addCleanup(self.db.close)

    def test_holdings(self):
        self.db.new_book("Swing")
        self.db.put("Swing", "TATASTEEL", 3, 100)
        self.db.put("Swing", "TATASTEEL", "4", "110.50")
        q = example()
        rows, values = portfolio(self.db.positions("Swing"), {"TATASTEEL":q})
        self.assertEqual(values[0], 442)
        self.assertAlmostEqual(values[2], 4*q.price-442)
        self.assertEqual(len(rows), 1)
        self.assertEqual(portfolio(self.db.positions("Swing"), {})[1][-1], 1)
        self.db.remove("Swing", "TATASTEEL")
        self.assertFalse(self.db.positions("Swing"))
        for qty, cost in [(0, 1), (1, -1), (1, "NaN"), ("3.5", "10"), (4, "inf")]:
            with self.assertRaises(ValueError):
                self.db.put("Swing", "X", qty, cost)

    def test_cache_journal(self):
        self.db.save_prices([example(), example("RELIANCE", "Yahoo")])
        cached = list(self.db.prices({"RELIANCE", "TATASTEEL"}))
        self.assertEqual(len(cached), 1)
        self.assertEqual(cached[0].source, "Cache")
        self.assertEqual(cached[0].price, example("RELIANCE").price)
        self.db.note("RELIANCE", "Watch this one.")
        self.db.note("RELIANCE", answer(cached[0], MIX, "Returns"), "PulseDesk")
        self.assertIn("180D", self.db.messages("RELIANCE")[-1][-1])
        self.assertFalse(self.db.messages("BSE"))
        self.assertIn("MACD", answer(cached[0], MIX, "MACD"))


if __name__ == "__main__":
    unittest.main()
