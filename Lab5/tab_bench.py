import queue
import threading
from tkinter import filedialog

import customtkinter as ctk

import benchmark
from charts import ChartCanvas

CHARTS = ["Время запроса от глубины", "Время построения от глубины", "Время от плотности данных",
          "Время от размера окна", "Операции на отрезок", "Кандидаты и узлы от глубины"]


class BenchTab:
    def __init__(self, parent, app):
        self.app = app
        self.parent = parent
        self.result = None
        self.q = queue.Queue()
        self.thread = None
        self.cancel_flag = False
        self._build()

    def _build(self):
        p = self.parent
        p.grid_columnconfigure(0, weight=0)
        p.grid_columnconfigure(1, weight=1)
        p.grid_rowconfigure(0, weight=1)
        left = ctk.CTkScrollableFrame(p, width=300)
        left.grid(row=0, column=0, sticky="ns", padx=(0, 8))
        f = self.app.f_head
        ctk.CTkLabel(left, text="Параметры эксперимента", font=f, anchor="w").pack(fill="x")
        cfg = benchmark.BenchConfig()
        self.ent = {}
        for key, label, val in [("big_n", "Отрезков в базе", cfg.big_n), ("ops_n", "Отрезков для подсчёта операций", cfg.ops_n),
                                ("windows", "Окон на замер", cfg.windows), ("max_depth", "Максимальная глубина", 10)]:
            ctk.CTkLabel(left, text=label, anchor="w").pack(fill="x", pady=(4, 0))
            e = ctk.CTkEntry(left)
            e.pack(fill="x")
            e.insert(0, str(val))
            self.ent[key] = e
        self.btn_run = ctk.CTkButton(left, text="Запустить замеры", command=self.start)
        self.btn_run.pack(fill="x", pady=(10, 2))
        self.btn_stop = ctk.CTkButton(left, text="Остановить", fg_color="gray50", hover_color="gray35", command=self.stop, state="disabled")
        self.btn_stop.pack(fill="x", pady=2)
        self.btn_quick = ctk.CTkButton(left, text="Быстрый прогон (50 000)", command=lambda: self.start(quick=True))
        self.btn_quick.pack(fill="x", pady=2)
        self.btn_csv = ctk.CTkButton(left, text="Сохранить CSV…", command=self.save_csv, state="disabled")
        self.btn_csv.pack(fill="x", pady=2)
        self.prog = ctk.CTkProgressBar(left)
        self.prog.pack(fill="x", pady=(10, 2))
        self.prog.set(0)
        self.lbl = ctk.CTkLabel(left, text="Готов к запуску", anchor="w", justify="left", wraplength=270)
        self.lbl.pack(fill="x")
        ctk.CTkLabel(left, text="График", font=f, anchor="w").pack(fill="x", pady=(12, 0))
        self.opt_chart = ctk.CTkOptionMenu(left, values=CHARTS, command=lambda v: self.draw_chart())
        self.opt_chart.pack(fill="x", pady=2)
        self.opt_chart.set(CHARTS[0])
        right = ctk.CTkFrame(p, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(0, weight=3)
        right.grid_rowconfigure(1, weight=2)
        self.chart = ChartCanvas(right, theme=self.app.theme)
        self.chart.grid(row=0, column=0, sticky="nsew")
        self.txt = ctk.CTkTextbox(right, font=self.app.f_mono, wrap="none")
        self.txt.grid(row=1, column=0, sticky="nsew", pady=(6, 0))
        self.txt.insert("1.0", "Нажмите «Запустить замеры». Полный прогон на 500 000 отрезков занимает несколько минут.")
        self.txt.configure(state="disabled")

    def set_theme(self, theme):
        self.chart.set_theme(theme)

    def _config(self, quick):
        if quick:
            return benchmark.BenchConfig(big_n=50_000, ops_n=20_000, windows=20, depths=(0, 2, 4, 6, 8),
                                         densities=(10_000, 25_000, 50_000), window_fracs=(0.02, 0.1, 0.4))
        n = int(float(self.ent["big_n"].get().replace(" ", "")))
        dmax = max(0, min(14, int(self.ent["max_depth"].get())))
        return benchmark.BenchConfig(big_n=max(1000, n), ops_n=max(1000, int(self.ent["ops_n"].get())),
                                     windows=max(5, int(self.ent["windows"].get())), depths=tuple(range(dmax + 1)),
                                     densities=tuple(sorted({max(1000, n // 10), max(1000, n // 5), max(1000, n // 2), n, n * 2})))

    def start(self, quick=False):
        if self.thread is not None and self.thread.is_alive():
            return
        try:
            cfg = self._config(quick)
        except ValueError:
            self.lbl.configure(text="Некорректные параметры")
            return
        self.cancel_flag = False
        self.btn_run.configure(state="disabled")
        self.btn_quick.configure(state="disabled")
        self.btn_stop.configure(state="normal")
        self.btn_csv.configure(state="disabled")
        self.prog.set(0)

        def work():
            r = benchmark.run_benchmark(cfg, progress=lambda f, t: self.q.put(("p", f, t)), cancel=lambda: self.cancel_flag)
            self.q.put(("done", r))

        self.thread = threading.Thread(target=work, daemon=True)
        self.thread.start()
        self.parent.after(100, self._poll)

    def stop(self):
        self.cancel_flag = True
        self.lbl.configure(text="Остановка…")

    def _poll(self):
        done = None
        try:
            while True:
                m = self.q.get_nowait()
                if m[0] == "p":
                    self.prog.set(m[1])
                    self.lbl.configure(text=m[2])
                else:
                    done = m[1]
        except queue.Empty:
            pass
        if done is None:
            self.parent.after(100, self._poll)
            return
        self.result = done
        self.btn_run.configure(state="normal")
        self.btn_quick.configure(state="normal")
        self.btn_stop.configure(state="disabled")
        if done.cancelled:
            self.lbl.configure(text="Остановлено")
            return
        self.btn_csv.configure(state="normal")
        self.prog.set(1)
        self.lbl.configure(text="Готово")
        self.txt.configure(state="normal")
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", benchmark.summary_text(done))
        self.txt.configure(state="disabled")
        self.draw_chart()

    def draw_chart(self):
        r = self.result
        if r is None or r.cancelled:
            return
        k = self.opt_chart.get()
        names = benchmark.DIST_NAMES
        if k == CHARTS[0]:
            ser = [dict(name=d, points=[(x["depth"], x["query_ms"]) for x in r.depth_series[d]]) for d in names]
            ser.append(dict(name="перебор (равном.)", points=[(x["depth"], r.baseline[names[0]]["brute_ms"]) for x in r.depth_series[names[0]]]))
            self.chart.plot(ser, "Время запроса от глубины Quadtree", "глубина", "мс", x_int_ticks=True)
        elif k == CHARTS[1]:
            ser = [dict(name=d, points=[(x["depth"], x["build_s"]) for x in r.depth_series[d]]) for d in names]
            self.chart.plot(ser, "Время построения от глубины", "глубина", "с", x_int_ticks=True)
        elif k == CHARTS[2]:
            ds = r.density_series
            ser = [dict(name="перебор", points=[(x["n"], x["brute_ms"]) for x in ds]),
                   dict(name="AABB", points=[(x["n"], x["prefilter_ms"]) for x in ds]),
                   dict(name="Quadtree", points=[(x["n"], x["tree_ms"]) for x in ds])]
            self.chart.plot(ser, "Время от числа отрезков", "отрезков", "мс")
        elif k == CHARTS[3]:
            ws = r.window_series
            ser = [dict(name="перебор", points=[(x["frac"] * 100, x["brute_ms"]) for x in ws]),
                   dict(name="AABB", points=[(x["frac"] * 100, x["prefilter_ms"]) for x in ws]),
                   dict(name="Quadtree", points=[(x["frac"] * 100, x["tree_ms"]) for x in ws])]
            self.chart.plot(ser, "Время от размера окна", "сторона окна, % сцены", "мс")
        elif k == CHARTS[4]:
            sc = next(iter(r.ops))
            labels = list(r.ops[sc].keys())
            vals = [r.ops[sc][n]["md_per"] for n in labels]
            self.chart.bars(labels, vals, f"Умножений и делений на отрезок: {sc}", "операций", "")
        else:
            d = names[0]
            ser = [dict(name="кандидатов", points=[(x["depth"], x["candidates"]) for x in r.depth_series[d]]),
                   dict(name="узлов посещено", points=[(x["depth"], x["visited"]) for x in r.depth_series[d]])]
            self.chart.plot(ser, "Кандидаты и узлы дерева", "глубина", "штук", x_int_ticks=True)

    def save_csv(self):
        if self.result is None:
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")])
        if path:
            with open(path, "w", encoding="utf-8-sig") as fh:
                fh.write(benchmark.to_csv(self.result))
