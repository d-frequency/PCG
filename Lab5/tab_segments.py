import math
import random
import time
from tkinter import filedialog

import customtkinter as ctk

import cases
import datasets
import handles
import seg_clip
from geometry import EPS, Ops, make_window, window_polygon
from poly_clip import is_convex
from view import SceneCanvas, fmt_coord

ALG_NAMES = ["Сазерленд–Коэн", "Лианг–Барски", "Средняя точка", "Сайрус–Бек"]
HEX_WINDOW = [(1.0, 3.0), (4.0, 0.5), (8.0, 1.5), (9.5, 5.0), (6.0, 9.0), (2.0, 8.0)]


def num(entry):
    return float(entry.get().strip().replace(",", "."))


class SegmentsTab:
    def __init__(self, parent, app):
        self.app = app
        self.parent = parent
        self.segments = []
        self.window = [0.0, 0.0, 10.0, 10.0]
        self.poly_window = [tuple(p) for p in HEX_WINDOW]
        self.results = []
        self.ops = Ops()
        self.elapsed = 0.0
        self.sel = None
        self.drag = None
        self.add_mode = False
        self.pending = None
        self.mode = "rect"
        self._build()
        self.load_example()

    def _build(self):
        p = self.parent
        p.grid_columnconfigure(0, weight=0)
        p.grid_columnconfigure(1, weight=1)
        p.grid_rowconfigure(0, weight=1)
        left = ctk.CTkScrollableFrame(p, width=320)
        left.grid(row=0, column=0, sticky="ns", padx=(0, 8))
        f = self.app.f_head
        ctk.CTkLabel(left, text="Алгоритм отсечения отрезков", font=f, anchor="w").pack(fill="x")
        self.opt_alg = ctk.CTkOptionMenu(left, values=ALG_NAMES, command=lambda v: self.recompute())
        self.opt_alg.pack(fill="x", pady=(2, 8))
        self.opt_alg.set(ALG_NAMES[0])
        ctk.CTkLabel(left, text="Отсекающее окно", font=f, anchor="w").pack(fill="x")
        self.opt_mode = ctk.CTkOptionMenu(left, values=["Прямоугольное", "Выпуклый многоугольник"], command=self._on_mode)
        self.opt_mode.pack(fill="x", pady=(2, 4))
        grid = ctk.CTkFrame(left, fg_color="transparent")
        grid.pack(fill="x")
        self.ent = {}
        for i, (key, label, val) in enumerate([("xmin", "Xmin", "0"), ("ymin", "Ymin", "0"), ("xmax", "Xmax", "10"), ("ymax", "Ymax", "10")]):
            r, c = divmod(i, 2)
            ctk.CTkLabel(grid, text=label, width=44, anchor="e").grid(row=r, column=2 * c, padx=(2, 2), pady=2)
            e = ctk.CTkEntry(grid, width=72)
            e.grid(row=r, column=2 * c + 1, padx=(0, 6), pady=2)
            e.insert(0, val)
            e.bind("<Return>", lambda ev: self.apply_window())
            self.ent[key] = e
        ctk.CTkButton(left, text="Применить окно", command=self.apply_window).pack(fill="x", pady=(4, 8))
        ctk.CTkLabel(left, text="Отрезки", font=f, anchor="w").pack(fill="x")
        row = ctk.CTkFrame(left, fg_color="transparent")
        row.pack(fill="x", pady=2)
        ctk.CTkButton(row, text="Пример из задания", width=140, command=self.load_example).pack(side="left", padx=(0, 4))
        ctk.CTkButton(row, text="Тест-кейсы", width=100, command=self.load_cases).pack(side="left")
        row = ctk.CTkFrame(left, fg_color="transparent")
        row.pack(fill="x", pady=2)
        self.ent_n = ctk.CTkEntry(row, width=70)
        self.ent_n.pack(side="left", padx=(0, 4))
        self.ent_n.insert(0, "200")
        ctk.CTkButton(row, text="Случайные", width=100, command=self.load_random).pack(side="left", padx=(0, 4))
        ctk.CTkButton(row, text="Очистить", width=80, fg_color="gray50", hover_color="gray35", command=self.clear).pack(side="left")
        row = ctk.CTkFrame(left, fg_color="transparent")
        row.pack(fill="x", pady=2)
        ctk.CTkButton(row, text="Загрузить файл…", width=140, command=self.on_load).pack(side="left", padx=(0, 4))
        ctk.CTkButton(row, text="Сохранить…", width=100, command=self.on_save).pack(side="left")
        row = ctk.CTkFrame(left, fg_color="transparent")
        row.pack(fill="x", pady=2)
        self.btn_add = ctk.CTkButton(row, text="Добавить отрезок (2 клика)", width=190, command=self.toggle_add)
        self.btn_add.pack(side="left", padx=(0, 4))
        ctk.CTkButton(row, text="Удалить", width=60, fg_color="gray50", hover_color="gray35", command=self.delete_selected).pack(side="left")
        ctk.CTkLabel(left, text="Вид", font=f, anchor="w").pack(fill="x", pady=(10, 0))
        self.sw_hidden = ctk.CTkSwitch(left, text="Исходные отрезки целиком", command=self.redraw)
        self.sw_hidden.select()
        self.sw_hidden.pack(anchor="w", pady=1)
        self.sw_ends = ctk.CTkSwitch(left, text="Концы отрезков", command=self.redraw)
        self.sw_ends.select()
        self.sw_ends.pack(anchor="w", pady=1)
        ctk.CTkButton(left, text="Вписать сцену в окно", command=self.fit).pack(fill="x", pady=(6, 2))
        ctk.CTkButton(left, text="Сравнить алгоритмы по операциям", command=self.compare_ops).pack(fill="x", pady=2)
        ctk.CTkLabel(left, text=f"ε = {EPS:g}: все сравнения координат выполняются с допуском",
                     anchor="w", justify="left", wraplength=290).pack(fill="x", pady=(8, 0))
        ctk.CTkLabel(left, text="Мышь: тянуть угол/сторону окна, конец или тело отрезка; колесо — масштаб; правая кнопка или пустое место — сдвиг; двойной щелчок — вписать.",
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
        self.canvas.on_move = self.on_move
        self.lbl_cursor = ctk.CTkLabel(right, text="", anchor="w", font=self.app.f_small)
        self.lbl_cursor.grid(row=1, column=0, sticky="ew", padx=4, pady=(4, 0))
        self.lbl_stat = ctk.CTkLabel(right, text="", anchor="w", justify="left", font=self.app.f_small)
        self.lbl_stat.grid(row=2, column=0, sticky="ew", padx=4)
        self.txt = ctk.CTkTextbox(right, wrap="none", font=self.app.f_mono, height=200)
        self.txt.grid(row=3, column=0, sticky="nsew", pady=(4, 0))
        self.txt.configure(state="disabled")

    def set_theme(self, theme):
        self.canvas.set_theme(theme)

    def set_text(self, text):
        self.txt.configure(state="normal")
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", text)
        self.txt.configure(state="disabled")

    def win_polygon(self):
        if self.mode == "poly":
            return self.poly_window
        return window_polygon(tuple(self.window))

    def scene_bounds(self):
        xs = [self.window[0], self.window[2]] if self.mode == "rect" else [p[0] for p in self.poly_window]
        ys = [self.window[1], self.window[3]] if self.mode == "rect" else [p[1] for p in self.poly_window]
        for s in self.segments[:5000]:
            xs += [s[0], s[2]]
            ys += [s[1], s[3]]
        if not xs:
            return (-1, -1, 11, 11)
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        pad = max(x1 - x0, y1 - y0, 1.0) * 0.08
        return (x0 - pad, y0 - pad, x1 + pad, y1 + pad)

    def fit(self):
        self.canvas.fit_bounds = self.scene_bounds()
        self.canvas.fit()

    def _on_mode(self, v):
        self.mode = "poly" if v.startswith("Выпукл") else "rect"
        if self.mode == "poly":
            self.opt_alg.set("Сайрус–Бек")
        self.recompute()
        self.fit()

    def apply_window(self):
        try:
            w = make_window(num(self.ent["xmin"]), num(self.ent["ymin"]), num(self.ent["xmax"]), num(self.ent["ymax"]))
        except ValueError:
            self.lbl_stat.configure(text="Некорректные координаты окна")
            return
        self.window = list(w)
        self.recompute()

    def sync_entries(self):
        for k, v in zip(("xmin", "ymin", "xmax", "ymax"), self.window):
            self.ent[k].delete(0, "end")
            self.ent[k].insert(0, fmt_coord(round(v, 6)))

    def load_example(self):
        self.segments = [[-4.0, 2.0, 14.0, 8.0], [2.0, 2.0, 8.0, 7.0], [-3.0, -3.0, -1.0, 12.0], [5.0, -4.0, 5.0, 14.0],
                         [-5.0, 5.0, 15.0, 5.0], [11.0, 1.0, 14.0, 6.0], [3.0, 12.0, 12.0, 3.0], [1.0, 1.0, 1.0, 1.0],
                         [-2.0, -2.0, 12.0, 12.0], [0.0, 0.0, 10.0, 0.0]]
        self.window = [0.0, 0.0, 10.0, 10.0]
        self.mode = "rect"
        self.opt_mode.set("Прямоугольное")
        self.sync_entries()
        self.sel = None
        self.recompute()
        self.fit()

    def load_cases(self):
        self.segments = [[float(v) for v in c[2]] for c in cases.SEGMENT_CASES]
        self.window = [float(v) for v in cases.WINDOW]
        self.mode = "rect"
        self.opt_mode.set("Прямоугольное")
        self.sync_entries()
        self.recompute()
        self.fit()

    def load_random(self):
        try:
            n = max(1, min(int(num(self.ent_n)), 20000))
        except ValueError:
            return
        xmin, ymin, xmax, ymax = self.window
        w = max(xmax - xmin, 1.0)
        h = max(ymax - ymin, 1.0)
        rnd = random.Random(time.time_ns())
        self.segments = []
        for _ in range(n):
            self.segments.append([rnd.uniform(xmin - w, xmax + w), rnd.uniform(ymin - h, ymax + h),
                                  rnd.uniform(xmin - w, xmax + w), rnd.uniform(ymin - h, ymax + h)])
        self.sel = None
        self.recompute()
        self.fit()

    def clear(self):
        self.segments = []
        self.sel = None
        self.recompute()

    def on_load(self):
        path = filedialog.askopenfilename(title="Файл с отрезками", filetypes=[("Текст", "*.txt *.dat"), ("Все файлы", "*.*")])
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as fh:
                segs, win = datasets.parse_segments_text(fh.read())
        except Exception as e:
            self.lbl_stat.configure(text=f"Ошибка чтения файла: {e}")
            return
        self.segments = [list(s) for s in segs]
        self.window = list(win)
        self.mode = "rect"
        self.opt_mode.set("Прямоугольное")
        self.sync_entries()
        self.recompute()
        self.fit()

    def on_save(self):
        path = filedialog.asksaveasfilename(title="Сохранить отрезки", defaultextension=".txt", filetypes=[("Текст", "*.txt")])
        if not path:
            return
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(datasets.format_segments_text([tuple(s) for s in self.segments], tuple(self.window)))
        self.lbl_stat.configure(text=f"Сохранено: {path}")

    def toggle_add(self):
        self.add_mode = not self.add_mode
        self.pending = None
        self.btn_add.configure(text="Режим добавления: кликните 2 точки" if self.add_mode else "Добавить отрезок (2 клика)")

    def delete_selected(self):
        if self.sel is not None and 0 <= self.sel < len(self.segments):
            del self.segments[self.sel]
            self.sel = None
            self.recompute()

    def algorithm(self):
        name = self.opt_alg.get()
        if self.mode == "poly" or name == "Сайрус–Бек":
            poly = self.win_polygon()
            if not is_convex(poly):
                return None, name
            edges = seg_clip.prepare_convex(poly)
            return (lambda x1, y1, x2, y2, w, o: seg_clip.cyrus_beck(x1, y1, x2, y2, edges, o)), "Сайрус–Бек"
        return seg_clip.ALGORITHMS[name], name

    def recompute(self, table=True):
        fn, name = self.algorithm()
        self.ops = Ops()
        if fn is None:
            self.results = [None] * len(self.segments)
            self.lbl_stat.configure(text="Окно невыпукло: алгоритм Сайруса–Бека неприменим")
            self.redraw()
            return
        win = tuple(self.window)
        t0 = time.perf_counter()
        self.results = [fn(s[0], s[1], s[2], s[3], win, self.ops) for s in self.segments]
        self.elapsed = time.perf_counter() - t0
        full = part = hidden = 0
        for s, r in zip(self.segments, self.results):
            if r is None:
                hidden += 1
            elif all(abs(a - b) <= 1e-6 for a, b in zip(r[1:], s)):
                full += 1
            else:
                part += 1
        o = self.ops
        self.lbl_stat.configure(text=(f"{name}: отрезков {len(self.segments)} — полностью видимых {full}, частично {part}, невидимых {hidden};  "
                                      f"время {self.elapsed * 1000:.2f} мс;  умн. {o.mul}, дел. {o.div}, сл. {o.add}, сравн. {o.cmp}"))
        if table:
            self.fill_table()
        self.redraw()

    def fill_table(self):
        lines = [f"{'№':>4}  {'исходный отрезок':<42}{'статус':<20}видимая часть"]
        for i, (s, r) in enumerate(zip(self.segments, self.results)):
            if i >= 300:
                lines.append(f"… ещё {len(self.segments) - 300}")
                break
            src = f"({fmt_coord(round(s[0], 4))}; {fmt_coord(round(s[1], 4))}) – ({fmt_coord(round(s[2], 4))}; {fmt_coord(round(s[3], 4))})"
            if r is None:
                st, vis = "невидим", "—"
            else:
                st = "видим полностью" if all(abs(a - b) <= 1e-6 for a, b in zip(r[1:], s)) else "видим частично"
                vis = f"({fmt_coord(round(r[1], 4))}; {fmt_coord(round(r[2], 4))}) – ({fmt_coord(round(r[3], 4))}; {fmt_coord(round(r[4], 4))})"
            lines.append(f"{i + 1:>4}  {src:<42}{st:<20}{vis}")
        self.set_text("\n".join(lines))

    def compare_ops(self):
        if not self.segments:
            return
        win = tuple(self.window)
        edges = seg_clip.prepare_convex(window_polygon(win))
        algs = [("Сазерленд–Коэн", seg_clip.cohen_sutherland), ("Лианг–Барски", seg_clip.liang_barsky),
                ("Сайрус–Бек", lambda x1, y1, x2, y2, w, o: seg_clip.cyrus_beck(x1, y1, x2, y2, edges, o)),
                ("Средняя точка", seg_clip.midpoint_clip)]
        n = len(self.segments)
        lines = [f"Операции на один отрезок, всего отрезков: {n}, окно {tuple(round(v, 3) for v in win)}",
                 f"{'алгоритм':<18}{'умн.':>8}{'дел.':>8}{'сл.':>8}{'сравн.':>9}{'умн+дел':>9}{'время, мс':>11}"]
        for name, fn in algs:
            o = Ops()
            t0 = time.perf_counter()
            for s in self.segments:
                fn(s[0], s[1], s[2], s[3], win, o)
            dt = (time.perf_counter() - t0) * 1000
            lines.append(f"{name:<18}{o.mul / n:>8.2f}{o.div / n:>8.2f}{o.add / n:>8.2f}{o.cmp / n:>9.2f}{(o.mul + o.div) / n:>9.2f}{dt:>11.2f}")
        self.set_text("\n".join(lines))

    def draw_scene(self, c):
        pal = c.pal
        if self.mode == "poly":
            c.polygon_items(self.poly_window, outline=pal["window"], fill="", width=2)
            for x, y in self.poly_window:
                c.dot(x, y, 4, fill=pal["handle"], outline=pal["handle"])
        else:
            handles.draw_rect_window(c, tuple(self.window), pal["window"], pal["handle"])
        for i, (s, r) in enumerate(zip(self.segments, self.results)):
            col = pal["select"] if i == self.sel else pal["source"]
            if self.sw_hidden.get():
                c.line(s[0], s[1], s[2], s[3], fill=col, width=1)
            if r is not None:
                c.line(r[1], r[2], r[3], r[4], fill=pal["visible"], width=3)
            if self.sw_ends.get() and len(self.segments) <= 400:
                c.dot(s[0], s[1], 3, fill=col, outline=col)
                c.dot(s[2], s[3], 3, fill=col, outline=col)
        if self.pending is not None:
            c.dot(self.pending[0], self.pending[1], 5, fill=pal["select"], outline=pal["select"])
        c.create_text(10, 10, anchor="nw", fill=pal["text"], font=("Segoe UI", 9),
                      text="окно — синий, исходные отрезки — оранжевый, видимые части — зелёный")

    def redraw(self):
        self.canvas.redraw()

    def on_move(self, wx, wy, e):
        self.lbl_cursor.configure(text=f"x = {wx:.4f}   y = {wy:.4f}")

    def on_press(self, wx, wy, e):
        view = self.canvas.view
        if self.add_mode:
            if self.pending is None:
                self.pending = (wx, wy)
            else:
                self.segments.append([self.pending[0], self.pending[1], wx, wy])
                self.pending = None
                self.sel = len(self.segments) - 1
                self.recompute()
            self.redraw()
            return False
        best = None
        bd = 82
        for i, s in enumerate(self.segments[:5000]):
            for k in (0, 1):
                su, sv = view.to_screen(s[2 * k], s[2 * k + 1])
                d = (e.x - su) ** 2 + (e.y - sv) ** 2
                if d < bd:
                    best, bd = (i, k), d
        if best is not None:
            self.sel = best[0]
            self.drag = ("end", best[0], best[1])
            self.redraw()
            return True
        if self.mode == "poly":
            idx = handles.point_hit(view, self.poly_window, e.x, e.y)
            if idx is not None:
                self.drag = ("pv", idx)
                return True
        else:
            h = handles.hit_rect(view, tuple(self.window), e.x, e.y)
            if h is not None and h != "move":
                self.drag = ("win", handles.begin(self.window, h, wx, wy))
                return True
        for i, s in enumerate(self.segments[:5000]):
            u1, v1 = view.to_screen(s[0], s[1])
            u2, v2 = view.to_screen(s[2], s[3])
            if _dist(e.x, e.y, u1, v1, u2, v2) <= 6:
                self.sel = i
                self.drag = ("seg", i, wx, wy, tuple(s))
                self.redraw()
                return True
        if self.mode == "rect":
            h = handles.hit_rect(view, tuple(self.window), e.x, e.y)
            if h == "move":
                self.drag = ("win", handles.begin(self.window, h, wx, wy))
                return True
        return False

    def on_drag(self, wx, wy, e):
        d = self.drag
        if d is None:
            return
        if d[0] == "end":
            s = self.segments[d[1]]
            s[2 * d[2]] = wx
            s[2 * d[2] + 1] = wy
        elif d[0] == "seg":
            s = self.segments[d[1]]
            dx, dy = wx - d[2], wy - d[3]
            o = d[4]
            s[0], s[1], s[2], s[3] = o[0] + dx, o[1] + dy, o[2] + dx, o[3] + dy
        elif d[0] == "win":
            self.window = list(handles.update(d[1], wx, wy))
        elif d[0] == "pv":
            self.poly_window[d[1]] = (wx, wy)
        self.recompute(table=False)

    def on_release(self, wx, wy, e):
        if self.drag is not None:
            if self.drag[0] == "win":
                self.sync_entries()
            self.drag = None
            self.recompute()


def _dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 <= 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))
