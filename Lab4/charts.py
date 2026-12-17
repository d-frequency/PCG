# -*- coding: utf-8 -*-
"""
ChartCanvas — небольшая самодельная библиотека графиков на tkinter.Canvas
(линейные графики с легендой и столбчатая диаграмма). Нужна, чтобы не тянуть
в exe matplotlib и показывать результаты бенчмарка прямо в окне программы.
"""
import math
import tkinter as tk
from typing import Dict, List, Optional, Sequence, Tuple

THEMES = {
    "light": dict(bg="#ffffff", fg="#1d2a3f", grid="#e1e6ed", axis="#5b6b82", legend_bg="#f6f8fb"),
    "dark": dict(bg="#1d222b", fg="#cdd8e5", grid="#303847", axis="#8ea2bb", legend_bg="#262d38"),
}
# цвета подобраны различимыми для людей с нарушением цветового зрения; серии дополнительно различаются штрихом и маркером
SERIES_COLORS = ["#1c6ed5", "#e8590c", "#2f9e44", "#9c36b5", "#c2255c", "#0b7285"]
SERIES_DASH = [(), (6, 3), (2, 2), (8, 3, 2, 3), (), (6, 3)]


def nice_ticks(lo: float, hi: float, n: int = 6) -> List[float]:
    if hi <= lo:
        hi = lo + 1.0
    raw = (hi - lo) / max(1, n)
    mag = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 2.5, 5, 10):
        if m * mag >= raw:
            step = m * mag
            break
    else:
        step = 10 * mag
    start = math.floor(lo / step) * step
    out = []
    v = start
    while v <= hi + step * 0.5:
        out.append(round(v, 10))
        v += step
    return out


def fmt_num(v: float) -> str:
    if v == 0:
        return "0"
    if abs(v) >= 1000 and abs(v) == int(abs(v)):
        return f"{int(v):,}".replace(",", " ")
    if abs(v) >= 100:
        return f"{v:.0f}"
    if abs(v) >= 10:
        return f"{v:.1f}".rstrip("0").rstrip(".")
    return f"{v:.3g}"


