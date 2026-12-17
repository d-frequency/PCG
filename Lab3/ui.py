"""Графический интерфейс (Presentation Layer).

Только отображение: исходное и результат, гистограммы, ползунки и кнопки.
Вся математика находится в thresholding.py / pointops.py, доступ к
пикселям - в pixelbuffer.py. Обработка идёт в фоновом потоке, окно не
зависает даже на снимках в десятки мегапикселей.
"""
import os
import queue
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from PIL import ImageTk

import pointops as po
import thresholding as th
from histogram import histogram, stats, percentile_bounds
from parallel import WORKERS
from pixelbuffer import load_gray, save_gray, to_pil_fit, resize_nearest

BG = "#f0f0f0"
HIST_H = 130


class HistView(tk.Canvas):
    """Гистограмма 256 уровней; опционально логарифмическая шкала и линия порога."""

    def __init__(self, master, color="#444444", **kw):
        super().__init__(master, height=HIST_H, bg="#ffffff", highlightthickness=1,
                         highlightbackground="#bbbbbb", **kw)
        self.color = color
        self.hist = None
        self.marks = []
        self.log = False
        self.bind("<Configure>", lambda e: self.redraw())

    def set(self, hist, marks=()):
        self.hist = hist
        self.marks = list(marks)
        self.redraw()

    def redraw(self):
        self.delete("all")
        if self.hist is None:
            return
        w = max(self.winfo_width(), 260)
        h = HIST_H
        pad = 14
        data = self.hist.astype(float)
        if self.log:
            import math
            data = [math.log1p(v) for v in data]
        mx = max(max(data), 1e-9)
        bw = (w - 2 * 6) / 256.0
        for i, v in enumerate(data):
            bh = (h - pad - 4) * v / mx
            x0 = 6 + i * bw
            self.create_rectangle(x0, h - pad - bh, x0 + max(bw, 1), h - pad,
                                  fill=self.color, outline=self.color)
        for t, col in self.marks:
            x = 6 + (t + 0.5) * bw
            self.create_line(x, 2, x, h - pad, fill=col, width=2)
            self.create_text(x + 3, 8, text=str(t), anchor="w", fill=col, font=("TkDefaultFont", 9))
        for v in (0, 64, 128, 192, 255):
            self.create_text(6 + (v + 0.5) * bw, h - 6, text=str(v), font=("TkDefaultFont", 8),
                             fill="#666666")


