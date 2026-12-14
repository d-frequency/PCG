import math
import tkinter as tk

PALETTES = {
    "light": dict(bg="#ffffff", grid="#e9edf2", axis="#5b6b82", text="#1d2a3f", window="#1c6ed5",
                  source="#e8590c", visible="#2f9e44", hidden="#adb5bd", handle="#1c6ed5",
                  fill_src="#ffe8cc", fill_res="#b2f2bb", hole_bg="#ffffff", select="#c2255c"),
    "dark": dict(bg="#1d222b", grid="#2c3440", axis="#8ea2bb", text="#cdd8e5", window="#4dabf7",
                 source="#ffa94d", visible="#69db7c", hidden="#6c7a89", handle="#4dabf7",
                 fill_src="#4a3520", fill_res="#235a31", hole_bg="#1d222b", select="#f06595"),
}


def fmt_coord(v):
    if abs(v) < 1e-12:
        return "0"
    s = f"{v:.6g}"
    return s


def nice_step(raw):
    if raw <= 0:
        return 1.0
    mag = 10 ** math.floor(math.log10(raw))
    for m in (1, 2, 5, 10):
        if m * mag >= raw:
            return m * mag
    return 10 * mag


class View:
    def __init__(self):
        self.scale = 20.0
        self.ox = 0.0
        self.oy = 0.0

    def to_screen(self, x, y):
        return self.ox + x * self.scale, self.oy - y * self.scale

    def to_world(self, u, v):
        return (u - self.ox) / self.scale, (self.oy - v) / self.scale

    def zoom_at(self, u, v, factor):
        wx, wy = self.to_world(u, v)
        self.scale = min(max(self.scale * factor, 1e-4), 1e6)
        self.ox = u - wx * self.scale
        self.oy = v + wy * self.scale

    def pan(self, du, dv):
        self.ox += du
        self.oy += dv

    def fit(self, bounds, w, h, margin=40):
        x0, y0, x1, y1 = bounds
        bw = max(x1 - x0, 1e-9)
        bh = max(y1 - y0, 1e-9)
        self.scale = max(min((w - 2 * margin) / bw, (h - 2 * margin) / bh), 1e-6)
        cx = (x0 + x1) / 2.0
        cy = (y0 + y1) / 2.0
        self.ox = w / 2.0 - cx * self.scale
        self.oy = h / 2.0 + cy * self.scale

    def visible_world(self, w, h):
        x0, y1 = self.to_world(0, 0)
        x1, y0 = self.to_world(w, h)
        return x0, y0, x1, y1


