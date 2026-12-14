import math
import queue
import threading
import time
import tkinter as tk
from collections import deque

import customtkinter as ctk

import datasets
import handles
import raster
from spatial import QuadTree, SegmentSet
from view import SceneCanvas

METHODS = ["Quadtree + AABB-префильтр", "Только AABB (битовые маски)", "Полный перебор (Лианг–Барски)"]
EXTENT = (0.0, 0.0, 1000.0, 1000.0)


class BigDataTab:
    def __init__(self, parent, app):
        self.app = app
        self.parent = parent
        self.seg = None
        self.tree = None
        self.win = [400.0, 400.0, 500.0, 500.0]
        self.photo = None
        self.bg = None
        self.bg_key = None
        self.img_key = None
        self.need_compose = False
        self.bg_job = None
        self.frame_job = None
        self.running = False
        self.drag = None
        self.q = queue.Queue()
        self.times = deque(maxlen=60)
        self.stamps = deque(maxlen=60)
        self.last = {}
        self.t_start = time.perf_counter()
        self._build()

    def _build(self):
        p = self.parent
        p.grid_columnconfigure(0, weight=0)
        p.grid_columnconfigure(1, weight=1)
        p.grid_rowconfigure(0, weight=1)
        left = ctk.CTkScrollableFrame(p, width=320)
        left.grid(row=0, column=0, sticky="ns", padx=(0, 8))
        f = self.app.f_head
        ctk.CTkLabel(left, text="База отрезков", font=f, anchor="w").pack(fill="x")
        grid = ctk.CTkFrame(left, fg_color="transparent")
        grid.pack(fill="x")
        ctk.CTkLabel(grid, text="Число", width=60, anchor="e").grid(row=0, column=0, pady=2)
        self.ent_n = ctk.CTkEntry(grid, width=100)
        self.ent_n.grid(row=0, column=1, padx=4)
        self.ent_n.insert(0, "500000")
        ctk.CTkLabel(grid, text="Длина ≤", width=60, anchor="e").grid(row=1, column=0, pady=2)
        self.ent_len = ctk.CTkEntry(grid, width=100)
        self.ent_len.grid(row=1, column=1, padx=4)
        self.ent_len.insert(0, "20")
        self.opt_dist = ctk.CTkOptionMenu(left, values=list(datasets.GENERATORS.keys()))
        self.opt_dist.pack(fill="x", pady=(4, 2))
        self.opt_dist.set("кластеры")
        self.lbl_depth = ctk.CTkLabel(left, text="Глубина Quadtree: 6", anchor="w")
        self.lbl_depth.pack(fill="x", pady=(6, 0))
        self.sld_depth = ctk.CTkSlider(left, from_=0, to=10, number_of_steps=10, command=self._on_depth)
        self.sld_depth.pack(fill="x")
        self.sld_depth.set(6)
        self.btn_gen = ctk.CTkButton(left, text="Создать базу и построить дерево", command=self.generate)
        self.btn_gen.pack(fill="x", pady=(6, 2))
        self.pb = ctk.CTkProgressBar(left, mode="indeterminate")
        self.pb.pack(fill="x", pady=2)
        self.pb.set(0)
        ctk.CTkLabel(left, text="Метод отсечения", font=f, anchor="w").pack(fill="x", pady=(10, 0))
        self.opt_method = ctk.CTkOptionMenu(left, values=METHODS, command=lambda v: self.request())
        self.opt_method.pack(fill="x", pady=2)
        self.opt_method.set(METHODS[0])
        self.lbl_size = ctk.CTkLabel(left, text="Размер окна, % стороны сцены: 10", anchor="w")
        self.lbl_size.pack(fill="x", pady=(8, 0))
        self.sld_size = ctk.CTkSlider(left, from_=1, to=60, number_of_steps=59, command=self._on_size)
        self.sld_size.pack(fill="x")
        self.sld_size.set(10)
        self.sw_follow = ctk.CTkSwitch(left, text="Окно следует за курсором")
        self.sw_follow.pack(anchor="w", pady=(8, 1))
        self.sw_fly = ctk.CTkSwitch(left, text="Автопролёт окна (замер FPS)", command=self.toggle_fly)
        self.sw_fly.pack(anchor="w", pady=1)
        self.sw_cells = ctk.CTkSwitch(left, text="Границы ячеек дерева", command=self.request)
        self.sw_cells.pack(anchor="w", pady=1)
        self.sw_bg = ctk.CTkSwitch(left, text="Фон: вся база", command=self._invalidate_bg)
        self.sw_bg.select()
        self.sw_bg.pack(anchor="w", pady=1)
        ctk.CTkLabel(left, text="Окно можно тянуть мышью. Показаны только видимые части отрезков (зелёный), весь набор — бледно-серый фон. Колесо — масштаб, правая кнопка — сдвиг.",
                     anchor="w", justify="left", wraplength=290).pack(fill="x", pady=(10, 0))
        right = ctk.CTkFrame(p, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(0, weight=1)
        self.canvas = SceneCanvas(right, theme=self.app.theme, show_grid=False)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.canvas.fit_bounds = (-30.0, -30.0, 1030.0, 1030.0)
        self.canvas.draw_under = self.draw_under
        self.canvas.draw_over = self.draw_over
        self.canvas.on_press = self.on_press
        self.canvas.on_drag = self.on_drag
        self.canvas.on_release = lambda wx, wy, e: setattr(self, "drag", None)
        self.canvas.on_move = self.on_move
        self.lbl_stat = ctk.CTkLabel(right, text="База не создана", anchor="w", justify="left", font=self.app.f_small)
        self.lbl_stat.grid(row=1, column=0, sticky="ew", padx=4, pady=(4, 0))
        self.lbl_perf = ctk.CTkLabel(right, text="", anchor="w", justify="left", font=self.app.f_small)
        self.lbl_perf.grid(row=2, column=0, sticky="ew", padx=4)

    def set_theme(self, theme):
        self.canvas.set_theme(theme)
        self._invalidate_bg()

    def _on_depth(self, v):
        self.lbl_depth.configure(text=f"Глубина Quadtree: {int(round(v))}")

    def _on_size(self, v):
        self.lbl_size.configure(text=f"Размер окна, % стороны сцены: {int(round(v))}")
        cx = (self.win[0] + self.win[2]) / 2
        cy = (self.win[1] + self.win[3]) / 2
        s = EXTENT[2] * v / 100.0
        self.win = [cx - s / 2, cy - s / 2, cx + s / 2, cy + s / 2]
        self.request()

    def generate(self):
        try:
            n = max(1000, min(int(self.ent_n.get()), 3_000_000))
            ml = float(self.ent_len.get().replace(",", "."))
        except ValueError:
            self.lbl_stat.configure(text="Некорректные параметры базы")
            return
        dist = self.opt_dist.get()
        depth = int(round(self.sld_depth.get()))
        self.btn_gen.configure(state="disabled")
        self.pb.start()
        self.lbl_stat.configure(text=f"Генерация {n:,} отрезков…".replace(",", " "))

        def work():
            t0 = time.perf_counter()
            data = datasets.GENERATORS[dist](n, extent=EXTENT, max_len=ml, seed=int(time.time()) % 100000)
            seg = SegmentSet(*data)
            t1 = time.perf_counter()
            tree = QuadTree(seg, depth)
            t2 = time.perf_counter()
            self.q.put((seg, tree, t1 - t0, t2 - t1, dist))

        threading.Thread(target=work, daemon=True).start()
        self.canvas.after(100, self._poll)

    def _poll(self):
        try:
            seg, tree, tg, tb, dist = self.q.get_nowait()
        except queue.Empty:
            self.canvas.after(100, self._poll)
            return
        self.seg, self.tree = seg, tree
        self.pb.stop()
        self.pb.set(0)
        self.btn_gen.configure(state="normal")
        lv = ", ".join(str(int(c)) for c in tree.level_counts)
        self.info = (f"База «{dist}»: {seg.n:,} отрезков; глубина дерева {tree.depth}; генерация {tg:.2f} с, построение дерева {tb:.2f} с; "
                     f"память дерева {tree.memory_bytes() / 1e6:.0f} МБ; отрезков по уровням 0…{tree.depth}: {lv}").replace(",", " ")
        self.lbl_stat.configure(text=self.info)
        self.bg_key = None
        self.request()

    def query(self):
        win = tuple(self.win)
        m = self.opt_method.get()
        if m == METHODS[0]:
            r = self.tree.query(win)
            self.last = dict(self.tree.last_stats)
        elif m == METHODS[1]:
            r = self.seg.prefilter(win)
            self.last = {}
        else:
            r = self.seg.brute_force(win)
            self.last = {}
        return r

    def compose(self, key):
        w, h = self.canvas.size()
        t0 = time.perf_counter()
        ids, a, b, c, d = self.query()
        t1 = time.perf_counter()
        pal = self.canvas.pal
        if self.sw_bg.get() and self.bg is not None and self.bg_key == key:
            buf = self.bg.copy()
        else:
            buf = raster.new_buffer(w, h, pal["bg"])
            if self.sw_bg.get() and self.bg_key != key:
                self._schedule_bg()
        raster.plot_segments(buf, self.canvas.view, (a, b, c, d), pal["visible"])
        self.photo = tk.PhotoImage(master=self.canvas, data=raster.to_ppm(buf), format="PPM")
        t2 = time.perf_counter()
        self.img_key = key
        self.times.append(((t1 - t0) * 1000.0, (t2 - t1) * 1000.0))
        self.found = int(ids.size)

    def _view_key(self):
        v = self.canvas.view
        w, h = self.canvas.size()
        return (w, h, round(v.scale, 6), round(v.ox, 2), round(v.oy, 2), self.canvas.pal["bg"])

    def _schedule_bg(self):
        if self.bg_job is not None:
            self.canvas.after_cancel(self.bg_job)
        self.bg_job = self.canvas.after(250, self._build_bg)

    def _invalidate_bg(self):
        self.bg_key = None
        self.need_compose = True
        self.canvas.redraw()

    def _build_bg(self):
        self.bg_job = None
        if self.seg is None:
            return
        key = self._view_key()
        w, h = self.canvas.size()
        pal = self.canvas.pal
        buf = raster.new_buffer(w, h, pal["bg"])
        raster.plot_segments(buf, self.canvas.view, (self.seg.x1, self.seg.y1, self.seg.x2, self.seg.y2), pal["hidden"])
        self.bg = buf
        self.bg_key = key
        self.need_compose = True
        self.canvas.redraw()

    def draw_under(self, c):
        w, h = c.size()
        if self.seg is None:
            c.create_text(w / 2, h / 2, fill=c.pal["axis"], font=("Segoe UI", 11),
                          text="Нажмите «Создать базу и построить дерево»")
            return
        key = self._view_key()
        if self.need_compose or key != self.img_key:
            self.compose(key)
            self.need_compose = False
        if self.photo is not None:
            c.create_image(0, 0, image=self.photo, anchor="nw")

    def draw_over(self, c):
        pal = c.pal
        if self.seg is None:
            return
        if self.sw_cells.get() and self.tree is not None:
            d = min(self.tree.depth, 6)
            n = 1 << d
            size = self.tree.size
            for i in range(n + 1):
                v = self.tree.X0 + size * i / n
                c.line(v, self.tree.Y0, v, self.tree.Y0 + size, fill=pal["axis"], dash=(2, 4))
                v = self.tree.Y0 + size * i / n
                c.line(self.tree.X0, v, self.tree.X0 + size, v, fill=pal["axis"], dash=(2, 4))
        handles.draw_rect_window(c, tuple(self.win), pal["window"], pal["handle"])

    def request(self):
        if self.seg is None:
            return
        self.need_compose = True
        if self.frame_job is None:
            self.frame_job = self.canvas.after_idle(self._do_frame)

    def _do_frame(self):
        self.frame_job = None
        self.stamps.append(time.perf_counter())
        self.canvas.redraw()
        self._update_perf()

    def _update_perf(self):
        if not self.times:
            return
        q = sum(t[0] for t in self.times) / len(self.times)
        r = sum(t[1] for t in self.times) / len(self.times)
        txt = (f"Отсечение: {q:.2f} мс (≈ {1000.0 / max(q, 1e-6):.0f} запросов/с);  отрисовка: {r:.1f} мс;  "
               f"видимых отрезков: {getattr(self, 'found', 0):,}".replace(",", " "))
        if self.last:
            txt += (f";  узлов дерева посещено {self.last['visited_nodes']}, принято целиком {self.last['accepted_whole']:,}, "
                    f"кандидатов на точное отсечение {self.last['candidates']:,}".replace(",", " "))
        if self.running and len(self.stamps) > 5:
            span = self.stamps[-1] - self.stamps[0]
            txt += f";  измеренная частота кадров {(len(self.stamps) - 1) / max(span, 1e-9):.0f} FPS"
        self.lbl_perf.configure(text=txt)

    def toggle_fly(self):
        self.running = bool(self.sw_fly.get())
        self.stamps.clear()
        if self.running and self.seg is not None:
            self.t_start = time.perf_counter()
            self.canvas.after(1, self._fly)
        elif self.running:
            self.sw_fly.deselect()
            self.running = False

    def _fly(self):
        if not self.running:
            return
        t = time.perf_counter() - self.t_start
        s = self.win[2] - self.win[0]
        half = s / 2.0
        cx = 500.0 + (500.0 - half) * math.sin(0.7 * t)
        cy = 500.0 + (500.0 - half) * math.sin(1.1 * t + 1.0)
        self.win = [cx - half, cy - half, cx + half, cy + half]
        self.need_compose = True
        self.stamps.append(time.perf_counter())
        self.canvas.redraw()
        self._update_perf()
        self.canvas.after(1, self._fly)

    def on_move(self, wx, wy, e):
        if self.seg is None or self.running or not self.sw_follow.get():
            return
        s = self.win[2] - self.win[0]
        self.win = [wx - s / 2, wy - s / 2, wx + s / 2, wy + s / 2]
        self.request()

    def on_press(self, wx, wy, e):
        if self.seg is None or self.running:
            return False
        h = handles.hit_rect(self.canvas.view, tuple(self.win), e.x, e.y)
        if h is None:
            return False
        self.drag = handles.begin(self.win, h, wx, wy)
        return True

    def on_drag(self, wx, wy, e):
        if self.drag is None:
            return
        self.win = list(handles.update(self.drag, wx, wy))
        self.request()
