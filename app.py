"""PulseDesk • Fullscreen Tkinter market research desktop for NSE-listed stocks."""
import argparse
import logging
import os
import queue
import sqlite3
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

import pandas as pd
from analytics import MIX, RULES, WINDOWS, FIELDS, Quote, calculate, NA, number, pct, screen
from charts import Chart, RANGES, PANEL, BG, RAISED, EDGE, MUTED, WHITE, MINT, DOWN, GOLD, BLUE
from ledger import Store, portfolio, answer, csv_file
from market import INDEX, now, during_session, refresh, seed_members, parse_members, file_histories
from widgets import style, font, box, label, button, entry, combo, separator, Table, tone, signal_color

TABS = ("Market", "Screener", "Portfolio", "Journal")
INTERVALS = {"Manual": 0, "1 min": 60, "5 min": 300, "15 min": 900}
SOURCES = ["Yahoo Finance", "Demo", "CSV files"]
GAIN = ["No limit", "10%", "15%", "25%", "35%", "50%", "100%"]
SCAN_COLS = [("Symbol", 118), ("Price ₹", 92), ("Day", 80), ("30D", 78), ("90D", 78),
             ("180D", 78), ("1Y", 78), ("Base ₹", 89), ("Vol Δ", 91), ("Signal", 84),
             ("Bar date", 105), ("Source", 83), ("Base date", 103)]
BOOK_COLS = [("Symbol", 125), ("Shares", 68), ("Avg ₹", 91), ("Price ₹", 92),
             ("Invested ₹", 112), ("Value ₹", 115), ("P&L ₹", 110), ("P&L %", 90),
             ("Bar date", 100), ("Source", 90)]


def left(w, gap=7, **kw):
    w.pack(side="left", padx=(0, gap), **kw)
    return w


def right(w, gap=7, **kw):
    w.pack(side="right", padx=(gap, 0), **kw)
    return w


def strip(parent, x=15, y=10, bg=None):
    f = box(parent, bg)
    f.pack(fill="x", padx=x, pady=y)
    return f


def string(s=""):
    return tk.StringVar(value=s)


def scan_values(r):
    return [r[0], number(r[1]), *(pct(v) for v in r[2:7]), number(r[7]), pct(r[8]), *r[9:]]


def holding_values(r):
    return [r[0], f"{r[1]:,}", *(number(v) for v in r[2:7]), pct(r[7]), r[8], r[9]]