class ImageView(tk.Canvas):
    """Показ изображения с вписыванием в окно (только отображение)."""

    def __init__(self, master, **kw):
        super().__init__(master, bg="#202020", highlightthickness=0, **kw)
        self.arr = None
        self._photo = None
        self.bind("<Configure>", lambda e: self.redraw())

    def set(self, arr):
        self.arr = arr
        self.redraw()

    def redraw(self):
        self.delete("all")
        if self.arr is None:
            self.create_text(self.winfo_width() // 2, self.winfo_height() // 2,
                             text="нет изображения", fill="#888888")
            return
        w, h = max(self.winfo_width(), 50), max(self.winfo_height(), 50)
        self._photo = ImageTk.PhotoImage(to_pil_fit(self.arr, w, h))
        self.create_image(w // 2, h // 2, image=self._photo, anchor="center")


class App(tk.Tk):
    POINT_OPS = [
        ("Сложение с константой: I + c", "add"),
        ("Умножение на константу: k * I", "mul"),
        ("Негатив: 255 - I", "neg"),
        ("Логарифм: c * ln(1 + I)", "log"),
        ("Степенное (гамма): I^g", "gamma"),
        ("Второе изображение: A + B", "two:add"),
        ("Второе изображение: A - B", "two:sub"),
        ("Второе изображение: |A - B|", "two:absdiff"),
        ("Второе изображение: A * B", "two:mul"),
        ("Второе изображение: (A + B) / 2", "two:avg"),
        ("Второе изображение: min(A, B)", "two:min"),
        ("Второе изображение: max(A, B)", "two:max"),
    ]

    def __init__(self):
        super().__init__()
        os.environ["TK_SILENCE_DEPRECATION"] = "1"
        self.title("Лабораторная 3. Пороговая обработка и контрастирование (вариант 6)")
        self.geometry("1400x820")
        self.minsize(1100, 700)
        self.original = None     # то, что загружено из файла
        self.source = None       # текущее исходное (может быть результатом прошлой операции)
        self.result = None
        self.second = None
        self.path = ""
        self.q = queue.Queue()
        self.busy = False
        self._style()
        self._build()
        self.after(60, self._poll)

    # ------------------------------------------------------------ вид -----
    def _style(self):
        s = ttk.Style(self)
        try:
            s.theme_use("clam")
        except tk.TclError:
            pass
        s.configure("TFrame", background=BG)
        s.configure("TLabel", background=BG)
        s.configure("TCheckbutton", background=BG)
        s.configure("TRadiobutton", background=BG)
        s.configure("TLabelframe", background=BG)
        s.configure("TLabelframe.Label", background=BG, font=("TkDefaultFont", 10, "bold"))
        s.configure("Hint.TLabel", background=BG, foreground="#555555")
        self.configure(bg=BG)

    def _build(self):
        top = ttk.Frame(self, padding=(8, 6))
        top.pack(fill="x")
        ttk.Button(top, text="Открыть изображение...", command=self.open_image).pack(side="left")
        ttk.Button(top, text="Сохранить результат...", command=self.save_result).pack(side="left", padx=6)
        ttk.Button(top, text="Результат → исходное", command=self.result_to_source).pack(side="left")
        ttk.Button(top, text="Сбросить к оригиналу", command=self.reset).pack(side="left", padx=6)
        self.progress = ttk.Progressbar(top, mode="indeterminate", length=160)
        self.progress.pack(side="right")
        self.status = ttk.Label(top, text="Откройте изображение (PNG, JPEG, BMP, TIFF, 16-бит PNG/TIFF)")
        self.status.pack(side="right", padx=10)

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True)

        left = ttk.Frame(body, padding=(8, 0, 4, 8), width=360)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        self.nb = ttk.Notebook(left)
        self.nb.pack(fill="both", expand=True)
        self._tab_global()
        self._tab_adaptive()
        self._tab_point()
        self._tab_contrast()

        right = ttk.Frame(body, padding=(4, 0, 8, 8))
        right.pack(side="left", fill="both", expand=True)
        right.columnconfigure(0, weight=1, uniform="c")
        right.columnconfigure(1, weight=1, uniform="c")
        right.rowconfigure(1, weight=1)
        self.lbl_src = ttk.Label(right, text="Исходное", font=("TkDefaultFont", 10, "bold"))
        self.lbl_res = ttk.Label(right, text="Результат", font=("TkDefaultFont", 10, "bold"))
        self.lbl_src.grid(row=0, column=0, sticky="w", padx=3)
        self.lbl_res.grid(row=0, column=1, sticky="w", padx=3)
        self.view_src = ImageView(right)
        self.view_res = ImageView(right)
        self.view_src.grid(row=1, column=0, sticky="nsew", padx=3, pady=2)
        self.view_res.grid(row=1, column=1, sticky="nsew", padx=3, pady=2)
        self.hist_src = HistView(right, "#3a5f9e")
        self.hist_res = HistView(right, "#b0543c")
        self.hist_src.grid(row=2, column=0, sticky="ew", padx=3, pady=2)
        self.hist_res.grid(row=2, column=1, sticky="ew", padx=3, pady=2)
        self.st_src = ttk.Label(right, text="", style="Hint.TLabel")
        self.st_res = ttk.Label(right, text="", style="Hint.TLabel")
        self.st_src.grid(row=3, column=0, sticky="w", padx=3)
        self.st_res.grid(row=3, column=1, sticky="w", padx=3)
        self.log_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(right, text="Логарифмическая шкала гистограмм", variable=self.log_var,
                        command=self._toggle_log).grid(row=4, column=0, columnspan=2, sticky="w", padx=3, pady=3)

    # --------------------------------------------------- вспомогательное --
    def _slider(self, parent, text, var, lo, hi, step, fmt="{:.0f}", odd=False):
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=2)
        ttk.Label(row, text=text).pack(anchor="w")
        line = ttk.Frame(row)
        line.pack(fill="x")
        val = ttk.Label(line, width=7, anchor="e")

        def on(v):
            x = float(v)
            x = round(x / step) * step
            if odd:
                x = int(x) // 2 * 2 + 1
            var.set(x)
            val.config(text=fmt.format(x))

        sc = ttk.Scale(line, from_=lo, to=hi, orient="horizontal", command=on)
        sc.set(var.get())
        sc.pack(side="left", fill="x", expand=True)
        val.pack(side="left")
        on(var.get())
        return sc

    def _radios(self, parent, var, items):
        for key, text in items.items():
            ttk.Radiobutton(parent, text=text, variable=var, value=key).pack(anchor="w", pady=1)

    def _hint(self, parent, text):
        ttk.Label(parent, text=text, style="Hint.TLabel", wraplength=320, justify="left").pack(anchor="w", pady=4)

    # ------------------------------------------------------------ вкладки --
    def _tab_global(self):
        f = ttk.Frame(self.nb, padding=8)
        self.nb.add(f, text="Глобальный порог")
        g = ttk.LabelFrame(f, text="Метод выбора порога", padding=6)
        g.pack(fill="x")
        self.g_method = tk.StringVar(value="otsu")
        self._radios(g, self.g_method, {"otsu": "Оцу (макс. межклассовой дисперсии)",
                                       "iterative": "Итеративный (Ридлер-Калвард)"})
        m = ttk.LabelFrame(f, text="Что делать с пикселями (без бинаризации)", padding=6)
        m.pack(fill="x", pady=6)
        self.g_mode = tk.StringVar(value="to_zero")
        self._radios(m, self.g_mode, th.MODES)
        ttk.Button(f, text="Применить", command=self.apply_global).pack(fill="x", pady=4)
        ttk.Button(f, text="Сравнить оба метода (T на гистограмме)", command=self.compare_global).pack(fill="x")
        self.g_info = ttk.Label(f, text="Порог: —", font=("TkDefaultFont", 10, "bold"))
        self.g_info.pack(anchor="w", pady=6)
        self._hint(f, "Порог T один на всё изображение. Хорошо работает при двух выраженных пиках "
                      "гистограммы и ровном освещении.")

    def _tab_adaptive(self):
        f = ttk.Frame(self.nb, padding=8)
        self.nb.add(f, text="Адаптивный порог")
        g = ttk.LabelFrame(f, text="Локальный порог T(x, y) в окне (через SAT)", padding=6)
        g.pack(fill="x")
        self.a_method = tk.StringVar(value="mean")
        self._radios(g, self.a_method, th.ADAPTIVE_METHODS)
        self.a_win = tk.DoubleVar(value=31)
        self._slider(f, "Размер окна (нечётный), пикс.", self.a_win, 3, 301, 2, odd=True)
        self.a_c = tk.DoubleVar(value=5)
        self._slider(f, "C для «среднее − C»", self.a_c, -30, 60, 1)
        self.a_p = tk.DoubleVar(value=15)
        self._slider(f, "p, % для Брэдли-Рот", self.a_p, 0, 50, 1)
        self.a_k = tk.DoubleVar(value=0.3)
        self._slider(f, "k для Саувола", self.a_k, 0.0, 1.0, 0.05, fmt="{:.2f}")
        e = ttk.LabelFrame(f, text="Края изображения", padding=6)
        e.pack(fill="x", pady=4)
        self.a_edge = tk.StringVar(value="reflect")
        self._radios(e, self.a_edge, {"clamp": "Clamp (дублирование границы)",
                                      "reflect": "Reflect (зеркальное отражение)"})
        m = ttk.LabelFrame(f, text="Режим вывода (без бинаризации)", padding=6)
        m.pack(fill="x", pady=4)
        self.a_mode = tk.StringVar(value="to_zero")
        modes = dict(th.MODES)
        modes.update(th.ADAPTIVE_EXTRA_MODES)
        self._radios(m, self.a_mode, modes)
        self.a_gain = tk.DoubleVar(value=2.0)
        self._slider(f, "Усиление g (для режима «разность»)", self.a_gain, 0.5, 8, 0.5, fmt="{:.1f}")
        ttk.Button(f, text="Применить", command=self.apply_adaptive).pack(fill="x", pady=4)

    def _tab_point(self):
        f = ttk.Frame(self.nb, padding=8)
        self.nb.add(f, text="Поэлементные")
        ttk.Label(f, text="Операция").pack(anchor="w")
        self.p_op = ttk.Combobox(f, state="readonly", values=[t for t, _ in self.POINT_OPS])
        self.p_op.current(0)
        self.p_op.pack(fill="x", pady=3)
        self.p_c = tk.DoubleVar(value=40)
        self._slider(f, "c (для сложения)", self.p_c, -255, 255, 1)
        self.p_k = tk.DoubleVar(value=1.5)
        self._slider(f, "k (для умножения)", self.p_k, 0.1, 5, 0.05, fmt="{:.2f}")
        self.p_logc = tk.DoubleVar(value=1.0)
        self._slider(f, "c (для логарифма)", self.p_logc, 0.2, 2.0, 0.05, fmt="{:.2f}")
        self.p_g = tk.DoubleVar(value=0.6)
        self._slider(f, "g (гамма)", self.p_g, 0.1, 4.0, 0.05, fmt="{:.2f}")
        ttk.Button(f, text="Загрузить второе изображение B...", command=self.open_second).pack(fill="x", pady=4)
        self.p_second = ttk.Label(f, text="B не загружено", style="Hint.TLabel")
        self.p_second.pack(anchor="w")
        ttk.Button(f, text="Применить", command=self.apply_point).pack(fill="x", pady=8)
        self._hint(f, "Операции над одним изображением выполняются через таблицу замены (LUT). "
                      "Если B другого размера, оно масштабируется методом ближайшего соседа.")

    def _tab_contrast(self):
        f = ttk.Frame(self.nb, padding=8)
        self.nb.add(f, text="Лин. контрастирование")
        g = ttk.LabelFrame(f, text="Режим", padding=6)
        g.pack(fill="x")
        self.c_mode = tk.StringVar(value="auto")
        self._radios(g, self.c_mode, {"auto": "Авто: [min; max] → [0; 255]",
                                      "pct": "По процентилям",
                                      "manual": "Вручную: [a; b] → [c; d]"})
        self.c_lo_pct = tk.DoubleVar(value=1.0)
        self._slider(f, "Нижний процентиль, %", self.c_lo_pct, 0, 20, 0.5, fmt="{:.1f}")
        self.c_hi_pct = tk.DoubleVar(value=99.0)
        self._slider(f, "Верхний процентиль, %", self.c_hi_pct, 80, 100, 0.5, fmt="{:.1f}")
        self.c_a = tk.DoubleVar(value=0)
        self._slider(f, "a (вход, нижняя граница)", self.c_a, 0, 254, 1)
        self.c_b = tk.DoubleVar(value=255)
        self._slider(f, "b (вход, верхняя граница)", self.c_b, 1, 255, 1)
        self.c_c = tk.DoubleVar(value=0)
        self._slider(f, "c (выход, нижняя граница)", self.c_c, 0, 254, 1)
        self.c_d = tk.DoubleVar(value=255)
        self._slider(f, "d (выход, верхняя граница)", self.c_d, 1, 255, 1)
        ttk.Button(f, text="Применить", command=self.apply_contrast).pack(fill="x", pady=8)
        self.c_info = ttk.Label(f, text="Границы: —", font=("TkDefaultFont", 10, "bold"))
        self.c_info.pack(anchor="w")

    # ---------------------------------------------------------- файлы ------
    def open_image(self):
        p = filedialog.askopenfilename(title="Изображение", filetypes=[
            ("Изображения", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff *.gif *.pcx"), ("Все файлы", "*.*")])
        if not p:
            return
        try:
            arr, note = load_gray(p)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Ошибка", f"Не удалось открыть файл:\n{e}")
            return
        self.path = p
        self.original = arr
        self.source = arr
        self.result = None
        self.view_res.set(None)
        self.hist_res.set(None)
        self.st_res.config(text="")
        self.lbl_src.config(text=f"Исходное: {os.path.basename(p)} ({arr.shape[1]}×{arr.shape[0]})")
        self.lbl_res.config(text="Результат")
        self.status.config(text=note)
        self._show_source()

    def open_second(self):
        p = filedialog.askopenfilename(title="Второе изображение B")
        if not p:
            return
        try:
            self.second, _ = load_gray(p)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Ошибка", str(e))
            return
        self.p_second.config(text=f"B: {os.path.basename(p)} ({self.second.shape[1]}×{self.second.shape[0]})")

    def save_result(self):
        if self.result is None:
            messagebox.showinfo("Нет результата", "Сначала примените какой-либо метод.")
            return
        p = filedialog.asksaveasfilename(defaultextension=".png", filetypes=[("PNG", "*.png"), ("BMP", "*.bmp")])
        if p:
            save_gray(p, self.result)

    def result_to_source(self):
        if self.result is None:
            return
        self.source = self.result
        self.result = None
        self.view_res.set(None)
        self.hist_res.set(None)
        self.st_res.config(text="")
        self.lbl_src.config(text="Исходное: результат предыдущей операции")
        self._show_source()

    def reset(self):
        if self.original is None:
            return
        self.source = self.original
        self.result = None
        self.view_res.set(None)
        self.hist_res.set(None)
        self.st_res.config(text="")
        self._show_source()

    def _toggle_log(self):
        self.hist_src.log = self.hist_res.log = self.log_var.get()
        self.hist_src.redraw()
        self.hist_res.redraw()

    # ----------------------------------------------------- отображение -----
    def _fmt_stats(self, s):
        return (f"среднее {s['mean']:.1f}   σ {s['std']:.1f}   "
                f"min {s['min']}   max {s['max']}   размах {s['max'] - s['min']}")

    def _show_source(self, marks=()):
        self.view_src.set(self.source)
        self.src_hist = histogram(self.source)
        self.hist_src.set(self.src_hist, marks)
        self.st_src.config(text=self._fmt_stats(stats(self.source, self.src_hist)))

    def _show_result(self, out, title, marks=()):
        self.result = out
        self.view_res.set(out)
        h = histogram(out)
        self.hist_res.set(h, marks)
        self.st_res.config(text=self._fmt_stats(stats(out, h)))
        self.lbl_res.config(text=f"Результат: {title}")

    # --------------------------------------------- фоновая обработка -------
    def _run(self, work, done):
        if self.source is None:
            messagebox.showinfo("Нет изображения", "Сначала откройте изображение.")
            return
        if self.busy:
            return
        self.busy = True
        self.progress.start(12)
        self.status.config(text="Обработка...")

        def target():
            t0 = time.perf_counter()
            try:
                res = work()
                self.q.put(("ok", res, time.perf_counter() - t0, done))
            except Exception as e:  # noqa: BLE001
                self.q.put(("err", e, 0, None))

        threading.Thread(target=target, daemon=True).start()

    def _poll(self):
        try:
            while True:
                kind, res, dt, done = self.q.get_nowait()
                self.busy = False
                self.progress.stop()
                if kind == "ok":
                    done(res)
                    self.status.config(text=f"Готово за {dt * 1000:.0f} мс (потоков: {WORKERS})")
                else:
                    self.status.config(text="Ошибка")
                    messagebox.showerror("Ошибка обработки", str(res))
        except queue.Empty:
            pass
        self.after(60, self._poll)

    # ------------------------------------------------------ применение -----
    def apply_global(self):
        src, method, mode = self.source, self.g_method.get(), self.g_mode.get()
        if src is None:
            return self._run(None, None)

        def work():
            return th.global_threshold(src, histogram(src), method, mode)

        def done(r):
            out, t, info = r
            name = "Оцу" if method == "otsu" else "Итеративный"
            extra = "" if method == "otsu" else f", итераций: {info['iterations']}"
            self.g_info.config(text=f"Порог T = {t} ({name}{extra})")
            self.hist_src.set(self.src_hist, [(t, "#d62728")])
            self._show_result(out, f"глобальный, {name}, T={t}", [(t, "#1f77b4")])

        self._run(work, done)

    def compare_global(self):
        src = self.source
        if src is None:
            return self._run(None, None)

        def work():
            h = histogram(src)
            return th.otsu(h)[0], th.iterative(h)[0]

        def done(r):
            t1, t2 = r
            self.g_info.config(text=f"Оцу: T = {t1};  итеративный: T = {t2}")
            self.hist_src.set(self.src_hist, [(t1, "#d62728"), (t2, "#2ca02c")])

        self._run(work, done)

    def apply_adaptive(self):
        src = self.source
        method, edge, mode = self.a_method.get(), self.a_edge.get(), self.a_mode.get()
        win = int(self.a_win.get())
        param = {"mean": self.a_c.get(), "bradley": self.a_p.get(), "sauvola": self.a_k.get()}[method]
        gain = self.a_gain.get()
        if src is None:
            return self._run(None, None)
        win = min(win, (min(src.shape) - 1) // 2 * 2 + 1)

        def work():
            return th.adaptive_threshold(src, method, win, param, edge, mode, gain)

        def done(out):
            self._show_result(out, f"адаптивный ({method}), окно {win}, {edge}")

        self._run(work, done)

    def apply_point(self):
        src = self.source
        op = dict(self.POINT_OPS)[self.p_op.get()]
        if src is None:
            return self._run(None, None)
        if op.startswith("two:") and self.second is None:
            messagebox.showinfo("Нужно второе изображение", "Загрузите изображение B.")
            return
        c, k, lc, g = self.p_c.get(), self.p_k.get(), self.p_logc.get(), self.p_g.get()
        second = self.second

        def work():
            if op == "add":
                return po.apply_lut(src, po.lut_add(c))
            if op == "mul":
                return po.apply_lut(src, po.lut_mul(k))
            if op == "neg":
                return po.apply_lut(src, po.lut_negative())
            if op == "log":
                return po.apply_lut(src, po.lut_log(lc))
            if op == "gamma":
                return po.apply_lut(src, po.lut_gamma(g))
            b = resize_nearest(second, src.shape[0], src.shape[1])
            return po.two_image_op(src, b, op.split(":")[1])

        self._run(work, lambda out: self._show_result(out, self.p_op.get()))

    def apply_contrast(self):
        src = self.source
        mode = self.c_mode.get()
        if src is None:
            return self._run(None, None)
        lo_p, hi_p = self.c_lo_pct.get(), self.c_hi_pct.get()
        a, b, c, d = (int(v.get()) for v in (self.c_a, self.c_b, self.c_c, self.c_d))

        def work():
            h = histogram(src)
            if mode == "auto":
                out, rng = po.linear_contrast_auto(src, h)
            elif mode == "pct":
                out, rng = po.linear_contrast_percentile(src, h, lo_p, hi_p)
            else:
                out, rng = po.linear_contrast_manual(src, a, b, c, d), (a, b)
            return out, rng

        def done(r):
            out, rng = r
            self.c_info.config(text=f"Входной диапазон: [{rng[0]}; {rng[1]}] → "
                                    f"[{c if mode == 'manual' else 0}; {d if mode == 'manual' else 255}]")
            self.hist_src.set(self.src_hist, [(rng[0], "#d62728"), (rng[1], "#d62728")])
            self._show_result(out, {"auto": "лин. контраст (авто)", "pct": "лин. контраст (процентили)",
                                    "manual": "лин. контраст (ручной)"}[mode])

        self._run(work, done)