class ChartCanvas(tk.Canvas):
    def __init__(self, master, theme: str = "light", **kw) -> None:
        self.theme = THEMES.get(theme, THEMES["light"])
        super().__init__(master, highlightthickness=0, bg=self.theme["bg"], **kw)
        self._spec: Optional[dict] = None
        self._hit: List[Tuple[float, float, str]] = []
        self.bind("<Configure>", lambda e: self._redraw())
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", lambda e: self.delete("tip"))

    # ------------------------------------------------------------------ API
    def set_theme(self, theme: str) -> None:
        self.theme = THEMES.get(theme, THEMES["light"])
        self.configure(bg=self.theme["bg"])
        self._redraw()

    def plot(self, series: List[Dict], title: str, xlabel: str, ylabel: str, x_int_ticks: bool = False) -> None:
        """series: [{'name': str, 'points': [(x, y), ...]}, ...]"""
        self._spec = dict(kind="line", series=series, title=title, xlabel=xlabel, ylabel=ylabel, xint=x_int_ticks)
        self._redraw()

    def bars(self, labels: Sequence[str], values: Sequence[float], title: str, ylabel: str,
             unit: str = "") -> None:
        self._spec = dict(kind="bar", labels=list(labels), values=list(values), title=title, ylabel=ylabel, unit=unit)
        self._redraw()

    def clear(self) -> None:
        self._spec = None
        self._redraw()

    # ------------------------------------------------------------- drawing
    def _redraw(self) -> None:
        self.delete("all")
        self._hit = []
        w, h = self.winfo_width(), self.winfo_height()
        if w < 80 or h < 80:
            return
        th = self.theme
        if not self._spec:
            self.create_text(w / 2, h / 2, text="Нет данных — запустите бенчмарк", fill=th["axis"],
                             font=("Segoe UI", 11))
            return
        if self._spec["kind"] == "line":
            self._draw_lines(w, h)
        else:
            self._draw_bars(w, h)

    def _frame(self, w: int, h: int, title: str, ylabel: str, xlabel: str) -> Tuple[int, int, int, int]:
        th = self.theme
        left, right, top, bottom = 66, 18, 34, 46 if xlabel else 30
        self.create_text(w / 2, 14, text=title, fill=th["fg"], font=("Segoe UI", 11, "bold"))
        self.create_text(14, (top + h - bottom) / 2, text=ylabel, fill=th["axis"], angle=90, font=("Segoe UI", 9))
        if xlabel:
            self.create_text((left + w - right) / 2, h - 12, text=xlabel, fill=th["axis"], font=("Segoe UI", 9))
        return left, top, w - right, h - bottom

    def _draw_lines(self, w: int, h: int) -> None:
        sp = self._spec
        th = self.theme
        x0, y0, x1, y1 = self._frame(w, h, sp["title"], sp["ylabel"], sp["xlabel"])
        pts_all = [p for s in sp["series"] for p in s["points"]]
        if not pts_all:
            self.create_text(w / 2, h / 2, text="Нет данных", fill=th["axis"])
            return
        xmin = min(p[0] for p in pts_all)
        xmax = max(p[0] for p in pts_all)
        ymax = max(p[1] for p in pts_all)
        xt = nice_ticks(0 if xmin >= 0 and xmin < xmax * 0.5 else xmin, xmax, 6)
        yt = nice_ticks(0, ymax * 1.05, 6)
        if sp["xint"]:
            xt = sorted(set(p[0] for p in pts_all))
            if len(xt) > 8:
                xt = xt[:: math.ceil(len(xt) / 8)]
            xlo, xhi = min(xt[0], xmin), max(max(xt), xmax)
        else:
            xlo, xhi = xt[0], xt[-1]
        ylo, yhi = yt[0], yt[-1] if yt[-1] > 0 else 1.0
        if xhi == xlo:
            xhi = xlo + 1

        def sx(v: float) -> float:
            return x0 + (v - xlo) / (xhi - xlo) * (x1 - x0)

        def sy(v: float) -> float:
            return y1 - (v - ylo) / (yhi - ylo) * (y1 - y0)

        for v in yt:
            y = sy(v)
            self.create_line(x0, y, x1, y, fill=th["grid"])
            self.create_text(x0 - 6, y, text=fmt_num(v), anchor="e", fill=th["axis"], font=("Segoe UI", 8))
        for v in xt:
            x = sx(v)
            self.create_line(x, y0, x, y1, fill=th["grid"])
            self.create_text(x, y1 + 12, text=fmt_num(v), fill=th["axis"], font=("Segoe UI", 8))
        self.create_rectangle(x0, y0, x1, y1, outline=th["axis"])

        # легенда
        lx, ly = x0 + 10, y0 + 8
        names = [s["name"] for s in sp["series"]]
        lw = 30 + max(len(n) for n in names) * 6.6
        self.create_rectangle(lx - 6, ly - 4, lx + lw, ly + 17 * len(names) - 3, fill=th["legend_bg"], outline=th["grid"])
        for i, s in enumerate(sp["series"]):
            col = SERIES_COLORS[i % len(SERIES_COLORS)]
            yy = ly + 8 + 17 * i
            self.create_line(lx, yy, lx + 20, yy, fill=col, width=2, dash=SERIES_DASH[i % len(SERIES_DASH)])
            self.create_text(lx + 26, yy, text=s["name"], anchor="w", fill=th["fg"], font=("Segoe UI", 9))

        for i, s in enumerate(sp["series"]):
            col = SERIES_COLORS[i % len(SERIES_COLORS)]
            pts = sorted(s["points"])
            coords = []
            for (px, py) in pts:
                coords += [sx(px), sy(py)]
            if len(coords) >= 4:
                self.create_line(*coords, fill=col, width=2, dash=SERIES_DASH[i % len(SERIES_DASH)])
            for (px, py) in pts:
                cx, cy = sx(px), sy(py)
                self._marker(i, cx, cy, col)
                self._hit.append((cx, cy, f"{s['name']}: x = {fmt_num(px)}, y = {py:.4g}"))

    def _marker(self, i: int, cx: float, cy: float, col: str) -> None:
        r = 3.5
        shape = i % 3
        if shape == 0:
            self.create_oval(cx - r, cy - r, cx + r, cy + r, fill=col, outline=self.theme["bg"])
        elif shape == 1:
            self.create_rectangle(cx - r, cy - r, cx + r, cy + r, fill=col, outline=self.theme["bg"])
        else:
            self.create_polygon(cx, cy - r - 1, cx + r + 1, cy + r, cx - r - 1, cy + r, fill=col, outline=self.theme["bg"])

    def _draw_bars(self, w: int, h: int) -> None:
        sp = self._spec
        th = self.theme
        x0, y0, x1, y1 = self._frame(w, h, sp["title"], sp["ylabel"], "")
        vals = sp["values"]
        if not vals:
            return
        vmax = max(max(vals), 1e-9)
        yt = nice_ticks(0, vmax * 1.12, 5)
        yhi = yt[-1]

        def sy(v: float) -> float:
            return y1 - v / yhi * (y1 - y0)

        for v in yt:
            y = sy(v)
            self.create_line(x0, y, x1, y, fill=th["grid"])
            self.create_text(x0 - 6, y, text=fmt_num(v), anchor="e", fill=th["axis"], font=("Segoe UI", 8))
        n = len(vals)
        slot = (x1 - x0) / n
        bw = min(80, slot * 0.55)
        for i, (lab, v) in enumerate(zip(sp["labels"], vals)):
            cx = x0 + slot * (i + 0.5)
            col = SERIES_COLORS[i % len(SERIES_COLORS)]
            self.create_rectangle(cx - bw / 2, sy(v), cx + bw / 2, y1, fill=col, outline="")
            self.create_text(cx, sy(v) - 8, text=f"{v:.0f}{sp['unit']}", fill=th["fg"], font=("Segoe UI", 9, "bold"))
            self.create_text(cx, y1 + 14, text=lab, fill=th["fg"], font=("Segoe UI", 9))
        self.create_rectangle(x0, y0, x1, y1, outline=th["axis"])

    def _on_motion(self, e) -> None:
        self.delete("tip")
        best = None
        for (cx, cy, text) in self._hit:
            d = (cx - e.x) ** 2 + (cy - e.y) ** 2
            if d < 150 and (best is None or d < best[0]):
                best = (d, cx, cy, text)
        if best:
            _, cx, cy, text = best
            w = self.winfo_width()
            t = self.create_text(min(cx + 10, w - 8), cy - 14, text=text, anchor="sw" if cx + 10 + len(text) * 6 < w else "se",
                                 fill=self.theme["fg"], font=("Segoe UI", 9), tags="tip")
            bb = self.bbox(t)
            if bb:
                r = self.create_rectangle(bb[0] - 3, bb[1] - 2, bb[2] + 3, bb[3] + 2, fill=self.theme["legend_bg"],
                                          outline=self.theme["axis"], tags="tip")
                self.tag_lower(r, t)
