"""Tk smoke test. Uses real widgets, demo bars, local scratch files and no network."""
import csv
import sys
import time
import tkinter as tk
import unittest
import uuid
from pathlib import Path
from tempfile import gettempdir
from unittest.mock import patch

from app import Desktop, TABS, SOURCES
from analytics import RULES, MACD


class DesktopTest(unittest.TestCase):
    def test_desktop(self):
        folder = Path(gettempdir()) / ("PulseDesk-test-" + uuid.uuid4().hex)
        folder.mkdir()
        root = tk.Tk()
        root.attributes("-alpha", 0)
        errors = []
        root.report_callback_exception = lambda typ, val, tb: errors.append(val)
        app = Desktop(root, folder, demo=True, windowed=True)
        self.addCleanup(app.close)
        deadline = time.monotonic() + 45
        while (not app.quotes or app.busy) and time.monotonic() < deadline:
            root.update()
            time.sleep(.02)
        self.assertEqual(len(app.quotes), 51)
        root.update()
        self.assertTrue(app.chart.q)
        self.assertEqual(len(app.watch_table.data), 50)
        app.search.set("steel")
        self.assertIn("TATASTEEL", app.watch_table.tree.get_children())
        app.open_sym("TATASTEEL")
        root.update()
        self.assertEqual(app.chart.q.symbol, "TATASTEEL")
        app.star()
        app.star_filter()
        self.assertEqual(len(app.watch_table.data), 1)
        app.star_filter()
        for width, height in [(1366, 768), (1024, 640)]:
            root.geometry(f"{width}x{height}")
            for tab in TABS:
                app.switch(tab)
                root.update()
                self.assertTrue(app.pages[tab].winfo_ismapped())
                self.assertTrue(app.source_box.winfo_ismapped())
                if tab == "Market":
                    self.assertTrue(app.rule_menu.winfo_ismapped())
                    self.assertGreater(app.chart.canvas.get_width_height()[1], 210)
        app.switch("Market")
        for rule in RULES:
            app.rule.set(rule)
            app.rule_changed()
            root.update()
            self.assertEqual(app.chart.rule, rule)
            self.assertEqual(app.signal_label["text"], app.quotes[app.sym].signal(rule))
            self.assertGreater(app.chart.axes[0].get_ylim()[0], 0)
        app.range("180D")
        app.kind.set("Line")
        app.display()
        root.update()
        for suffix in ("png", "pdf", "svg"):
            path = folder / ("chart." + suffix)
            app.chart.save(path)
            self.assertGreater(path.stat().st_size, 1000)
        app.switch("Screener")
        app.gain.set("100%")
        app.window.set("180D")
        app.scan_sort()
        self.assertIn("TATASTEEL", app.scan_table.tree.get_children())
        app.reset_scan()
        self.assertEqual(len(app.scan_table.data), 50)
        app.scan_table.sort(1)
        self.assertGreaterEqual(app.scan_table.data[0][1], app.scan_table.data[1][1])
        with patch("app.filedialog.asksaveasfilename", return_value=str(folder/"screen.csv")):
            app.export_page()
        with (folder/"screen.csv").open(encoding="utf-8-sig") as handle:
            self.assertEqual(len(list(csv.reader(handle))), 51)
        app.switch("Portfolio")
        app.db.put(app.book.get(), app.sym, 5, 200)
        app.positions()
        self.assertEqual(len(app.book_table.data), 1)
        with patch("app.filedialog.asksaveasfilename", return_value=str(folder/"holdings.csv")):
            app.export_page()
        self.assertTrue((folder/"holdings.csv").exists())
        app.switch("Journal")
        app.post("Signal")
        app.post("My offline test note.", True)
        self.assertEqual(len(app.db.messages(app.sym)), 3)
        with patch("app.filedialog.asksaveasfilename", return_value=str(folder/"chat.txt")):
            app.export_page()
        self.assertIn("My offline test note.", (folder/"chat.txt").read_text("utf-8-sig"))
        app.source.set(SOURCES[2])
        app.change_source()
        self.assertFalse(app.quotes)
        self.assertFalse(app.db.messages(app.sym))
        sample = folder/"sample.csv"
        sample.write_text("Symbol,Date,Open,High,Low,Close,Volume\nINFY,2026-01-02,10,13,9,12,100\n")
        with patch("app.filedialog.askopenfilename", return_value=str(sample)):
            app.import_bars()
        root.update()
        self.assertEqual(app.chart.q.price, 12)
        self.assertEqual(app.chart.q.source, "CSV")
        app.fullscreen(True)
        root.update()
        app.fullscreen(False)
        root.update()
        self.assertFalse(errors, errors)
        print("Smoke test outputs:", folder)


if __name__ == "__main__":
    unittest.main()
