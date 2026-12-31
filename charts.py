"""Embedded, zoomable daily charts with linked price, volume and oscillator panes."""
import numpy as np
from matplotlib.figure import Figure
from matplotlib.collections import LineCollection, PolyCollection
from matplotlib.ticker import MaxNLocator, FuncFormatter
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.lines import Line2D

from analytics import WINDOWS, MIX, MACD, RSI, BB, number, NA

PANEL = "#101c2b"
BG = "#09121e"
RAISED = "#1b2b3e"
EDGE = "#25374a"
MUTED = "#9bafc5"
WHITE = "#edf4fc"
MINT = "#43dfb8"
UP = "#29cbab"
DOWN = "#ff7386"
GOLD = "#f6c267"
LILAC = "#b2a2ff"
BLUE = "#6eafff"
RANGES = (*WINDOWS, "2Y")


def compact(v, _=0):
    for n, suffix in [(1e9, "B"), (1e6, "M"), (1e3, "k")]:
        if abs(v) >= n:
            return f"{v/n:.1f}{suffix}"
    return f"{v:.0f}"


class Chart:
    def __init__(self, parent, info):
        self.fig = Figure(figsize=(7, 4), dpi=100, facecolor=PANEL)
        self.canvas = FigureCanvasTkAgg(self.fig, master=parent)
        widget = self.canvas.get_tk_widget()
        widget.configure(height=220, width=360, bg=PANEL, highlightthickness=0)
        widget.pack(fill="both", expand=True)
        self.info = info
        self.key = self.q = self.back = None
        self.count = self.end = None
        self.canvas.mpl_connect("motion_notify_event", self.hover)
        self.canvas.mpl_connect("figure_leave_event", self.clear)
        self.canvas.mpl_connect("scroll_event", self.zoom)
        self.canvas.mpl_connect("button_press_event", self.click)
        self.canvas.mpl_connect("draw_event", self.background)

    def show(self, q, period, kind, rule, markers=True, reset=False):
        key = (q.symbol if q else "", period, kind, rule, markers)
        if key == self.key and q is self.q and not reset:
            return
        if key != self.key or reset:
            self.count = self.end = None
        self.key, self.q = key, q
        self.period, self.kind, self.rule, self.markers = period, kind, rule, markers
        self.draw()

    def draw(self):
        self.back = None
        self.fig.clear()
        self.axes = []
        self.guides = []
        if self.q is None:
            self.fig.text(.5, .52, "Waiting for price history", color=WHITE,
                          fontsize=15, weight="bold", ha="center")
            self.fig.text(.5, .42, "Refresh quotes or choose Demo to explore the charts.",
                          color=MUTED, fontsize=10, ha="center")
            self.info("")
            self.canvas.draw_idle()
            return
        d, rule = self.q.frame, self.rule
        start = d.index.searchsorted(d.index[-1] - WINDOWS[self.period]) if self.period in WINDOWS else 0
        end = min(self.end or len(d), len(d))
        if self.count is not None:
            start = max(0, end - self.count)
        self.visible = d.iloc[start:end]
        f = self.visible
        self.start = start
        x = np.arange(len(f))
        self.info(self.status(-1))
        oscillator = rule in (RSI, MACD)
        heights = [4.7, 1.0, 1.65] if oscillator else [5, 1.25]
        grid = self.fig.add_gridspec(len(heights), 1, height_ratios=heights,
                                     left=.029, right=.891, top=.90, bottom=.095, hspace=.09)
        for i in range(len(heights)):
            ax = self.fig.add_subplot(grid[i], facecolor=PANEL)
            self.axes.append(ax)
            ax.spines[:].set_visible(False)
            ax.yaxis.tick_right()
            ax.yaxis.set_major_locator(MaxNLocator(6 if i == 0 else 2, prune="both"))
            ax.tick_params(axis="both", length=0, pad=7, labelsize=8, colors=MUTED,
                           labelbottom=i == len(heights)-1)
            ax.grid(True, color=EDGE, linewidth=.54, alpha=.78)
            ax.set_axisbelow(True)
            ax.set_xlim(-1, len(x)+.7)
            ticks = np.unique(np.linspace(0, len(x)-1, min(7, len(x))).astype(int))
            fmt = "%d %b" if (f.index[-1] - f.index[0]).days < 270 else "%b '%y"
            ax.set_xticks(ticks, [f.index[j].strftime(fmt) for j in ticks])
            self.guides.append(ax.axvline(0, lw=.75, color=MUTED, ls="--", animated=True, visible=False))
        price, vol = self.axes[:2]
        self.horizontal = price.axhline(float(f.Close.iloc[-1]), lw=.65, color=MUTED, ls="--", animated=True, visible=False)
        self.guides.append(self.horizontal)
        close, op, hi, lo = (f[k].to_numpy() for k in ("Close", "Open", "High", "Low"))
        colors = np.where(close >= op, UP, DOWN)
        if self.kind == "Candles":
            wicks = [[(i, l), (i, h)] for i, l, h in zip(x, lo, hi)]
            width = .34
            rects = [[(i-width, a), (i+width, a), (i+width, b), (i-width, b)]
                     for i, a, b in zip(x, op, close)]
            price.add_collection(LineCollection(wicks, colors=colors, linewidths=.85))
            price.add_collection(PolyCollection(rects, facecolors=colors, edgecolors=colors, linewidths=.55))
        else:
            price.plot(x, close, color=MINT, lw=1.65, marker="o" if len(x) == 1 else None)
            price.fill_between(x, close, lo.min(), color=UP, alpha=.09)
        handles = []

        def line(ax, col, color, label=None):
            ax.plot(x, f[col], color=color, lw=1.28)
            handles.append(Line2D([], [], color=color, lw=2, label=label or col))

        if rule == BB:
            line(price, "SMA 20", GOLD)
            line(price, "Upper", BLUE, "Bands ±2σ")
            price.plot(x, f.Lower, color=BLUE, lw=1.1)
            price.fill_between(x, f.Lower, f.Upper, color=BLUE, alpha=.08)
        elif rule.startswith("SMA"):
            line(price, rule, GOLD)
        else:
            line(price, "SMA 20", GOLD)
            if rule == MIX:
                line(price, "SMA 50", LILAC)
        if self.markers:
            signals = d["Signal " + rule]
            changed = (signals != signals.shift()) & signals.shift().notna()
            pad = max(.025*(hi.max()-lo.min()), .001*close[-1])
            for label, marker, color, ys in (("BUY", "^", MINT, lo - pad), ("SELL", "v", DOWN, hi + pad)):
                mask = (changed & (signals == label)).iloc[start:end].to_numpy()
                price.scatter(x[mask], ys[mask], marker=marker, s=35 if len(x) < 150 else 15,
                              c=color, linewidths=.4, edgecolors=BG, zorder=5)
                handles.append(Line2D([], [], color=color, marker=marker, lw=0,
                                      markersize=5, label=label.title()))
        price.autoscale_view(scalex=False)
        price.margins(y=.12)
        price.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:,.2f}"))
        last_color = MINT if close[-1] >= op[-1] else DOWN
        price.axhline(close[-1], color=last_color, lw=.7, dashes=[4, 4], alpha=.83)
        price.text(1.006, close[-1], f"{close[-1]:,.2f}", ha="left", va="center", fontsize=8,
                   transform=price.get_yaxis_transform(), color=BG, weight="bold",
                   bbox=dict(boxstyle="round,pad=.24", facecolor=last_color, edgecolor="none"))
        vol.vlines(x, 0, f.Volume.fillna(0), color=colors,
                   lw=min(7, max(.7, 295/len(x))), alpha=.7)
        vol.set_ylim(0, max(1, f.Volume.fillna(0).max()*1.17))
        vol.yaxis.set_major_formatter(FuncFormatter(compact))
        vol.text(.004, .87, "VOLUME", transform=vol.transAxes, color=MUTED, fontsize=7, va="top",
                 bbox={"facecolor": PANEL, "edgecolor": "none", "pad": 1, "alpha": .9})
        if oscillator:
            ax = self.axes[-1]
            if rule == RSI:
                ax.axhspan(30, 70, color=LILAC, alpha=.07)
                ax.set_ylim(0, 100)
                ax.set_yticks([30, 70])
                for y in (30, 70):
                    ax.axhline(y, color=MUTED, dashes=[3, 4], lw=.75)
                line(ax, RSI, LILAC)
            else:
                ax.vlines(x, 0, f.Histogram, color=np.where(f.Histogram >= 0, UP, DOWN),
                          alpha=.62, lw=min(6, max(.7, 270/len(x))))
                line(ax, "MACD", BLUE)
                line(ax, "Trigger", LILAC, "Signal")
        self.fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(.02, .994),
                        frameon=False, ncol=len(handles), labelcolor=MUTED, fontsize=8,
                        handlelength=1.4, columnspacing=1.3)
        self.canvas.draw_idle()

    def status(self, j):
        r = self.visible.iloc[j]
        return (f"{r.name:%d %b %Y}     O  {number(r.Open)}     H  {number(r.High)}     "
                f"L  {number(r.Low)}     C  {number(r.Close)}     Vol  {compact(r.Volume) if np.isfinite(r.Volume) else NA}"
                f"     {r['Signal ' + self.rule]}")

    def background(self, event):
        if not event.canvas.is_saving():
            self.back = self.canvas.copy_from_bbox(self.fig.bbox)

    def clear(self, event=None):
        if self.back is not None and self.q:
            self.canvas.restore_region(self.back)
            self.canvas.blit(self.fig.bbox)
            self.info(self.status(-1))

    def hover(self, event):
        if self.back is None or not self.q:
            return
        if event.inaxes not in self.axes or event.xdata is None:
            self.clear()
            return
        j = min(len(self.visible)-1, max(0, round(event.xdata)))
        self.canvas.restore_region(self.back)
        for artist in self.guides:
            if artist is self.horizontal:
                artist.set_ydata([self.visible.Close.iloc[j]]*2)
            else:
                artist.set_xdata([j, j])
            artist.set_visible(True)
            artist.axes.draw_artist(artist)
            artist.set_visible(False)
        self.canvas.blit(self.fig.bbox)
        self.info(self.status(j))

    def zoom(self, event):
        if not self.q or event.xdata is None:
            return
        total, n = len(self.q.frame), len(self.visible)
        size = min(total, max(10, round(n * (.75 if event.button == "up" else 1.35))))
        begin = self.start + round((n-size) * event.xdata / max(n-1, 1))
        self.count = size
        self.end = min(total, max(size, begin+size))
        self.draw()

    def click(self, event):
        if self.q and event.dblclick:
            self.end = self.count = None
            self.draw()

    def save(self, path):
        q = self.q
        if not q:
            raise ValueError("No chart yet")
        title = (f"PulseDesk     /     {q.symbol}     ·     {self.rule}     ·     {q.source}     "
                 f"/     {self.visible.index[0]:%d %b %Y} – {self.visible.index[-1]:%d %b %Y}     /     INR")
        artist = self.fig.text(.03, 1.025, title, fontsize=10, color=WHITE, weight="bold")
        old_size = self.fig.get_size_inches().copy()
        try:
            self.fig.set_size_inches(11, 6.4, forward=False)
            self.fig.savefig(path, facecolor=PANEL, dpi=185, bbox_inches="tight", pad_inches=.25)
        finally:
            self.fig.set_size_inches(old_size, forward=False)
            artist.remove()
            self.canvas.draw_idle()
