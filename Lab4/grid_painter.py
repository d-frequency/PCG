# -*- coding: utf-8 -*-
"""
GridPainter — компонент интерфейса, который рисует содержимое VirtualGrid:
увеличенные квадраты пикселей, линии сетки, оси координат и подписи.

Алгоритмы растеризации сюда не попадают: painter только читает матрицу, уже
заполненную RasterEngine, и закрашивает соответствующие ячейки.

Привязка целочисленных координат к сетке:
  * пиксель (x, y) — квадрат со стороной 1 с центром в точке (x, y);
  * линии сетки проходят по границам пикселей, т. е. при полуцелых значениях
    x = k ± ½ и y = k ± ½;
  * оси X и Y проходят через центры пикселей с x = 0 и y = 0;
  * подписи делений стоят у центров пикселей (целые числа);
  * ось Y направлена вверх, как в математике (в экранных координатах — вниз).
"""
import math
import tkinter as tk
from typing import Callable, Dict, List, Optional, Tuple

from virtual_grid import VirtualGrid

PALETTES: Dict[str, Dict[str, str]] = {
    "light": dict(outside="#dde3ea", cell_bg="#ffffff", grid="#d3dae3", axis="#33415c",
                  text="#1d2a3f", pixel="#1c6ed5", overlay="#e8590c", marker="#c2255c",
                  hover="#f08c00", hint_bg="#fff8db", hint_fg="#5c4a00", dot="#c5cdd8"),
    "dark": dict(outside="#101319", cell_bg="#1d222b", grid="#323a47", axis="#9db1c9",
                 text="#cdd8e5", pixel="#4dabf7", overlay="#ffa94d", marker="#f783ac",
                 hover="#ffd43b", hint_bg="#3a3315", hint_fg="#f3e6a8", dot="#3b4554"),
}

MIN_CELL = 2.0
MAX_CELL = 90.0


def _mix(c1: str, c2: str, t: float) -> str:
    """Смешивание двух цветов #rrggbb: (1 − t)·c1 + t·c2."""
    t = 0.0 if t < 0 else 1.0 if t > 1 else t
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _nice_step(span: float, max_labels: int) -> int:
    """Шаг подписей из ряда 1, 2, 5, 10, 20, 50 … так, чтобы подписей было не больше max_labels."""
    if span <= 0:
        return 1
    raw = span / max(1, max_labels)
    p = 10 ** math.floor(math.log10(raw)) if raw >= 1 else 1
    for m in (1, 2, 5, 10):
        if m * p >= raw:
            return max(1, int(m * p))
    return max(1, int(10 * p))


