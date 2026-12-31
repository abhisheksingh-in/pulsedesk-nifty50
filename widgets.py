"""Small Tk components shared by the desktop views."""
import tkinter as tk
from tkinter import ttk
from charts import BG, PANEL, RAISED, EDGE, MINT, DOWN, WHITE, MUTED, GOLD

FONT = "Segoe UI"


def font(size=13, bold=False):
    return (FONT + (" Semibold" if bold else ""), -size)


def style(root):
    root.configure(bg=BG)
    root.option_add("*TCombobox*Listbox.background", RAISED)
    root.option_add("*TCombobox*Listbox.foreground", WHITE)
    root.option_add("*TCombobox*Listbox.selectBackground", "#21565b")
    root.option_add("*TCombobox*Listbox.selectForeground", MINT)
    root.option_add("*TCombobox*Listbox.font", font())
    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure(".", background=PANEL, foreground=WHITE, font=font(), borderwidth=0,
                lightcolor=PANEL, darkcolor=PANEL, focuscolor=PANEL)
    s.configure("TCombobox", arrowcolor=MINT, bordercolor=EDGE, lightcolor=RAISED,
                darkcolor=RAISED, fieldbackground=RAISED, padding=(7, 5), arrowsize=13)
    s.map("TCombobox", fieldbackground=[("readonly", RAISED)], foreground=[("readonly", WHITE)],
          background=[("readonly", RAISED)], selectbackground=[("readonly", RAISED)],
          selectforeground=[("readonly", WHITE)], bordercolor=[("focus", MINT), ("!focus", EDGE)])
    s.configure("Treeview", rowheight=34, font=font(13, True), background=PANEL,
                fieldbackground=PANEL, foreground=WHITE, borderwidth=0, bordercolor=PANEL)
    s.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    s.map("Treeview", background=[("selected", "#1c434b")], foreground=[("selected", "#e0fff7")])
    s.configure("Treeview.Heading", background=RAISED, foreground=MUTED, font=font(12, True),
                padding=(3, 8), relief="flat", borderwidth=0, lightcolor=RAISED, darkcolor=RAISED)
    s.map("Treeview.Heading", background=[("active", EDGE)])
    for bar in ("Vertical.TScrollbar", "Horizontal.TScrollbar"):
        s.configure(bar, arrowsize=11, background=EDGE, troughcolor=PANEL, arrowcolor=MUTED,
                    borderwidth=0, lightcolor=EDGE, darkcolor=EDGE)
        s.map(bar, background=[("active", "#3b586d")])


def box(parent, bg=None, **kw):
    return tk.Frame(parent, bg=bg or parent["bg"], bd=0, highlightthickness=0, **kw)


def label(parent, text="", size=13, color=WHITE, bold=False, **kw):
    return tk.Label(parent, text=text, fg=color, font=font(size, bold), bg=parent["bg"],
                    padx=0, pady=0, bd=0, anchor="w", **kw)


def button(parent, text, command, kind="normal", pad=12):
    bg, fg = {"normal": (RAISED, WHITE), "primary": (MINT, BG), "plain": (parent["bg"], MUTED),
              "warn": ("#472633", DOWN), "selected": ("#18433f", MINT)}[kind]
    return tk.Button(parent, text=text, command=command, bg=bg, fg=fg, font=font(13, True),
                     relief="flat", bd=0, highlightthickness=0, cursor="hand2", padx=pad, pady=6,
                     activebackground=EDGE, activeforeground=WHITE, disabledforeground=MUTED)


def combo(parent, var, values, command, width=13):
    cb = ttk.Combobox(parent, textvariable=var, values=list(values), font=font(13, True),
                      width=width, state="readonly", height=16, takefocus=True)
    cb.bind("<<ComboboxSelected>>", lambda e: (cb.selection_clear(), command()))
    return cb


def entry(parent, var, width=18):
    return tk.Entry(parent, textvariable=var, bg=RAISED, fg=WHITE, insertbackground=MINT,
                    relief="flat", bd=0, highlightthickness=6, highlightbackground=RAISED,
                    highlightcolor="#234651", font=font(), width=width)


def tone(value):
    return MUTED if value is None or value == 0 else (MINT if value > 0 else DOWN)


def signal_color(s):
    return {"BUY": MINT, "SELL": DOWN, "HOLD": GOLD}.get(s, MUTED)


def separator(parent):
    box(parent, EDGE, height=1).pack(fill="x")


class Table:
    """A stable, sortable tree. The first column is a unique, human-readable symbol."""
    def __init__(self, parent, cols, show, colour, activate=None, horizontal=True):
        self.cols, self.show, self.colour, self.activate = cols, show, colour, activate
        self.sort_by = 0
        self.desc = False
        self.data = []
        self.frame = box(parent, PANEL)
        self.frame.pack(fill="both", expand=True)
        tree = self.tree = ttk.Treeview(self.frame, columns=list(range(len(cols))),
                                        selectmode="browse", show="headings", height=4)
        scroll = ttk.Scrollbar(self.frame, orient="vertical", command=tree.yview)
        scroll.pack(side="right", fill="y")
        tree.configure(yscrollcommand=scroll.set)
        if horizontal:
            bar = ttk.Scrollbar(self.frame, orient="horizontal", command=tree.xview)
            bar.pack(side="bottom", fill="x")
            tree.configure(xscrollcommand=bar.set)
        tree.pack(fill="both", expand=True)
        for i, (title, width) in enumerate(cols):
            pos = "w" if i == 0 else "e"
            tree.column(i, anchor=pos, width=width, minwidth=max(45, int(width*.8)), stretch=True)
            tree.heading(i, anchor=pos, text=title, command=lambda i=i: self.sort(i))
        if activate:
            tree.bind("<Double-1>", lambda e: self.open() if tree.identify_row(e.y) else None)
            tree.bind("<Return>", lambda e: self.open())
        self.empty = label(self.frame, "", 13, MUTED, justify="center", wraplength=300)
        self.message = "No matching shares."

    def selected(self):
        s = self.tree.selection()
        return s[0] if s else None

    def open(self):
        if self.selected():
            self.activate(self.selected())

    def sort(self, col):
        self.desc = not self.desc if col == self.sort_by else col > 0
        self.sort_by = col
        self.set(self.data)

    def set(self, rows, selected=None):
        selected = selected or self.selected()
        col = self.sort_by
        values = [r for r in rows if r[col] is not None]
        self.data = sorted(values, key=lambda r: r[col], reverse=self.desc)
        self.data += [r for r in rows if r[col] is None]
        tree = self.tree
        for i, (name, _) in enumerate(self.cols):
            tree.heading(i, text=name + ((" ↓" if self.desc else " ↑") if i == col else ""))
        old = set(tree.get_children())
        for i, row in enumerate(self.data):
            sym, color = row[0], self.colour(row)
            tag = color + str(i % 2)
            tree.tag_configure(tag, foreground=color, background=PANEL if i % 2 == 0 else "#132131")
            opts = dict(values=self.show(row), tags=(tag,))
            if sym in old:
                tree.item(sym, **opts)
                tree.move(sym, "", i)
                old.remove(sym)
            else:
                tree.insert("", i, iid=sym, **opts)
        if old:
            tree.delete(*old)
        if selected and tree.exists(selected) and self.selected() != selected:
            tree.selection_set(selected)
            tree.focus(selected)
            tree.see(selected)
        if rows:
            self.empty.place_forget()
        else:
            self.empty.configure(text=self.message)
            self.empty.place(relx=.5, rely=.48, anchor="center")