class Desktop:
    def __init__(self, root, folder, demo=False, windowed=False, start=True):
        self.root, self.folder = root, Path(folder)
        root.title("PulseDesk   /   NIFTY 50")
        root.minsize(1024, 640)
        root.geometry(f"{min(root.winfo_screenwidth()-25,1350)}x{min(root.winfo_screenheight()-75,820)}+8+8")
        self.full = not windowed
        root.attributes("-fullscreen", self.full)
        style(root)
        self.closed = False
        self.generation = 0
        self.feed_lock = threading.Lock()
        self.events = queue.Queue()
        self.timer = self.poller = self.clock_job = None
        self.source = string(SOURCES[int(demo)])
        self.interval = string("5 min")
        self.rule = string(MIX)
        self.period = string("90D")
        self.kind = string("Candles")
        self.markers = tk.BooleanVar(value=True)
        self.sym = "RELIANCE"
        self.tab = TABS[0]
        self.search = string()
        self.only_star = False
        self.scan_search = string()
        self.window = string("90D")
        self.gain = string("10%")
        self.want = string("Any")
        self.book = string("My portfolio")
        self.journal_sym = string(self.sym)
        self.prompt = string()
        self.read_workspace()
        self.build()
        self.switch(self.tab)
        root.bind("<F11>", lambda e: self.fullscreen())
        root.bind("<Escape>", lambda e: self.fullscreen(False))
        root.bind("<F5>", lambda e: self.run_refresh())
        root.bind("<Control-f>", lambda e: self.find())
        root.bind("<Control-s>", lambda e: self.export_chart() if self.tab == TABS[0] else self.export_page())
        root.bind("<F1>", lambda e: self.help())
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.tick()
        if start:
            self.root.after(100, self.run_refresh)
            self.poll()

    @property
    def demo(self):
        return self.source.get() == SOURCES[1]

    @property
    def files(self):
        return self.source.get() == SOURCES[2]

    def read_workspace(self):
        filename = "files.sqlite3" if self.files else ("demo.sqlite3" if self.demo else "research.sqlite3")
        self.db = Store(self.folder / filename)
        self.members = self.db.get("universe") or seed_members()
        self.list_info = self.db.get("list_info", "Bundled list · 29 Dec 2026")
        self.book.set(self.db.get("book", "My portfolio"))
        self.starred = set(self.db.get("stars", []))
        self.sym = self.db.get("symbol", "RELIANCE")
        if self.sym not in self.members:
            self.sym = next(iter(self.members))
        self.journal_sym.set(self.sym)
        self.interval.set(self.db.get("interval", "5 min"))
        self.rule.set(self.db.get("rule", MIX))
        self.quotes = {}
        self.busy = False
        self.list_checked = self.db.get("last_check")
        self.update_info = ""

    def build(self):
        top = box(self.root, PANEL, height=58)
        top.pack(fill="x")
        top.pack_propagate(False)
        mark = tk.Canvas(top, height=33, width=34, highlightthickness=0, bg=PANEL)
        mark.create_polygon(2, 17, 10, 17, 15, 5, 21, 24, 25, 13, 33, 13,
                            33, 17, 28, 17, 21, 33, 15, 15, 12, 21, 2, 21, fill=MINT)
        mark.pack(side="left", padx=(16, 6))
        left(label(top, "PulseDesk", 21, WHITE, True), 20)
        self.nav = {}
        for name in TABS:
            frame = left(box(top), 3, fill="y")
            line = box(frame, PANEL, height=3)
            line.pack(side="bottom", fill="x")
            b = button(frame, name, lambda n=name: self.switch(n), "plain", 11)
            b.pack(expand=True, fill="both")
            self.nav[name] = (b, line)
        right(button(top, "×", self.close, "plain", 10), 8).configure(font=font(21))
        self.expand = right(button(top, "F11", self.fullscreen, "plain", 7), 2)
        right(button(top, "Help", self.help, "plain", 8), 0)
        self.update_btn = right(button(top, "Refresh", self.run_refresh, "primary", 12), 6)
        self.interval_box = right(combo(top, self.interval, INTERVALS, self.reschedule, 7), 6)
        self.source_box = right(combo(top, self.source, SOURCES, self.change_source, 13), 6)
        self.status = box(self.root, PANEL, height=32)
        self.status.pack(fill="x", side="bottom")
        self.status.pack_propagate(False)
        self.status_msg = left(label(self.status, size=12, color=MUTED), 0)
        self.status_msg.pack_configure(padx=15)
        self.clock = right(label(self.status, size=12, color=WHITE, bold=True), 12)
        self.notice = right(label(self.status, size=12, color=GOLD), 8)
        self.pages = {}
        for name in TABS:
            self.pages[name] = box(self.root, BG)
        self.make_market(self.pages[TABS[0]])
        self.make_scan(self.pages[TABS[1]])
        self.make_book(self.pages[TABS[2]])
        self.make_journal(self.pages[TABS[3]])
        self.source_note()

    def source_note(self):
        self.notice.config(text="OFFLINE   /   Imported CSV" if self.files else
                           ("DEMO   /   Simulated prices" if self.demo else "Yahoo Finance   /   Quotes may be delayed"))
        self.interval_box.config(state="disabled" if self.demo or self.files else "readonly")
        self.update_btn.config(text="Import…" if self.files else "Refresh", state="normal")

    def switch(self, name):
        if name == "Journal" and self.tab != name:
            self.journal_sym.set(self.sym)
        self.pages[self.tab].pack_forget()
        self.tab = name
        self.pages[name].pack(fill="both", expand=True, padx=14, pady=12)
        for n, (b, line) in self.nav.items():
            b.configure(fg=MINT if name == n else MUTED)
            line.configure(bg=MINT if name == n else PANEL)
        self.redraw()
        if name == "Journal":
            self.chat_history()

    def make_market(self, page):
        stats = strip(page, 0, (0, 11), PANEL)
        self.stats = []
        for i, caption in enumerate(("NIFTY 50", "MARKET BREADTH", "TOP GAINER", "TOP LOSER")):
            stats.columnconfigure(i, weight=1, uniform="stats")
            card = box(stats)
            card.grid(row=0, column=i, sticky="ew", padx=16, pady=11)
            label(card, caption, 11, MUTED, True).pack(anchor="w")
            row = strip(card, 0, (2, 0))
            main = left(label(row, NA, 17, WHITE, True), 10)
            detail = left(label(row, "", 13, MINT, True), 0)
            self.stats.append((main, detail))
        area = box(page)
        area.pack(fill="both", expand=True)
        side = box(area, PANEL, width=352)
        side.pack(side="left", fill="y", padx=(0, 11))
        side.pack_propagate(False)
        head = strip(side, 13, (10, 7))
        self.watch_title = left(label(head, "NIFTY 50", 16, WHITE, True))
        self.pin_filter = right(button(head, "★  Saved", self.star_filter, "normal", 9), 0)
        self.search_box = entry(side, self.search)
        self.search_box.pack(fill="x", padx=13, pady=(0, 7))
        self.search_box.bind("<Return>", self.first_match)
        self.search.trace_add("write", lambda *_: self.watch())
        search_hint = strip(side, 13, (0, 8))
        left(label(search_hint, "Search symbol or company", 12, MUTED))
        right(label(search_hint, "Ctrl + F", 11, MUTED), 0)
        bottom = box(side)
        bottom.pack(side="bottom", fill="x", padx=12, pady=8)
        self.list_status = left(label(bottom, size=11, color=MUTED), 2)
        right(button(bottom, "List…", self.import_members, "plain", 5), 0)
        self.watch_table = Table(side, [("Symbol", 111), ("Price ₹", 84), ("Day", 72), ("Signal", 71)],
                                 lambda r: [r[0], number(r[1]), pct(r[2]), r[3]],
                                 lambda r: tone(r[2]), horizontal=False)
        self.watch_table.tree.bind("<<TreeviewSelect>>", self.watch_select)
        main = box(area, PANEL)
        main.pack(fill="both", expand=True)
        head = strip(main, 18, (13, 0))
        self.ticker = left(label(head, size=22, bold=True), 12)
        self.price = left(label(head, size=22, bold=True), 11)
        self.delta = left(label(head, size=15, bold=True))
        self.star_btn = right(button(head, "☆ Save", self.star, pad=8), 0)
        right(button(head, "+ Holding", lambda: self.edit_position(self.sym), pad=9))
        right(button(head, "Journal", lambda: self.switch("Journal"), "plain", 7))
        sub = strip(main, 18, (2, 11))
        self.asof = right(label(sub, size=12, color=MUTED), 0)
        self.company = left(label(sub, size=13, color=MUTED))
        separator(main)
        controls = strip(main, 14, 9)
        self.period_btns = {}
        for p in RANGES:
            self.period_btns[p] = left(button(controls, p, lambda x=p: self.range(x), "plain", 9), 2)
        self.rule_menu = right(combo(controls, self.rule, RULES, self.rule_changed, 15), 0)
        right(combo(controls, self.kind, ["Candles", "Line"], self.display, 9), 8)
        self.marker_check = right(tk.Checkbutton(controls, text="Signals", variable=self.markers, font=font(12),
                                                fg=MUTED, bg=PANEL, selectcolor=EDGE, bd=0, activebackground=PANEL,
                                                activeforeground=MINT, command=self.display), 4)
        self.bar_info = label(main, "", 12, MUTED)
        self.bar_info.pack(anchor="w", padx=18, pady=(1, 3))
        self.signal_box = box(main, RAISED)
        self.signal_box.pack(side="bottom", fill="x", padx=14, pady=(0, 13))
        self.signal_label = left(label(self.signal_box, size=16, bold=True), 10)
        self.signal_label.pack_configure(padx=(14, 12), pady=12)
        right(button(self.signal_box, "Export…", self.export_chart, "primary", 10), 0).pack_configure(padx=9)
        self.reason = left(label(self.signal_box, size=13, color=WHITE, justify="left"), 0)
        self.reason.bind("<Configure>", lambda e: self.reason.configure(wraplength=max(265, e.width))
                         if e.width > 265 and e.width < self.reason.winfo_reqwidth() else None)
        self.chart = Chart(main, lambda s: self.bar_info.config(text=s))

    def make_scan(self, page):
        head = strip(page, 2, (4, 14))
        left(label(head, "Performance screener", 23, WHITE, True), 12)
        self.scan_count = left(label(head, size=13, color=MUTED))
        right(button(head, "Export CSV", self.export_page, "primary"), 0)
        right(button(head, "Open chart", lambda: self.scan_table.open()))
        panel = box(page, PANEL)
        panel.pack(fill="both", expand=True)
        row = strip(panel, 15, 16)
        for label_text, var, opts, width, cb in [
                ("Lookback", self.window, WINDOWS, 7, self.scan_sort),
                ("Minimum rise", self.gain, GAIN, 9, self.scan),
                ("Indicator", self.rule, RULES, 15, self.rule_changed),
                ("Signal", self.want, ["Any", "BUY", "HOLD", "SELL"], 8, self.scan),
                ("Search company", self.scan_search, None, 18, None)]:
            group = left(box(row), 17)
            label(group, label_text, 12, MUTED).pack(anchor="w", pady=(0, 5))
            widget = combo(group, var, opts, cb, width) if opts else entry(group, var, width)
            widget.pack()
        left(button(row, "Reset", self.reset_scan, "normal"), 0, anchor="s")
        self.scan_search.trace_add("write", lambda *_: self.scan())
        footer = box(panel)
        footer.pack(side="bottom", fill="x", padx=14, pady=11)
        self.scan_hint = label(footer, size=12, color=MUTED)
        self.scan_hint.pack(anchor="w")
        self.scan_table = Table(panel, SCAN_COLS, scan_values,
                                lambda r: tone(r[3+list(WINDOWS).index(self.window.get())]), self.open_sym)
        self.scan_table.sort_by = 4
        self.scan_table.desc = True

    def make_book(self, page):
        head = strip(page, 2, (4, 14))
        left(label(head, "Portfolio", 23, WHITE, True), 15)
        self.books = left(combo(head, self.book, self.db.books(), self.positions, 20))
        left(button(head, "+ New portfolio", self.new_book, "plain"))
        right(button(head, "+ Add holding", self.edit_position, "primary"), 0)
        right(button(head, "Export CSV", self.export_page))
        cards = strip(page, 0, (0, 12), PANEL)
        self.money = []
        for caption in ("INVESTED", "MARKET VALUE", "UNREALISED P&L", "RETURN"):
            card = left(box(cards), 0, fill="x", expand=True)
            label(card, caption, 11, MUTED, True).pack(anchor="w", padx=15, pady=(14, 4))
            val = label(card, NA, 20, WHITE, True)
            val.pack(anchor="w", padx=15, pady=(0, 15))
            self.money.append(val)
        panel = box(page, PANEL)
        panel.pack(fill="both", expand=True)
        row = strip(panel, 14, 12)
        left(label(row, "Holdings", 17, WHITE, True), 15)
        self.book_info = left(label(row, size=12, color=MUTED))
        right(button(row, "Remove", self.remove_position, "warn"), 0)
        right(button(row, "Edit", lambda: self.with_position(self.edit_position)))
        right(button(row, "Open chart", lambda: self.with_position(self.open_sym)))
        label(panel, "  Values use the latest available prices. P&L excludes dividends, taxes and fees. "
              "Changes here only update your local records.", 12, MUTED).pack(side="bottom", anchor="w", pady=12)
        self.book_table = Table(panel, BOOK_COLS, holding_values, lambda r: tone(r[6]), self.open_sym)
        self.book_table.message = "No holdings yet.\nUse + Add holding to record shares."

    def make_journal(self, page):
        head = strip(page, 2, (4, 14))
        left(label(head, "Stock journal", 23, WHITE, True), 18)
        self.journal_symbols = left(combo(head, self.journal_sym, self.members, self.chat_history, 14), 10)
        left(button(head, "Open chart", lambda: self.open_sym(self.journal_sym.get())))
        right(button(head, "Export chat", self.export_page, "primary"), 0)
        panel = box(page, PANEL)
        panel.pack(fill="both", expand=True)
        head = strip(panel, 18, 15)
        left(label(head, "Notes & data chat", 17, WHITE, True), 15)
        left(label(head, "Saved on this computer  •  Local rule-based replies", 13, MUTED))
        separator(panel)
        footer = box(panel)
        footer.pack(side="bottom", fill="x", padx=17, pady=15)
        chips = strip(footer, 0, (0, 10))
        left(label(chips, "Look up", 12, MUTED), 12)
        for topic in ["Price", "Returns", "Signal", "Volume", "RSI", "MACD"]:
            left(button(chips, topic, lambda s=topic: self.post(s)))
        line = box(footer)
        line.pack(fill="x")
        right(button(line, "Ask data", lambda: self.post(self.prompt.get()), "primary"), 0)
        right(button(line, "Save note", lambda: self.post(self.prompt.get(), True)))
        field = left(entry(line, self.prompt), 10, expand=True, fill="x")
        field.bind("<Return>", lambda e: self.post(self.prompt.get(), True))
        label(footer, "Enter saves a private note. Use Ask data for a price, signal or return lookup.",
              12, MUTED).pack(anchor="w", pady=(6, 0))
        self.chat = tk.Text(panel, padx=20, pady=15, wrap="word", font=font(15), bg=PANEL, fg=WHITE,
                            relief="flat", bd=0, spacing3=4, height=8, cursor="arrow")
        bar = ttk.Scrollbar(panel, command=self.chat.yview)
        self.chat.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.chat.pack(fill="both", expand=True)
        for name, c in [("Me", BLUE), ("PulseDesk", MINT), ("Note", GOLD)]:
            self.chat.tag_configure(name, foreground=c, font=font(13, True), spacing1=8)

    def write_status(self, msg, color=MUTED):
        self.status_msg.configure(text=msg, fg=color)

    def tick(self):
        self.clock.config(text=now().strftime("%d %b    %H:%M:%S IST"))
        self.clock_job = self.root.after(1000, self.tick)

    def fullscreen(self, flag=None):
        self.full = not self.full if flag is None else flag
        self.root.attributes("-fullscreen", self.full)

    def find(self):
        self.switch("Market")
        self.search_box.focus_set()
        self.search_box.select_range(0, "end")

    def rule_changed(self):
        self.db.set("rule", self.rule.get())
        self.redraw()

    def redraw(self):
        if self.tab == "Market":
            self.watch()
            self.display()
            self.summary()
        elif self.tab == "Screener":
            self.scan()
        elif self.tab == "Portfolio":
            self.positions()

    def summary(self):
        q = self.quotes.get(INDEX)
        main, detail = self.stats[0]
        main.config(text=number(q.price) if q else NA)
        detail.config(text=pct(q.day) if q else "", fg=tone(q.day if q else None))
        qs = [self.quotes[s] for s in self.members if s in self.quotes and self.quotes[s].day is not None]
        newest = max((v.date for v in qs), default=None)
        qs = [v for v in qs if v.date == newest]
        adv = [v for v in qs if v.day > 0]
        dec = [v for v in qs if v.day < 0]
        self.stats[1][0].config(text=f"{len(adv)} up", fg=MINT)
        self.stats[1][1].config(text=f"{len(dec)} down  /  {len(qs)}", fg=DOWN)
        for i, winner in [(2, max(adv, key=lambda v: v.day, default=None)),
                          (3, min(dec, key=lambda v: v.day, default=None))]:
            main, detail = self.stats[i]
            main.config(text=winner.symbol if winner else NA)
            detail.config(text=pct(winner.day) if winner else "", fg=tone(winner.day if winner else None))

    def watch(self):
        query = self.search.get().strip().upper()
        rows = []
        for sym, name in self.members.items():
            if self.only_star and sym not in self.starred:
                continue
            if query not in (sym + " " + name).upper():
                continue
            q = self.quotes.get(sym)
            rows.append((sym, q.price if q else None, q.day if q else None,
                         q.signal(self.rule.get()) if q else NA))
        self.watch_title.config(text=f"{'Saved' if self.only_star else 'NIFTY 50'}   ·   {len(rows)}")
        self.list_status.config(text=self.list_info)
        self.watch_table.message = ("Star a share to save it here." if self.only_star and not self.starred
                                    else "No matching shares.")
        self.watch_table.set(rows, self.sym)

    def first_match(self, event=None):
        if self.watch_table.data:
            self.open_sym(self.watch_table.data[0][0])

    def watch_select(self, event=None):
        sym = self.watch_table.selected()
        if sym and sym != self.sym and self.tab == "Market":
            self.sym = sym
            self.db.set("symbol", sym)
            self.display()

    def open_sym(self, sym):
        self.sym = sym
        self.only_star = False
        self.pin_filter.config(text="★  Saved")
        self.search.set("")
        self.db.set("symbol", sym)
        self.switch("Market")
        if self.watch_table.tree.exists(sym):
            self.watch_table.tree.see(sym)

    def star(self):
        self.starred.symmetric_difference_update({self.sym})
        self.db.set("stars", sorted(self.starred))
        self.watch()
        self.display()

    def star_filter(self):
        self.only_star = not self.only_star
        self.pin_filter.config(text="All shares" if self.only_star else "★  Saved")
        self.watch()

    def range(self, p):
        self.period.set(p)
        self.display(reset=True)

    def display(self, reset=False):
        q, rule = self.quotes.get(self.sym), self.rule.get()
        self.ticker.config(text=self.sym)
        self.company.config(text=self.members.get(self.sym, "Outside current index"))
        self.price.config(text="₹" + number(q.price) if q else NA)
        self.delta.config(text=pct(q.day) if q else "", fg=tone(q.day if q else None))
        self.star_btn.config(text="★ Saved" if self.sym in self.starred else "☆ Save",
                             fg=GOLD if self.sym in self.starred else WHITE)
        if q:
            source = "SIMULATED" if q.source == "Demo" else q.source
            stamp = f"{q.minute} IST" if q.minute else "daily"
            self.asof.config(text=f"{source}   ·   {q.date:%d %b %Y}   ·   {stamp}",
                             fg=MUTED if q.source == "Yahoo" else GOLD)
        else:
            self.asof.config(text="No bars loaded", fg=MUTED)
        for p, b in self.period_btns.items():
            active = self.period.get() == p
            b.config(fg=MINT if active else MUTED, bg="#17443f" if active else PANEL)
        signal = q.signal(rule) if q else NA
        self.signal_label.config(text=signal, fg=signal_color(signal))
        self.reason.config(text=q.explanation(rule) if q else "No signal without data.")
        self.chart.show(q, self.period.get(), self.kind.get(), rule, self.markers.get(), reset)

    def scan_sort(self):
        self.scan_table.sort_by = 3 + list(WINDOWS).index(self.window.get())
        self.scan_table.desc = True
        self.scan()

    def reset_scan(self):
        self.window.set("90D")
        self.gain.set(GAIN[0])
        self.want.set("Any")
        self.scan_search.set("")
        self.scan_sort()

    def scan(self):
        period, gain = self.window.get(), self.gain.get()
        minimum = None if gain == GAIN[0] else int(gain[:-1])
        rows = screen(self.quotes, self.members, self.rule.get(), period, minimum,
                      self.want.get(), self.scan_search.get())
        n = sum(s in self.quotes for s in self.members)
        self.scan_count.config(text=f"{len(rows)} matches   /   {n} of {len(self.members)} priced")
        self.scan_table.message = ("No matches. Lower the threshold or reset filters." if n
                                   else "Waiting for price history. Refresh or try Demo.")
        self.scan_table.set(rows)
        self.scan_hint.config(text=f"Base price and volume change use {period}.  "
                              "Double-click a symbol to open its chart.  Dash = insufficient history.  "
                              "Check dates and sources before using a result.")


    def positions(self):
        self.books.config(values=self.db.books())
        self.db.set("book", self.book.get())
        rows, (cost, marked, profit, rate, missing) = portfolio(self.db.positions(self.book.get()), self.quotes)
        self.book_table.set(rows)
        self.money[0].config(text="₹" + number(cost))
        complete = not missing and bool(rows)
        self.money[1].config(text="₹" + number(marked) if complete else NA)
        self.money[2].config(text="₹" + number(profit) if complete else NA,
                             fg=tone(profit if complete else None))
        self.money[3].config(text=pct(rate) if complete else NA, fg=tone(rate if complete else None))
        self.book_info.config(text=f"{len(rows)} holdings   ·   {missing} missing prices"
                              + ("   ·   Totals withheld" if missing else ""),
                              fg=GOLD if missing else MUTED)

    def with_position(self, func):
        sym = self.book_table.selected()
        if sym:
            func(sym)
        else:
            self.write_status("Select a holding first.", GOLD)

    def new_book(self):
        title = simpledialog.askstring("New portfolio", "Portfolio name", parent=self.root)
        if title:
            try:
                self.db.new_book(title)
                self.book.set(title.strip())
                self.positions()
            except (ValueError, sqlite3.IntegrityError) as exc:
                messagebox.showerror("Portfolio", "That name already exists." if isinstance(exc, sqlite3.IntegrityError)
                                     else str(exc), parent=self.root)

    def dialog(self, title, width=440, height=320):
        win = tk.Toplevel(self.root)
        win.configure(bg=PANEL)
        win.title(title)
        win.transient(self.root)
        x = self.root.winfo_rootx() + (self.root.winfo_width()-width)//2
        y = self.root.winfo_rooty() + (self.root.winfo_height()-height)//2
        win.geometry(f"{width}x{height}+{max(0,x)}+{max(0,y)}")
        win.resizable(False, False)
        win.bind("<Escape>", lambda e: win.destroy())
        win.grab_set()
        win.focus_set()
        return win

    def edit_position(self, symbol=None):
        win = self.dialog("Holding", 440, 354)
        book = self.book.get()
        positions = {s: (n, c) for s, n, c in self.db.positions(book)}
        sym, qty, cost = string(symbol or self.sym), string(), string()
        label(win, book, 19, WHITE, True).pack(anchor="w", padx=22, pady=(18, 6))
        hint = label(win, "", 12, MUTED)
        hint.pack(anchor="w", padx=22, pady=(0, 12))

        def prefill():
            exists = sym.get() in positions
            n, c = positions.get(sym.get(), ("", ""))
            qty.set(n)
            cost.set(c)
            hint.config(text="Editing totals for this holding. Saving replaces the old values."
                        if exists else "Record a position. This does not place an order.")

        def save(event=None):
            try:
                self.db.put(book, sym.get(), qty.get(), cost.get())
            except ValueError as exc:
                messagebox.showwarning("Check holding", str(exc), parent=win)
                return
            win.destroy()
            self.positions()
            self.write_status(f"{sym.get()} saved in {book}.", MINT)

        for cap, var in (("NSE symbol", sym), ("Total shares", qty), ("Average cost ₹", cost)):
            row = strip(win, 22, 8)
            left(label(row, cap, 14))
            field = (combo(row, var, sorted(set(self.members) | set(positions) | {sym.get()}), prefill, 18)
                     if var is sym else entry(row, var, 21))
            right(field, 0)
            if var is qty:
                field.focus_set()
        prefill()
        row = strip(win, 22, (19, 10))
        right(button(row, "Save holding", save, "primary"), 0)
        right(button(row, "Cancel", win.destroy, "plain"))
        win.bind("<Return>", save)

    def remove_position(self):
        def remove(s):
            if messagebox.askyesno("Remove holding", f"Remove {s} from {self.book.get()}?", parent=self.root):
                self.db.remove(self.book.get(), s)
                self.positions()
        self.with_position(remove)

    def chat_history(self):
        sym = self.journal_sym.get()
        self.journal_symbols.config(values=sorted(set(self.members) | set(self.db.noted()) | {sym}))
        self.chat.config(state="normal")
        self.chat.delete("1.0", "end")
        records = self.db.messages(sym)
        if not records:
            self.chat.insert("end", f"{sym}   /   No entries yet\n", "PulseDesk")
            self.chat.insert("end", "Save an observation or select a lookup below to get started.")
        for stamp, author, body in records:
            self.chat.insert("end", f"{author}   ·   {stamp}\n", author)
            self.chat.insert("end", body + "\n\n")
        self.chat.config(state="disabled")
        self.chat.see("end")

    def post(self, prompt, note=False):
        if not prompt.strip():
            return
        sym = self.journal_sym.get()
        self.db.note(sym, prompt, "Note" if note else "Me")
        if not note:
            self.db.note(sym, answer(self.quotes.get(sym), self.rule.get(), prompt), "PulseDesk")
        if self.prompt.get() == prompt:
            self.prompt.set("")
        self.chat_history()

    def save_file(self, filename, extensions, writer):
        ext = extensions[0]
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension="."+ext,
                                            initialfile=filename+"."+ext, filetypes=[
                                                (e.upper(), "*."+e) for e in extensions])
        if path:
            try:
                if Path(path).suffix.lower().lstrip(".") not in extensions:
                    raise ValueError("Choose a supported file extension.")
                writer(path)
                self.write_status("Saved   /   " + Path(path).name, MINT)
            except Exception as exc:
                logging.exception("Saving a file")
                messagebox.showerror("Cannot save file", str(exc), parent=self.root)

    def export_chart(self):
        if not self.chart.q:
            self.write_status("Load a chart before exporting.", GOLD)
            return
        win = self.dialog("Export chart", 415, 326)
        label(win, self.sym + "   /   Export", 19, WHITE, True).pack(anchor="w", padx=22, pady=(18, 7))
        label(win, "Save the visible chart or its daily data and signals.", 13, MUTED).pack(anchor="w", padx=22)

        def choose(ext):
            win.destroy()
            q = self.chart.q
            name = f"{q.symbol}_{q.source}_{self.period.get()}_{q.date}"
            if ext == "csv":
                frame = self.chart.visible.copy()
                frame.insert(0, "Source", q.source)
                frame.insert(0, "Symbol", q.symbol)
                self.save_file(name, [ext], lambda p: frame.to_csv(p, index_label="Date",
                               encoding="utf-8-sig", float_format="%.6f"))
            else:
                self.save_file(name, [ext], self.chart.save)
        for txt, ext in (("PNG image", "png"), ("PDF document", "pdf"),
                         ("SVG vector chart", "svg"), ("CSV data & indicators", "csv")):
            button(win, txt, lambda e=ext: choose(e)).pack(fill="x", padx=22, pady=(12, 0))

    def export_page(self):
        tag = ("CSV" if self.files else ("Demo" if self.demo else "Market")) + "_" + str(now().date())
        if self.tab == "Journal":
            sym = self.journal_sym.get()
            body = "\n\n".join(f"{stamp}  |  {author}\n{text}" for stamp, author, text in self.db.messages(sym))
            if not body:
                self.write_status("The journal is empty.", GOLD)
                return
            self.save_file(sym+"_"+tag, ["txt"], lambda p: Path(p).write_text(
                f"PulseDesk  /  {sym}  /  {tag}\n\n"+body, encoding="utf-8-sig"))
            return
        if self.tab == "Screener":
            prefix = [self.rule.get(), self.window.get(), self.gain.get(), self.want.get()]
            names = [x[0] for x in SCAN_COLS] + ["Rule", "Lookback", "Min rise", "Signal filter"]
            rows = [list(r) + prefix for r in self.scan_table.data]
        else:
            names = [x[0] for x in BOOK_COLS] + ["Portfolio"]
            rows = [list(r) + [self.book.get()] for r in self.book_table.data]
        self.save_file(self.tab+"_"+tag, ["csv"], lambda p: csv_file(p, names, rows))

    def import_members(self):
        if self.busy:
            self.write_status("Wait for the current refresh to finish.", GOLD)
            return
        path = filedialog.askopenfilename(parent=self.root, title="NIFTY 50 constituent list",
                                          filetypes=[("Index constituent CSV", "*.csv")])
        if not path:
            return
        try:
            members = parse_members(Path(path).read_text("utf-8-sig"))
        except (OSError, ValueError) as exc:
            messagebox.showerror("Invalid member list", str(exc), parent=self.root)
            return
        self.set_members(members, "Imported")
        if self.files:
            self.redraw()
        else:
            self.run_refresh()

    def import_bars(self):
        path = filedialog.askopenfilename(title="Import daily stock history", parent=self.root,
                                          filetypes=[("Daily OHLCV", "*.csv")])
        if not path:
            return
        try:
            header = pd.read_csv(path, nrows=0, encoding="utf-8-sig")
            fallback = None
            if "SYMBOL" not in {c.strip().upper() for c in header.columns}:
                fallback = simpledialog.askstring("Stock symbol", "NSE symbol for this file",
                                                  initialvalue=self.sym, parent=self.root)
                if not fallback:
                    return
                fallback = fallback.strip().upper()
            results = file_histories(path, self.members, fallback)
            quotes = []
            for sym, bars in results.items():
                if sym in self.quotes:
                    bars = pd.concat([self.quotes[sym].frame[FIELDS], bars])
                    bars = bars[~bars.index.duplicated(keep="last")].sort_index()
                quotes.append(Quote(sym, calculate(bars), "CSV", now().isoformat(timespec="seconds")))
            self.db.save_prices(quotes)
            self.quotes.update({q.symbol: q for q in quotes})
            self.open_sym(next(iter(results)))
            self.write_status(f"Imported daily history for {len(results)} symbols.", MINT)
        except (OSError, ValueError, KeyError, sqlite3.Error) as exc:
            messagebox.showerror("Could not import history", str(exc), parent=self.root)

    def set_members(self, members, source):
        self.members = members
        self.list_info = source + now().strftime(" · %d %b %Y")
        self.db.set("universe", members)
        self.db.set("list_info", self.list_info)
        self.list_checked = now().date().isoformat()
        self.db.set("last_check", self.list_checked)
        if self.sym not in members and self.sym not in self.db.held():
            self.sym = next(iter(members))

    def change_source(self):
        self.generation += 1
        if self.timer:
            self.root.after_cancel(self.timer)
            self.timer = None
        self.db.close()
        self.read_workspace()
        self.source_note()
        self.prompt.set("")
        self.only_star = False
        self.search.set("")
        self.pin_filter.config(text="★  Saved")
        self.redraw()
        self.chat_history()
        if self.files:
            self.quotes = {q.symbol:q for q in self.db.prices(
                set(self.members) | {INDEX} | self.db.held(), source="CSV")}
            self.redraw()
            self.write_status("Offline data. Choose Import to load daily CSV history.", GOLD)
        else:
            self.run_refresh()

    def run_refresh(self, automatic=False):
        if self.busy or self.closed:
            return
        if self.files:
            self.import_bars()
            return
        if self.timer:
            self.root.after_cancel(self.timer)
            self.timer = None
        t = now()
        self.busy = True
        self.update_btn.config(text="Updating", state="disabled")
        self.write_status("Loading prices…", MINT)
        generation = self.generation
        demo, members, sym, held = self.demo, self.members.copy(), self.sym, self.db.held()
        check = self.list_checked != t.date().isoformat()
        previous = {}
        if automatic and during_session(t):
            previous = {s:q for s,q in self.quotes.items() if q.source == "Yahoo"
                        and q.fetched.startswith(t.date().isoformat()) and (t.date()-q.date).days <= 6}
        if not demo:
            # Cached quotes are always marked, including symbols missing in a partial refresh.
            for q in self.quotes.values():
                q.source = "Cache"
            self.redraw()
        need_cache = not demo and not self.quotes
        def send(tag, payload):
            self.events.put((generation, tag, payload))
        def worker():
            if need_cache:
                try:
                    store = Store(self.folder / "research.sqlite3")
                    try:
                        cached = list(store.prices(set(members) | {INDEX, sym} | held))
                        if cached:
                            send("quotes", cached)
                    finally:
                        store.close()
                except Exception:
                    logging.exception("Cache")
            # yfinance has process-wide state. Avoid simultaneous downloads after mode switches.
            def cancelled():
                return generation != self.generation or self.closed
            if demo:
                refresh(send, members, sym, held, check, demo, previous, cancelled)
            else:
                with self.feed_lock:
                    if not cancelled():
                        refresh(send, members, sym, held, check, demo, previous, cancelled)
        threading.Thread(target=worker, name="MarketRefresh", daemon=True).start()

    def poll(self):
        dirty = False
        try:
            while True:
                generation, event, data = self.events.get_nowait()
                if generation != self.generation:
                    continue
                if event == "progress":
                    self.write_status(data)
                elif event == "members":
                    self.set_members(data, "NSE list")
                    dirty = True
                elif event == "list_failed":
                    if "fallback" not in self.list_info:
                        self.list_info = self.list_info.split(" · fallback")[0] + " · fallback"
                    dirty = True
                elif event == "quotes":
                    self.quotes.update({q.symbol: q for q in data})
                    dirty = True
                    try:
                        self.db.save_prices(data)
                    except (sqlite3.Error, OSError):
                        logging.exception("Cache write")
                        self.write_status("Price cache could not be updated.", GOLD)
                elif event in ("finish", "error"):
                    self.busy = False
                    self.update_btn.config(text="Refresh", state="normal")
                    if event == "finish":
                        ok, total, msg = data
                        details = f"   ·   {msg}" if msg else ""
                        self.update_info = f"{ok}/{total} updated at {now():%H:%M} IST{details}"
                        if ok < total:
                            self.update_info += "   ·   Others cached or missing"
                        self.write_status(self.update_info, MINT if ok == total and not self.demo else GOLD)
                    else:
                        self.write_status(data, GOLD)
                    self.reschedule()
        except queue.Empty:
            pass
        finally:
            self.poller = self.root.after(160, self.poll)
        if dirty:
            self.redraw()

    def reschedule(self):
        if self.timer:
            self.root.after_cancel(self.timer)
        self.timer = None
        self.db.set("interval", self.interval.get())
        interval = INTERVALS[self.interval.get()]
        if interval and not self.demo and not self.files and not self.busy:
            self.timer = self.root.after(interval * 1000, self.auto)

    def auto(self):
        self.timer = None
        t = now()
        minutes = t.hour * 60 + t.minute
        if during_session(t) or (t.weekday() < 5 and 930 <= minutes <= 960):
            self.run_refresh(automatic=True)
        else:
            self.reschedule()

    def help(self):
        win = self.dialog("PulseDesk   /   Guide", 665, 590)
        label(win, "Using PulseDesk", 22, WHITE, True).pack(anchor="w", padx=22, pady=(16, 10))
        items = [
            ("Market data", "NSE Indices supplies the symbol list. Yahoo Finance via yfinance supplies prices. "
             "Cache means an older download. Demo uses invented prices in a separate workspace."),
            ("Daily charts", "Hover to inspect a bar. Scroll to zoom and double-click to reset. "
             "Triangles mark a change into BUY or SELL. The current day can change until the close."),
            ("Rules", "Trend mix adds three votes from SMA 20 versus 50, MACD versus its signal and RSI "
             "above 55 or below 45. Other choices use price versus SMA, RSI extremes, Bollinger bands or MACD."),
            ("Screener", "Minimum rise is inclusive. The base is the last close on or before the calendar "
             "cutoff. Vol Δ compares those two sessions. Returns exclude cash dividends."),
            ("Shortcuts", "F11 toggles fullscreen. Esc leaves fullscreen. F5 refreshes data. Ctrl+F searches. "
             "Ctrl+S exports the current view. See README.md for setup and definitions."),
            ("Personal research only", "These are statistical rules, not forecasts or financial advice. "
             "Confirm prices independently. No brokerage connection or order execution is included.")]
        for title, text in items:
            label(win, title, 14, MINT, True).pack(anchor="w", padx=22, pady=(5, 1))
            label(win, text, 13, WHITE, wraplength=615, justify="left").pack(anchor="w", padx=22, pady=(0, 5))
        button(win, "Close", win.destroy, "primary").pack(anchor="e", padx=22, pady=10)

    def close(self):
        self.closed = True
        self.generation += 1
        for job in (self.timer, self.poller, self.clock_job):
            if job:
                self.root.after_cancel(job)
        self.db.close()
        self.root.destroy()


def main():
    args = argparse.ArgumentParser(description="PulseDesk NIFTY 50 desktop")
    args.add_argument("--demo", action="store_true", help="Offline synthetic data")
    args.add_argument("--windowed", action="store_true")
    args.add_argument("--data-dir", type=Path)
    opt = args.parse_args()
    folder = opt.data_dir or Path(os.getenv("LOCALAPPDATA", Path.home())) / "PulseDesk"
    folder.mkdir(exist_ok=True, parents=True)
    logging.basicConfig(filename=folder / "pulsedesk.log", level=logging.WARNING,
                        format="%(asctime)s %(levelname)s %(message)s", encoding="utf-8")
    root = tk.Tk()

    def report(typ, value, tb):
        logging.error("Tk error", exc_info=(typ, value, tb))
        messagebox.showerror("PulseDesk", f"{value}\nDetails in {folder / 'pulsedesk.log'}", parent=root)

    root.report_callback_exception = report
    app = Desktop(root, folder, opt.demo, opt.windowed)
    root.mainloop()


if __name__ == "__main__":
    main()