class GridPainter(tk.Canvas):
    def __init__(self, master, vgrid: VirtualGrid, theme: str = "light", **kw) -> None:
        self.palette = PALETTES.get(theme, PALETTES["light"])
        super().__init__(master, highlightthickness=0, bg=self.palette["outside"], **kw)
        self.vgrid = vgrid
        self.overlay: Optional[VirtualGrid] = None
        self.markers: List[Tuple[int, int, str]] = []
        self.cell_px = 12.0
        self.off_x = 0.0
        self.off_y = 0.0
        self.show_grid = True
        self.show_axes = True
        self.show_labels = True
        self.show_centers = True
        self.show_hint = True
        self.on_hover: Optional[Callable] = None
        self.on_zoom: Optional[Callable[[float], None]] = None
        self._color_cache: Dict[int, str] = {}
        self._redraw_pending = False
        self._fitted = False
        self._hover_cell: Optional[Tuple[int, int]] = None
        self._drag: Optional[Tuple[int, int, float, float]] = None
        self._font = ("Segoe UI", 9)
        self._font_small = ("Segoe UI", 8)
        self.bind("<Configure>", self._on_configure)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self.bind("<MouseWheel>", self._on_wheel)
        self.bind("<Button-4>", self._on_wheel)
        self.bind("<Button-5>", self._on_wheel)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Double-Button-1>", lambda e: self.fit())

    # ------------------------------------------------------------------ API
    def set_theme(self, theme: str) -> None:
        self.palette = PALETTES.get(theme, PALETTES["light"])
        self._color_cache.clear()
        self.configure(bg=self.palette["outside"])
        self.request_redraw()

    def set_grid(self, vgrid: VirtualGrid) -> None:
        self.vgrid = vgrid
        self._fitted = False
        self.fit()

    def request_redraw(self) -> None:
        if not self._redraw_pending:
            self._redraw_pending = True
            self.after_idle(self._do_redraw)

    def _do_redraw(self) -> None:
        self._redraw_pending = False
        self.draw()

    def fit(self) -> None:
        """Подобрать масштаб и сдвиг так, чтобы весь растр помещался в окне."""
        w, h = self.winfo_width(), self.winfo_height()
        if w < 20 or h < 20:
            return
        g = self.vgrid
        cell = min((w - 60) / g.width, (h - 50) / g.height)
        self.cell_px = max(MIN_CELL, min(MAX_CELL, cell))
        cxl = (g.x_min + g.x_max) / 2.0
        cyl = (g.y_min + g.y_max) / 2.0
        self.off_x = w / 2.0 - cxl * self.cell_px
        self.off_y = h / 2.0 + cyl * self.cell_px
        self._fitted = True
        if self.on_zoom:
            self.on_zoom(self.cell_px)
        self.request_redraw()

    def zoom_to(self, new_cell: float, anchor: Optional[Tuple[float, float]] = None) -> None:
        new_cell = max(MIN_CELL, min(MAX_CELL, float(new_cell)))
        if anchor is None:
            anchor = (self.winfo_width() / 2.0, self.winfo_height() / 2.0)
        ax, ay = anchor
        k = new_cell / self.cell_px
        self.off_x = ax - (ax - self.off_x) * k
        self.off_y = ay - (ay - self.off_y) * k
        self.cell_px = new_cell
        if self.on_zoom:
            self.on_zoom(new_cell)
        self.request_redraw()

    # ----------------------------------------------------------- transforms
    def to_screen(self, lx: float, ly: float) -> Tuple[float, float]:
        return self.off_x + lx * self.cell_px, self.off_y - ly * self.cell_px

    def to_logical(self, sx: float, sy: float) -> Tuple[float, float]:
        return (sx - self.off_x) / self.cell_px, (self.off_y - sy) / self.cell_px

    def _cell_color(self, v: float) -> str:
        q = int(round(max(0.0, min(1.0, v)) * 255))
        c = self._color_cache.get(q)
        if c is None:
            c = _mix(self.palette["cell_bg"], self.palette["pixel"], q / 255.0)
            self._color_cache[q] = c
        return c

    # ------------------------------------------------------------- drawing
    def draw(self) -> None:
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 20 or h < 20:
            return
        pal = self.palette
        g = self.vgrid
        cell = self.cell_px
        half = cell / 2.0

        # видимая часть растра в логических координатах
        left, top = self.to_logical(0, 0)
        right, bottom = self.to_logical(w, h)
        ix0 = max(g.x_min, math.floor(left) - 1)
        ix1 = min(g.x_max, math.ceil(right) + 1)
        iy0 = max(g.y_min, math.floor(bottom) - 1)
        iy1 = min(g.y_max, math.ceil(top) + 1)

        # фон растра (всё, что вне его, — «за границами виртуального растра»)
        ax0, ay0 = self.to_screen(g.x_min - 0.5, g.y_max + 0.5)
        ax1, ay1 = self.to_screen(g.x_max + 0.5, g.y_min - 0.5)
        self.create_rectangle(ax0, ay0, ax1, ay1, fill=pal["cell_bg"], outline=pal["axis"], width=1)

        # линии сетки — по границам пикселей (полуцелые значения)
        if self.show_grid and cell >= 6 and ix0 <= ix1 and iy0 <= iy1:
            ya, yb = max(ay0, 0), min(ay1, h)
            xa, xb = max(ax0, 0), min(ax1, w)
            for k in range(ix0, ix1 + 2):
                sx, _ = self.to_screen(k - 0.5, 0)
                if ax0 <= sx <= ax1:
                    self.create_line(sx, ya, sx, yb, fill=pal["grid"])
            for k in range(iy0, iy1 + 2):
                _, sy = self.to_screen(0, k - 0.5)
                if ay0 <= sy <= ay1:
                    self.create_line(xa, sy, xb, sy, fill=pal["grid"])

        # оси проходят через центры пикселей x = 0 и y = 0
        ox, oy = self.to_screen(0, 0)
        if self.show_axes:
            if g.y_min <= 0 <= g.y_max:
                self.create_line(max(ax0, 0), oy, min(ax1 + 14, w), oy, fill=pal["axis"], width=2, arrow=tk.LAST)
                self.create_text(min(ax1 + 14, w - 8), oy - 10, text="x", fill=pal["axis"], font=self._font)
            if g.x_min <= 0 <= g.x_max:
                self.create_line(ox, min(ay1, h), ox, max(ay0 - 14, 0), fill=pal["axis"], width=2, arrow=tk.LAST)
                self.create_text(ox + 10, max(ay0 - 14, 8), text="y", fill=pal["axis"], font=self._font)

        # центры пикселей (показывают, что целая точка — центр квадрата)
        if self.show_centers and cell >= 16 and ix0 <= ix1 and iy0 <= iy1:
            for yy in range(iy0, iy1 + 1):
                for xx in range(ix0, ix1 + 1):
                    sx, sy = self.to_screen(xx, yy)
                    self.create_oval(sx - 1, sy - 1, sx + 1, sy + 1, fill=pal["dot"], outline="")

        # закрашенные пиксели виртуального растра
        outline = pal["cell_bg"] if cell >= 8 else ""
        for (x, y, v) in g.pixels():
            if ix0 <= x <= ix1 and iy0 <= y <= iy1 and v > 0:
                sx, sy = self.to_screen(x, y)
                self.create_rectangle(sx - half, sy - half, sx + half, sy + half,
                                      fill=self._cell_color(v), outline=outline, tags="pix")
        if self.overlay is not None:
            inset = min(3.0, max(1.0, cell * 0.12))
            for (x, y, v) in self.overlay.pixels():
                if ix0 <= x <= ix1 and iy0 <= y <= iy1 and v > 0:
                    sx, sy = self.to_screen(x, y)
                    self.create_rectangle(sx - half + inset, sy - half + inset, sx + half - inset, sy + half - inset,
                                          fill="", outline=pal["overlay"], width=2)

        # подписи делений: целые числа у центров пикселей
        if self.show_labels:
            self._draw_labels(w, h, ix0, ix1, iy0, iy1, ox, oy)

        # маркеры ключевых точек
        for (x, y, label) in self.markers:
            sx, sy = self.to_screen(x, y)
            if -50 < sx < w + 50 and -50 < sy < h + 50:
                self.create_rectangle(sx - half - 2, sy - half - 2, sx + half + 2, sy + half + 2,
                                      outline=pal["marker"], width=2)
                self.create_text(sx + half + 5, sy - half - 3, text=f"{label}({x}; {y})", anchor="sw",
                                 fill=pal["marker"], font=self._font)

        # пояснение привязки координат
        if self.show_hint:
            txt = ("Пиксель (x; y) — квадрат со стороной 1 с центром в целой точке (x; y): "
                   "его границы x ∈ [x−½; x+½], y ∈ [y−½; y+½].\n"
                   "Линии сетки идут по границам пикселей, оси — через центры пикселей x = 0 и y = 0. "
                   "Колесо — масштаб, перетаскивание — сдвиг, двойной щелчок — вписать.")
            t = self.create_text(10, h - 8, text=txt, anchor="sw", fill=pal["hint_fg"], font=self._font_small)
            bb = self.bbox(t)
            if bb:
                r = self.create_rectangle(bb[0] - 4, bb[1] - 3, bb[2] + 4, bb[3] + 3, fill=pal["hint_bg"], outline="")
                self.tag_lower(r, t)
        info = (f"растр {g.width}×{g.height}   x ∈ [{g.x_min}; {g.x_max}]   y ∈ [{g.y_min}; {g.y_max}]   "
                f"масштаб: 1 пиксель = {cell:.1f} экр. точек")
        self.create_text(w - 8, 8, text=info, anchor="ne", fill=pal["text"], font=self._font_small)
        self._hover_cell = None

    def _draw_labels(self, w: int, h: int, ix0: int, ix1: int, iy0: int, iy1: int, ox: float, oy: float) -> None:
        pal = self.palette
        g = self.vgrid
        step_x = _nice_step(1.0, 1)
        # шаг подписей: не реже одной подписи на ~38 экранных точек по X и ~26 по Y
        step_x = _nice_step(abs(w) / self.cell_px, max(2, int(w / 38)))
        step_y = _nice_step(abs(h) / self.cell_px, max(2, int(h / 26)))
        ly = min(max(oy + 13, 12), h - 12) if g.y_min <= 0 <= g.y_max else (h - 24 if oy > h else 12)
        lx = min(max(ox - 7, 26), w - 4) if g.x_min <= 0 <= g.x_max else (w - 4 if ox > w else 26)
        if ix0 <= ix1:
            start = (ix0 // step_x) * step_x
            for x in range(start, ix1 + 1, step_x):
                if x < g.x_min or x > g.x_max or x == 0:
                    continue
                sx, _ = self.to_screen(x, 0)
                if 0 <= sx <= w:
                    self.create_line(sx, oy - 3, sx, oy + 3, fill=pal["axis"])
                    self.create_text(sx, ly, text=str(x), fill=pal["text"], font=self._font_small)
        if iy0 <= iy1:
            start = (iy0 // step_y) * step_y
            for y in range(start, iy1 + 1, step_y):
                if y < g.y_min or y > g.y_max or y == 0:
                    continue
                _, sy = self.to_screen(0, y)
                if 0 <= sy <= h:
                    self.create_line(ox - 3, sy, ox + 3, sy, fill=pal["axis"])
                    self.create_text(lx, sy, text=str(y), anchor="e", fill=pal["text"], font=self._font_small)
        if g.x_min <= 0 <= g.x_max and g.y_min <= 0 <= g.y_max:
            self.create_text(ox - 7, oy + 12, text="0", anchor="e", fill=pal["text"], font=self._font_small)

    # ---------------------------------------------------------------- events
    def _on_configure(self, _e) -> None:
        if not self._fitted:
            self.fit()
        else:
            self.request_redraw()

    def _on_motion(self, e) -> None:
        lx, ly = self.to_logical(e.x, e.y)
        ix, iy = round(lx), round(ly)
        cell = (ix, iy)
        if cell != self._hover_cell:
            self._hover_cell = cell
            self.delete("hover")
            if self.vgrid.in_bounds(ix, iy):
                sx, sy = self.to_screen(ix, iy)
                hf = self.cell_px / 2.0
                self.create_rectangle(sx - hf, sy - hf, sx + hf, sy + hf, outline=self.palette["hover"],
                                      width=2, tags="hover")
        if self.on_hover:
            inside = self.vgrid.in_bounds(ix, iy)
            self.on_hover(ix, iy, lx, ly, self.vgrid.get(ix, iy) if inside else None)

    def _on_leave(self, _e) -> None:
        self.delete("hover")
        self._hover_cell = None
        if self.on_hover:
            self.on_hover(None, None, None, None, None)

    def _on_wheel(self, e) -> None:
        delta = getattr(e, "delta", 0)
        if getattr(e, "num", 0) == 4:
            delta = 120
        elif getattr(e, "num", 0) == 5:
            delta = -120
        if delta == 0:
            return
        self.zoom_to(self.cell_px * (1.18 if delta > 0 else 1 / 1.18), (e.x, e.y))

    def _on_press(self, e) -> None:
        self._drag = (e.x, e.y, self.off_x, self.off_y)

    def _on_drag(self, e) -> None:
        if self._drag is None:
            return
        x0, y0, ox, oy = self._drag
        self.off_x = ox + (e.x - x0)
        self.off_y = oy + (e.y - y0)
        self.request_redraw()

    def _on_release(self, _e) -> None:
        self._drag = None

    # ---------------------------------------------------------------- export
    def export_png(self, path: str, scale: int = 10) -> None:
        """Сохраняет содержимое виртуального растра в PNG (по матрице, не со скриншота окна)."""
        from PIL import Image  # Pillow входит в зависимости customtkinter

        g = self.vgrid
        pal = self.palette
        bg = tuple(int(pal["cell_bg"][i:i + 2], 16) for i in (1, 3, 5))
        fg = tuple(int(pal["pixel"][i:i + 2], 16) for i in (1, 3, 5))
        img = Image.new("RGB", (g.width, g.height), bg)
        px = img.load()
        for (x, y, v) in g.pixels():
            col = tuple(round(bg[i] + (fg[i] - bg[i]) * min(1.0, v)) for i in range(3))
            px[x - g.x_min, g.y_max - y] = col
        img = img.resize((g.width * scale, g.height * scale), Image.NEAREST)
        img.save(path)