class SceneCanvas(tk.Canvas):
    def __init__(self, master, theme="light", show_grid=True, **kw):
        self.pal = PALETTES[theme]
        super().__init__(master, highlightthickness=0, bg=self.pal["bg"], **kw)
        self.view = View()
        self.show_grid = show_grid
        self.draw_under = None
        self.draw_over = None
        self.on_press = None
        self.on_drag = None
        self.on_release = None
        self.on_move = None
        self.on_zoom = None
        self.fit_bounds = None
        self._drag_mode = None
        self._last = (0, 0)
        self._fitted = False
        self.bind("<Configure>", self._configure)
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<ButtonPress-2>", self._press_pan)
        self.bind("<B2-Motion>", self._drag_pan)
        self.bind("<ButtonPress-3>", self._press_pan)
        self.bind("<B3-Motion>", self._drag_pan)
        self.bind("<Motion>", self._motion)
        self.bind("<MouseWheel>", self._wheel)
        self.bind("<Button-4>", lambda e: self._zoom(e, 1.15))
        self.bind("<Button-5>", lambda e: self._zoom(e, 1 / 1.15))
        self.bind("<Double-Button-1>", self._double)

    def set_theme(self, theme):
        self.pal = PALETTES[theme]
        self.configure(bg=self.pal["bg"])
        self.redraw()

    def size(self):
        return max(self.winfo_width(), 2), max(self.winfo_height(), 2)

    def fit(self, bounds=None):
        bounds = bounds or self.fit_bounds
        if bounds is None:
            return
        w, h = self.size()
        self.view.fit(bounds, w, h)
        self.redraw()

    def world(self, e):
        return self.view.to_world(e.x, e.y)

    def _configure(self, e):
        if not self._fitted and e.width > 50 and e.height > 50:
            self._fitted = True
            if self.fit_bounds is not None:
                self.view.fit(self.fit_bounds, e.width, e.height)
        self.redraw()

    def _press(self, e):
        self._last = (e.x, e.y)
        wx, wy = self.world(e)
        if self.on_press and self.on_press(wx, wy, e):
            self._drag_mode = "obj"
        else:
            self._drag_mode = "pan"

    def _drag(self, e):
        if self._drag_mode == "obj":
            wx, wy = self.world(e)
            if self.on_drag:
                self.on_drag(wx, wy, e)
        elif self._drag_mode == "pan":
            self.view.pan(e.x - self._last[0], e.y - self._last[1])
            self._last = (e.x, e.y)
            self.redraw()

    def _release(self, e):
        if self._drag_mode == "obj" and self.on_release:
            wx, wy = self.world(e)
            self.on_release(wx, wy, e)
        self._drag_mode = None

    def _press_pan(self, e):
        self._last = (e.x, e.y)

    def _drag_pan(self, e):
        self.view.pan(e.x - self._last[0], e.y - self._last[1])
        self._last = (e.x, e.y)
        self.redraw()

    def _motion(self, e):
        if self.on_move:
            wx, wy = self.world(e)
            self.on_move(wx, wy, e)

    def _wheel(self, e):
        self._zoom(e, 1.15 if e.delta > 0 else 1 / 1.15)

    def _zoom(self, e, factor):
        self.view.zoom_at(e.x, e.y, factor)
        if self.on_zoom:
            self.on_zoom()
        self.redraw()

    def _double(self, e):
        if self._drag_mode is None and self.fit_bounds is not None:
            self.fit()

    def line(self, x1, y1, x2, y2, **kw):
        u1, v1 = self.view.to_screen(x1, y1)
        u2, v2 = self.view.to_screen(x2, y2)
        return self.create_line(u1, v1, u2, v2, **kw)

    def polygon_items(self, pts, **kw):
        flat = []
        for x, y in pts:
            u, v = self.view.to_screen(x, y)
            flat.extend((u, v))
        return self.create_polygon(flat, **kw)

    def dot(self, x, y, r=4, **kw):
        u, v = self.view.to_screen(x, y)
        return self.create_oval(u - r, v - r, u + r, v + r, **kw)

    def rect(self, x1, y1, x2, y2, **kw):
        u1, v1 = self.view.to_screen(x1, y1)
        u2, v2 = self.view.to_screen(x2, y2)
        return self.create_rectangle(u1, v1, u2, v2, **kw)

    def text_at(self, x, y, text, **kw):
        u, v = self.view.to_screen(x, y)
        return self.create_text(u, v, text=text, **kw)

    def redraw(self):
        self.delete("all")
        w, h = self.size()
        if w < 60 or h < 60:
            return
        if self.draw_under:
            self.draw_under(self)
        self._coordinate_system(w, h)
        if self.draw_over:
            self.draw_over(self)

    def _coordinate_system(self, w, h):
        pal = self.pal
        view = self.view
        step = nice_step(70.0 / view.scale)
        xmin, ymin, xmax, ymax = view.visible_world(w, h)
        k0 = math.ceil(xmin / step)
        k1 = math.floor(xmax / step)
        j0 = math.ceil(ymin / step)
        j1 = math.floor(ymax / step)
        if k1 - k0 > 600 or j1 - j0 > 600:
            return
        ax_u, ax_v = view.to_screen(0.0, 0.0)
        label_v = min(max(ax_v + 12, 12), h - 12)
        label_u = min(max(ax_u - 6, 30), w - 6)
        font = ("Segoe UI", 8)
        if self.show_grid:
            for k in range(k0, k1 + 1):
                u = view.ox + k * step * view.scale
                self.create_line(u, 0, u, h, fill=pal["grid"])
            for j in range(j0, j1 + 1):
                v = view.oy - j * step * view.scale
                self.create_line(0, v, w, v, fill=pal["grid"])
        for k in range(k0, k1 + 1):
            if k == 0:
                continue
            u = view.ox + k * step * view.scale
            self.create_line(u, min(max(ax_v, 0), h) - 3, u, min(max(ax_v, 0), h) + 3, fill=pal["axis"])
            self.create_text(u, label_v, text=fmt_coord(k * step), fill=pal["text"], font=font)
        for j in range(j0, j1 + 1):
            if j == 0:
                continue
            v = view.oy - j * step * view.scale
            self.create_line(min(max(ax_u, 0), w) - 3, v, min(max(ax_u, 0), w) + 3, v, fill=pal["axis"])
            self.create_text(label_u, v, text=fmt_coord(j * step), fill=pal["text"], font=font, anchor="e")
        if 0 <= ax_v <= h:
            self.create_line(0, ax_v, w - 8, ax_v, fill=pal["axis"], width=2)
            self.create_polygon(w - 2, ax_v, w - 12, ax_v - 4, w - 12, ax_v + 4, fill=pal["axis"], outline=pal["axis"])
            self.create_text(w - 12, ax_v - 12, text="X", fill=pal["text"], font=("Segoe UI", 10, "bold"))
        if 0 <= ax_u <= w:
            self.create_line(ax_u, h, ax_u, 8, fill=pal["axis"], width=2)
            self.create_polygon(ax_u, 2, ax_u - 4, 12, ax_u + 4, 12, fill=pal["axis"], outline=pal["axis"])
            self.create_text(ax_u + 12, 12, text="Y", fill=pal["text"], font=("Segoe UI", 10, "bold"))
        if 0 <= ax_u <= w and 0 <= ax_v <= h:
            self.create_text(ax_u - 6, ax_v + 10, text="0", fill=pal["text"], font=font, anchor="e")
        self.create_text(8, h - 8, anchor="sw", fill=pal["axis"], font=("Segoe UI", 8),
                         text=f"масштаб: 1 деление сетки = {fmt_coord(step)} ед.;  1 ед. = {fmt_coord(round(view.scale, 4))} пикс.")
