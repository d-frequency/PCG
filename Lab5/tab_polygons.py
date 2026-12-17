import time

import customtkinter as ctk

import cases
import handles
import poly_clip
from geometry import make_window, signed_area, window_polygon
from view import SceneCanvas, fmt_coord

ALGS = ["Вейлер–Атертон (любые многоугольники)", "Сазерленд–Ходжман (выпуклые)"]
PRESETS = [c["name"] for c in cases.POLYGON_CASES] + [c["name"] for c in cases.CONVEX_POLYGON_CASES]


class PolygonsTab:
    def __init__(self, parent, app):
        self.app = app
        self.parent = parent
        self.rings = []
        self.active = 0
        self.rect = [0.0, 0.0, 10.0, 10.0]
        self.poly = None
        self.result = []
        self.fallback = False
        self.elapsed = 0.0
        self.drag = None
        self.add_mode = False
        self._build()
        self.load_preset(PRESETS[4])

    def _build(self):
        p = self.parent
        p.grid_columnconfigure(0, weight=0)
        p.grid_columnconfigure(1, weight=1)
        p.grid_rowconfigure(0, weight=1)
        left = ctk.CTkScrollableFrame(p, width=320)
        left.grid(row=0, column=0, sticky="ns", padx=(0, 8))
        f = self.app.f_head
        ctk.CTkLabel(left, text="Алгоритм отсечения многоугольника", font=f, anchor="w").pack(fill="x")
        self.opt_alg = ctk.CTkOptionMenu(left, values=ALGS, command=lambda v: self.recompute())
        self.opt_alg.pack(fill="x", pady=(2, 8))
        self.opt_alg.set(ALGS[0])
        ctk.CTkLabel(left, text="Готовые примеры", font=f, anchor="w").pack(fill="x")
        self.opt_preset = ctk.CTkOptionMenu(left, values=PRESETS, command=self.load_preset, dynamic_resizing=False)
        self.opt_preset.pack(fill="x", pady=(2, 8))
        self.opt_preset.set(PRESETS[4])
        ctk.CTkLabel(left, text="Отсекающее окно", font=f, anchor="w").pack(fill="x")
        self.opt_win = ctk.CTkOptionMenu(left, values=["Прямоугольник", "Треугольник", "Шестиугольник (выпуклый)"], command=self.set_window_kind)
        self.opt_win.pack(fill="x", pady=(2, 8))
        ctk.CTkLabel(left, text="Редактирование", font=f, anchor="w").pack(fill="x")
        self.btn_add = ctk.CTkButton(left, text="Добавлять вершины кликом: выкл", command=self.toggle_add)
        self.btn_add.pack(fill="x", pady=2)
        row = ctk.CTkFrame(left, fg_color="transparent")
        row.pack(fill="x", pady=2)
        ctk.CTkButton(row, text="Новое кольцо (дыра)", width=150, command=self.new_ring).pack(side="left", padx=(0, 4))
        ctk.CTkButton(row, text="Удалить вершину", width=120, command=self.drop_vertex).pack(side="left")
        row = ctk.CTkFrame(left, fg_color="transparent")
        row.pack(fill="x", pady=2)
        ctk.CTkButton(row, text="Очистить", width=100, fg_color="gray50", hover_color="gray35", command=self.clear).pack(side="left", padx=(0, 4))
        ctk.CTkButton(row, text="Вписать сцену", width=130, command=self.fit).pack(side="left")
        self.lbl_ring = ctk.CTkLabel(left, text="", anchor="w")
        self.lbl_ring.pack(fill="x", pady=(6, 0))
        ctk.CTkLabel(left, text="Многоугольник задаётся набором контуров; закрашенной считается область по правилу чёт-нечет. Контур №0 — внешний, остальные — дыры или другие фигуры, могут самопересекаться.",
                     anchor="w", justify="left", wraplength=290).pack(fill="x", pady=(8, 0))
        ctk.CTkLabel(left, text="Сазерленд–Ходжман корректен только для выпуклого исходного контура и выпуклого окна; на вогнутых фигурах он оставляет вырожденные рёбра — это видно на примерах.",
                     anchor="w", justify="left", wraplength=290).pack(fill="x", pady=(8, 0))
        right = ctk.CTkFrame(p, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(0, weight=3)
        right.grid_rowconfigure(3, weight=2)
        self.canvas = SceneCanvas(right, theme=self.app.theme)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.canvas.draw_over = self.draw_scene
        self.canvas.on_press = self.on_press
        self.canvas.on_drag = self.on_drag
        self.canvas.on_release = self.on_release
        self.canvas.on_move = lambda wx, wy, e: self.lbl_cursor.configure(text=f"x = {wx:.4f}   y = {wy:.4f}")
        self.lbl_cursor = ctk.CTkLabel(right, text="", anchor="w", font=self.app.f_small)
        self.lbl_cursor.grid(row=1, column=0, sticky="ew", padx=4, pady=(4, 0))
        self.lbl_stat = ctk.CTkLabel(right, text="", anchor="w", justify="left", font=self.app.f_small)
        self.lbl_stat.grid(row=2, column=0, sticky="ew", padx=4)
        self.txt = ctk.CTkTextbox(right, wrap="none", font=self.app.f_mono, height=200)
        self.txt.grid(row=3, column=0, sticky="nsew", pady=(4, 0))
        self.txt.configure(state="disabled")

    def set_theme(self, theme):
        self.canvas.set_theme(theme)

    def clip_polygon(self):
        if self.poly is not None:
            return self.poly
        return window_polygon(tuple(self.rect))

    def load_preset(self, name):
        for c in cases.POLYGON_CASES:
            if c["name"] == name:
                self.rings = [[(float(x), float(y)) for x, y in r] for r in c["rings"]]
                self.rect = [float(v) for v in c["win"]]
                self.poly = None
                self.opt_win.set("Прямоугольник")
                self.opt_alg.set(ALGS[0])
                self.active = 0
                self.recompute()
                self.fit()
                return
        for c in cases.CONVEX_POLYGON_CASES:
            if c["name"] == name:
                self.rings = [[(float(x), float(y)) for x, y in c["subject"]]]
                clip = [(float(x), float(y)) for x, y in c["clip"]]
                self.active = 0
                if len(clip) == 4:
                    xs = [p[0] for p in clip]
                    ys = [p[1] for p in clip]
                    self.rect = [min(xs), min(ys), max(xs), max(ys)]
                    self.poly = None
                    self.opt_win.set("Прямоугольник")
                else:
                    self.poly = clip
                    self.opt_win.set("Треугольник")
                self.opt_alg.set(ALGS[1])
                self.recompute()
                self.fit()
                return

    def set_window_kind(self, v):
        if v == "Прямоугольник":
            self.poly = None
        elif v == "Треугольник":
            x0, y0, x1, y1 = self.rect
            self.poly = [(x0, y0), (x1, y0), ((x0 + x1) / 2, y1)]
        else:
            x0, y0, x1, y1 = self.rect
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            rx, ry = (x1 - x0) / 2, (y1 - y0) / 2
            self.poly = [(cx + rx, cy), (cx + rx / 2, cy + ry), (cx - rx / 2, cy + ry), (cx - rx, cy),
                         (cx - rx / 2, cy - ry), (cx + rx / 2, cy - ry)]
        self.recompute()

    def toggle_add(self):
        self.add_mode = not self.add_mode
        self.btn_add.configure(text="Добавлять вершины кликом: вкл" if self.add_mode else "Добавлять вершины кликом: выкл")

    def new_ring(self):
        self.rings.append([])
        self.active = len(self.rings) - 1
        self.add_mode = True
        self.btn_add.configure(text="Добавлять вершины кликом: вкл")
        self.recompute()

    def drop_vertex(self):
        if self.rings and self.rings[self.active]:
            self.rings[self.active].pop()
            if not self.rings[self.active] and len(self.rings) > 1:
                del self.rings[self.active]
                self.active = max(0, self.active - 1)
            self.recompute()

    def clear(self):
        self.rings = [[]]
        self.active = 0
        self.add_mode = True
        self.btn_add.configure(text="Добавлять вершины кликом: вкл")
        self.recompute()

    def bounds(self):
        pts = [p for r in self.rings for p in r] + self.clip_polygon()
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        pad = max(max(xs) - min(xs), max(ys) - min(ys), 1.0) * 0.1
        return (min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad)

    def fit(self):
        self.canvas.fit_bounds = self.bounds()
        self.canvas.fit()

    def recompute(self):
        rings = [r for r in self.rings if len(r) >= 3]
        clip = self.clip_polygon()
        t0 = time.perf_counter()
        self.fallback = False
        self.note = ""
        try:
            if not rings:
                self.result = []
            elif self.opt_alg.get().startswith("Вейлер"):
                self.result, self.fallback = poly_clip.weiler_atherton_checked(rings, clip)
            else:
                if not poly_clip.is_convex(clip):
                    self.result = []
                    self.note = "окно невыпукло: Сазерленд–Ходжман неприменим"
                else:
                    out = poly_clip.sutherland_hodgman(rings[0], clip)
                    self.result = [{"shell": out, "holes": []}] if out else []
                    if len(rings) > 1:
                        self.note = "учтён только контур №0"
                    if not poly_clip.is_convex(rings[0]):
                        self.note = (self.note + "; " if self.note else "") + "контур невыпуклый — возможны вырожденные рёбра"
        except Exception as e:
            self.result = []
            self.note = f"ошибка: {e}"
        self.elapsed = time.perf_counter() - t0
        shells = len(self.result)
        holes = sum(len(i["holes"]) for i in self.result)
        area = poly_clip.result_area(self.result) if self.result else 0.0
        self.lbl_stat.configure(text=(f"{self.opt_alg.get().split(' (')[0]}: частей {shells}, дыр {holes}, площадь {area:.4f}, время {self.elapsed * 1000:.2f} мс"
                                      + ("; сработал контроль площади (запасной путь)" if self.fallback else "")
                                      + (f"; {self.note}" if self.note else "")))
        self.lbl_ring.configure(text=f"Активный контур: №{self.active} (вершин: {len(self.rings[self.active]) if self.rings else 0}); всего контуров {len(self.rings)}")
        lines = []
        for i, item in enumerate(self.result):
            lines.append(f"Часть {i + 1}: внешний контур, вершин {len(item['shell'])}, площадь {abs(signed_area(item['shell'])):.4f}")
            lines.append("  " + "; ".join(f"({fmt_coord(round(x, 4))}; {fmt_coord(round(y, 4))})" for x, y in item["shell"]))
            for j, h in enumerate(item["holes"]):
                lines.append(f"  дыра {j + 1}: вершин {len(h)}, площадь {abs(signed_area(h)):.4f}")
                lines.append("    " + "; ".join(f"({fmt_coord(round(x, 4))}; {fmt_coord(round(y, 4))})" for x, y in h))
        if not lines:
            lines.append("Видимых частей нет")
        self.txt.configure(state="normal")
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", "\n".join(lines))
        self.txt.configure(state="disabled")
        self.canvas.redraw()

    def draw_scene(self, c):
        pal = c.pal
        for item in self.result:
            if len(item["shell"]) >= 3:
                c.polygon_items(item["shell"], fill=pal["fill_res"], outline=pal["visible"], width=3)
            for h in item["holes"]:
                c.polygon_items(h, fill=pal["hole_bg"], outline=pal["visible"], width=3)
        for ri, r in enumerate(self.rings):
            col = pal["select"] if ri == self.active else pal["source"]
            if len(r) >= 2:
                pts = r + [r[0]] if len(r) >= 3 else r
                for a, b in zip(pts, pts[1:]):
                    c.line(a[0], a[1], b[0], b[1], fill=col, width=2)
            for x, y in r:
                c.dot(x, y, 4, fill=col, outline=col)
        if self.poly is not None:
            c.polygon_items(self.poly, outline=pal["window"], fill="", width=2)
            for x, y in self.poly:
                c.dot(x, y, 4, fill=pal["handle"], outline=pal["handle"])
        else:
            handles.draw_rect_window(c, tuple(self.rect), pal["window"], pal["handle"])
        c.create_text(10, 10, anchor="nw", fill=pal["text"], font=("Segoe UI", 9),
                      text="окно — синий, исходный многоугольник — оранжевый, результат — зелёная заливка")

    def on_press(self, wx, wy, e):
        view = self.canvas.view
        for ri, r in enumerate(self.rings):
            idx = handles.point_hit(view, r, e.x, e.y)
            if idx is not None:
                self.active = ri
                self.drag = ("v", ri, idx)
                return True
        if self.poly is not None:
            idx = handles.point_hit(view, self.poly, e.x, e.y)
            if idx is not None:
                self.drag = ("pv", idx)
                return True
        else:
            h = handles.hit_rect(view, tuple(self.rect), e.x, e.y)
            if h is not None and h != "move":
                self.drag = ("win", handles.begin(self.rect, h, wx, wy))
                return True
        if self.add_mode:
            if not self.rings:
                self.rings = [[]]
            self.rings[self.active].append((wx, wy))
            self.recompute()
            return False
        if self.poly is None:
            h = handles.hit_rect(view, tuple(self.rect), e.x, e.y)
            if h == "move":
                self.drag = ("win", handles.begin(self.rect, h, wx, wy))
                return True
        return False

    def on_drag(self, wx, wy, e):
        d = self.drag
        if d is None:
            return
        if d[0] == "v":
            self.rings[d[1]][d[2]] = (wx, wy)
        elif d[0] == "pv":
            self.poly[d[1]] = (wx, wy)
        elif d[0] == "win":
            self.rect = list(handles.update(d[1], wx, wy))
        self.recompute()

    def on_release(self, wx, wy, e):
        self.drag = None
