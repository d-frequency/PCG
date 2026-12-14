# -*- coding: utf-8 -*-
"""
Главное окно приложения (CustomTkinter): вкладки «Растр», «Бенчмарк» и «Справка».

Слой представления ничего не вычисляет сам: он собирает параметры из полей,
вызывает RasterEngine, который заполняет VirtualGrid, и просит GridPainter
нарисовать получившуюся матрицу.
"""
import csv
import math
import queue
import random
import threading
import time
import traceback
from tkinter import filedialog, messagebox
from typing import Dict, List, Optional, Tuple

import customtkinter as ctk

import benchmark as bench
import explain
import raster_engine as eng
import selftest
from charts import ChartCanvas
from grid_painter import GridPainter
from virtual_grid import VirtualGrid

ALGS = [
    ("step", "Пошаговый алгоритм"),
    ("dda", "ЦДА"),
    ("bresenham", "Брезенхем — отрезок"),
    ("wu", "Ву — сглаженный отрезок"),
    ("circle", "Брезенхем — окружность"),
    ("conic", "Кастл–Питвей — коника"),
]
ALG_NAME = dict(ALGS)
ALG_KEY = {v: k for k, v in ALGS}
LINE_KEYS = ("step", "dda", "bresenham", "wu")
COMPARE_TITLES = [ALG_NAME[k] for k in ("step", "dda", "bresenham")]

DEFAULT_W, DEFAULT_H = 81, 61

# параметры «примеров из отчёта»
REPORT_EXAMPLE = {
    "step": (-3, -2, 6, 4),
    "dda": (-3, -2, 6, 4),
    "bresenham": (-3, -2, 6, 4),
    "wu": (1, 1, 9, 4),
    "circle": (0, 0, 8),
    "conic": (0, 0, 6, 4),
}

HELP_TEXT = """\
КАК ЦЕЛОЧИСЛЕННЫЕ КООРДИНАТЫ ПРИВЯЗАНЫ К ДИСКРЕТНОЙ СЕТКЕ
  • Виртуальный растр — двумерный массив чисел (VirtualGrid). Ячейка массива = один пиксель.
  • Пиксель (x; y) — квадрат со стороной 1 с ЦЕНТРОМ в целой точке (x; y): x ∈ [x−½; x+½], y ∈ [y−½; y+½].
  • Линии сетки проходят по ГРАНИЦАМ пикселей (при полуцелых значениях), оси X и Y — через ЦЕНТРЫ
    пикселей x = 0 и y = 0, подписи делений — целые числа у центров пикселей.
  • Ось Y направлена вверх (как в математике). Индекс в массиве: i = (y − y_min)·ширина + (x − x_min).
  • Идеальная прямая проходит через центры начального и конечного пикселей; алгоритм на каждом шаге
    выбирает пиксель, центр которого ближе к идеальной линии.
  • Ву: вещественная ведомая координата лежит между центрами двух соседних пикселей; интенсивности
    этих пикселей равны 1−f и f, где f — расстояние до центра нижнего (дробная часть координаты).

УПРАВЛЕНИЕ
  • Выберите алгоритм, введите параметры, нажмите «Построить» (или Enter в поле ввода).
  • Колесо мыши — масштаб относительно курсора, перетаскивание — сдвиг, двойной щелчок — вписать растр.
  • Наведите курсор на пиксель — внизу появятся его координаты, границы и значение в массиве.
  • «Пример из отчёта» подставляет параметры из сопроводительных вычислений; таблица шагов — внизу.
  • «Сравнить» накладывает оранжевые рамки — результат второго алгоритма; различия подсчитываются.
  • «Веер / солнце» рисует лучи по всем 8 октантам (по 4 луча в каждом) и концентрические окружности.

АЛГОРИТМЫ
  • Пошаговый: y = k·x + b (или x = k'·y + b'), округление на каждом шаге.
  • ЦДА: приращения xinc = dx/L, yinc = dy/L, L = max(|dx|, |dy|); вещественное накопление.
  • Брезенхем (отрезок): целочисленный параметр ошибки, обобщён на все 8 октантов перестановкой осей.
  • Брезенхем (окружность): метод средней точки, один октант + 8-кратная симметрия.
  • Ву: сглаживание, дробная часть координаты задаёт яркость двух соседних пикселей.
  • Кастл–Питвей: целочисленная трассировка конического сечения F(x, y) = 0 (эллипс, парабола,
    гипербола, общий вид с A…F) с выбором пикселя по знаку F в середине между двух кандидатов.

БЕНЧМАРК
  • «Веер» из 100 000 случайных отрезков (все 8 октантов) и 50 000 окружностей разных радиусов.
  • Измеряется только время генерации виртуального растра (perf_counter, без интерфейса).
  • Графики: время от количества примитивов, время от длины/радиуса, чистая арифметика шага.
  • На время замера не двигайте окно и не запускайте тяжёлые программы — это влияет на результат.

СБОРКА В EXE
  pip install customtkinter pyinstaller
  pyinstaller --noconfirm --onefile --windowed --collect-all customtkinter --name Raster_Lab4 main.py
"""


class App(ctk.CTk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Лабораторная работа 4 — базовые растровые алгоритмы")
        self.geometry("1340x860")
        self.minsize(1080, 700)
        self.theme = "light"

        self.f_head = ctk.CTkFont(size=14, weight="bold")
        self.f_mono = ctk.CTkFont(family="Consolas", size=12)
        self.f_small = ctk.CTkFont(size=12)

        self.vgrid = VirtualGrid(DEFAULT_W, DEFAULT_H)
        self.vgrid2 = VirtualGrid(DEFAULT_W, DEFAULT_H)
        self.entries: Dict[str, ctk.CTkEntry] = {}
        self.alg_key = "bresenham"
        self.report_exception_hook()

        self.tabs = ctk.CTkTabview(self)
        self.tabs.pack(fill="both", expand=True, padx=8, pady=8)
        self.tab_raster = self.tabs.add("Растр")
        self.tab_bench = self.tabs.add("Бенчмарк")
        self.tab_help = self.tabs.add("Справка и самопроверка")

        self._build_raster_tab()
        self._build_bench_tab()
        self._build_help_tab()
        self._on_alg_change(ALG_NAME["bresenham"])
        self.after(300, self.on_example)

    # ------------------------------------------------------------------
    def report_exception_hook(self) -> None:
        """Ошибки в обработчиках показываем окном (в exe без консоли их иначе не видно)."""
        def handler(exc, val, tb):
            msg = "".join(traceback.format_exception(exc, val, tb))
            try:
                messagebox.showerror("Ошибка", msg[-1500:])
            except Exception:
                print(msg)
        self.report_callback_exception = handler

    # ============================ ВКЛАДКА «РАСТР» =======================
    def _build_raster_tab(self) -> None:
        t = self.tab_raster
        t.grid_columnconfigure(0, weight=0)
        t.grid_columnconfigure(1, weight=1)
        t.grid_rowconfigure(0, weight=1)

        left = ctk.CTkScrollableFrame(t, width=330)
        left.grid(row=0, column=0, sticky="ns", padx=(0, 8))
        self.left = left

        ctk.CTkLabel(left, text="Алгоритм", font=self.f_head, anchor="w").pack(fill="x", pady=(2, 2))
        self.opt_alg = ctk.CTkOptionMenu(left, values=[v for _, v in ALGS], command=self._on_alg_change)
        self.opt_alg.pack(fill="x")
        self.opt_alg.set(ALG_NAME["bresenham"])

        self.param_box = ctk.CTkFrame(left)
        self.param_box.pack(fill="x", pady=(8, 0))
        self._build_line_params()
        self._build_circle_params()
        self._build_conic_params()

        row = ctk.CTkFrame(left, fg_color="transparent")
        row.pack(fill="x", pady=(10, 0))
        ctk.CTkButton(row, text="Построить", command=self.on_draw, width=150, height=34).pack(side="left", padx=(0, 6))
        ctk.CTkButton(row, text="Очистить", command=self.on_clear, width=90, height=34,
                      fg_color="gray50", hover_color="gray35").pack(side="left")

        row = ctk.CTkFrame(left, fg_color="transparent")
        row.pack(fill="x", pady=(6, 0))
        ctk.CTkButton(row, text="Пример из отчёта", command=self.on_example, width=150).pack(side="left", padx=(0, 6))
        ctk.CTkButton(row, text="Случайный", command=self.on_random, width=90).pack(side="left")
        ctk.CTkButton(left, text="Веер / солнце (все 8 октантов)", command=self.on_fan).pack(fill="x", pady=(6, 0))

        ctk.CTkLabel(left, text="Сравнение отрезков", font=self.f_head, anchor="w").pack(fill="x", pady=(14, 2))
        self.sw_compare = ctk.CTkSwitch(left, text="Сравнить с алгоритмом:", command=self.on_draw)
        self.sw_compare.pack(anchor="w")
        self.opt_compare = ctk.CTkOptionMenu(left, values=COMPARE_TITLES, command=lambda v: self.on_draw())
        self.opt_compare.pack(fill="x", pady=(4, 0))
        self.opt_compare.set(ALG_NAME["dda"])

        ctk.CTkLabel(left, text="Вид", font=self.f_head, anchor="w").pack(fill="x", pady=(14, 2))
        self.sw_grid = ctk.CTkSwitch(left, text="Линии сетки", command=self._apply_view)
        self.sw_axes = ctk.CTkSwitch(left, text="Оси координат", command=self._apply_view)
        self.sw_labels = ctk.CTkSwitch(left, text="Подписи делений", command=self._apply_view)
        self.sw_centers = ctk.CTkSwitch(left, text="Центры пикселей (точки)", command=self._apply_view)
        self.sw_hint = ctk.CTkSwitch(left, text="Пояснение привязки координат", command=self._apply_view)
        for sw in (self.sw_grid, self.sw_axes, self.sw_labels, self.sw_centers, self.sw_hint):
            sw.select()
            sw.pack(anchor="w", pady=1)

        ctk.CTkLabel(left, text="Масштаб (экранных точек на пиксель)", anchor="w").pack(fill="x", pady=(8, 0))
        self.sld_zoom = ctk.CTkSlider(left, from_=2, to=60, number_of_steps=58, command=self._on_zoom_slider)
        self.sld_zoom.pack(fill="x")
        self.sld_zoom.set(12)
        ctk.CTkButton(left, text="Вписать растр в окно", command=lambda: self.painter.fit(), width=200).pack(anchor="w", pady=(4, 0))

        ctk.CTkLabel(left, text="Размер виртуального растра", font=self.f_head, anchor="w").pack(fill="x", pady=(14, 2))
        row = ctk.CTkFrame(left, fg_color="transparent")
        row.pack(fill="x")
        ctk.CTkLabel(row, text="ширина").pack(side="left")
        self.ent_w = ctk.CTkEntry(row, width=60)
        self.ent_w.pack(side="left", padx=4)
        ctk.CTkLabel(row, text="высота").pack(side="left")
        self.ent_h = ctk.CTkEntry(row, width=60)
        self.ent_h.pack(side="left", padx=4)
        self.ent_w.insert(0, str(DEFAULT_W))
        self.ent_h.insert(0, str(DEFAULT_H))
        ctk.CTkButton(left, text="Применить размер", command=self.on_resize, width=200).pack(anchor="w", pady=(4, 0))

        ctk.CTkLabel(left, text="Оформление и экспорт", font=self.f_head, anchor="w").pack(fill="x", pady=(14, 2))
        self.seg_theme = ctk.CTkSegmentedButton(left, values=["Светлая", "Тёмная"], command=self._on_theme)
        self.seg_theme.pack(fill="x")
        self.seg_theme.set("Светлая")
        row = ctk.CTkFrame(left, fg_color="transparent")
        row.pack(fill="x", pady=(6, 0))
        ctk.CTkButton(row, text="Сохранить PNG", command=self.on_save_png, width=130).pack(side="left", padx=(0, 6))
        ctk.CTkButton(row, text="Пиксели в CSV", command=self.on_save_csv, width=130).pack(side="left")

        # ---- правая часть: растр, строка состояния, расчёты ----
        right = ctk.CTkFrame(t, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(0, weight=3)
        right.grid_rowconfigure(3, weight=2)

        self.painter = GridPainter(right, self.vgrid, theme=self.theme)
        self.painter.grid(row=0, column=0, sticky="nsew")
        self.painter.on_hover = self._on_hover
        self.painter.on_zoom = self._on_painter_zoom

        self.lbl_hover = ctk.CTkLabel(right, text="Наведите курсор на растр", anchor="w", font=self.f_small)
        self.lbl_hover.grid(row=1, column=0, sticky="ew", padx=4, pady=(4, 0))
        self.lbl_status = ctk.CTkLabel(right, text="", anchor="w", justify="left", font=self.f_small)
        self.lbl_status.grid(row=2, column=0, sticky="ew", padx=4)

        self.txt_calc = ctk.CTkTextbox(right, wrap="none", font=self.f_mono, height=230)
        self.txt_calc.grid(row=3, column=0, sticky="nsew", pady=(4, 0))
        self.txt_calc.configure(state="disabled")

    # ---- панели параметров ------------------------------------------------
    def _entry_grid(self, parent, group: str, fields: List[Tuple[str, str, str]], cols: int = 2) -> None:
        f = ctk.CTkFrame(parent, fg_color="transparent")
        f.pack(fill="x")
        for i, (key, label, default) in enumerate(fields):
            r, c = divmod(i, cols)
            ctk.CTkLabel(f, text=label, width=64, anchor="e").grid(row=r, column=2 * c, padx=(4, 2), pady=3)
            e = ctk.CTkEntry(f, width=70)
            e.grid(row=r, column=2 * c + 1, padx=(0, 6), pady=3)
            e.insert(0, default)
            e.bind("<Return>", lambda ev: self.on_draw())
            self.entries[f"{group}.{key}"] = e

    def _build_line_params(self) -> None:
        self.fr_line = ctk.CTkFrame(self.param_box, fg_color="transparent")
        ctk.CTkLabel(self.fr_line, text="Отрезок A → B (для Ву допустимы дробные)", anchor="w").pack(fill="x", padx=4, pady=(4, 0))
        self._entry_grid(self.fr_line, "line", [("x0", "A.x", "-3"), ("y0", "A.y", "-2"), ("x1", "B.x", "6"), ("y1", "B.y", "4")])

    def _build_circle_params(self) -> None:
        self.fr_circle = ctk.CTkFrame(self.param_box, fg_color="transparent")
        ctk.CTkLabel(self.fr_circle, text="Окружность", anchor="w").pack(fill="x", padx=4, pady=(4, 0))
        self._entry_grid(self.fr_circle, "circle", [("cx", "центр x", "0"), ("cy", "центр y", "0"), ("r", "радиус", "8")])

    def _build_conic_params(self) -> None:
        self.fr_conic = ctk.CTkFrame(self.param_box, fg_color="transparent")
        ctk.CTkLabel(self.fr_conic, text="Коническое сечение (целые параметры)", anchor="w").pack(fill="x", padx=4, pady=(4, 0))
        self.opt_conic = ctk.CTkOptionMenu(self.fr_conic, values=["Эллипс / дуга", "Парабола", "Гипербола", "Общее уравнение"],
                                           command=self._on_conic_type)
        self.opt_conic.pack(fill="x", padx=4, pady=4)
        self.opt_orient = ctk.CTkOptionMenu(self.fr_conic, values=["Против часовой", "По часовой"])
        self.opt_orient.pack(fill="x", padx=4, pady=(0, 4))
        self.conic_sub = ctk.CTkFrame(self.fr_conic, fg_color="transparent")
        self.conic_sub.pack(fill="x")
        self.sub_frames: Dict[str, ctk.CTkFrame] = {}

        def sub(name: str) -> ctk.CTkFrame:
            fr = ctk.CTkFrame(self.conic_sub, fg_color="transparent")
            self.sub_frames[name] = fr
            return fr

        fr = sub("Эллипс / дуга")
        ctk.CTkLabel(fr, text="(x−cx)²/a² + (y−cy)²/b² = 1;  дуга — по параметру t:\nx = cx + a·cos t, y = cy + b·sin t. Пусто = полный эллипс",
                     anchor="w", justify="left", wraplength=290).pack(fill="x", padx=4)
        self._entry_grid(fr, "ell", [("cx", "cx", "0"), ("cy", "cy", "0"), ("a", "a", "6"), ("b", "b", "4"),
                                     ("t1", "t₁, °", ""), ("t2", "t₂, °", "")])
        fr = sub("Парабола")
        self.opt_par_axis = ctk.CTkOptionMenu(fr, values=["Ось вертикальна: (x−vx)² = 2p(y−vy)", "Ось горизонтальна: (y−vy)² = 2p(x−vx)"])
        self.opt_par_axis.pack(fill="x", padx=4, pady=4)
        self._entry_grid(fr, "par", [("vx", "vx", "0"), ("vy", "vy", "-20"), ("p", "p", "10")])
        fr = sub("Гипербола")
        self.opt_hyp_axis = ctk.CTkOptionMenu(fr, values=["Ветви слева и справа", "Ветви сверху и снизу"])
        self.opt_hyp_axis.pack(fill="x", padx=4, pady=4)
        self._entry_grid(fr, "hyp", [("cx", "cx", "0"), ("cy", "cy", "0"), ("a", "a", "6"), ("b", "b", "5")])
        fr = sub("Общее уравнение")
        ctk.CTkLabel(fr, text="A·x² + B·xy + C·y² + D·x + E·y + F = 0;\nстартовая точка — вблизи кривой", anchor="w",
                     justify="left").pack(fill="x", padx=4)
        self._entry_grid(fr, "gen", [("A", "A", "1"), ("B", "B", "1"), ("C", "C", "1"), ("D", "D", "0"),
                                     ("E", "E", "0"), ("F", "F", "-400"), ("sx", "старт x", "16"), ("sy", "старт y", "0")])
        self._on_conic_type("Эллипс / дуга")

    def _on_conic_type(self, value: str) -> None:
        for name, fr in self.sub_frames.items():
            fr.pack_forget()
        self.sub_frames[value].pack(fill="x")

    def _on_alg_change(self, value: str) -> None:
        self.alg_key = ALG_KEY[value]
        for fr in (self.fr_line, self.fr_circle, self.fr_conic):
            fr.pack_forget()
        if self.alg_key in LINE_KEYS:
            self.fr_line.pack(fill="x")
        elif self.alg_key == "circle":
            self.fr_circle.pack(fill="x")
        else:
            self.fr_conic.pack(fill="x")
        ex = REPORT_EXAMPLE.get(self.alg_key)
        self.on_draw_if_ready()

    def on_draw_if_ready(self) -> None:
        if hasattr(self, "painter"):
            self.on_draw()

    # ---- разбор полей -----------------------------------------------------
    def _num(self, key: str, label: str, integer: bool = True, allow_empty: bool = False):
        raw = self.entries[key].get().strip().replace("−", "-").replace(",", ".")
        if raw == "":
            if allow_empty:
                return None
            raise ValueError(f"Поле «{label}» пустое")
        try:
            v = float(raw)
        except ValueError:
            raise ValueError(f"Поле «{label}»: «{raw}» — не число")
        if integer:
            if not v.is_integer():
                raise ValueError(f"Поле «{label}»: для этого алгоритма нужно целое число (введено {raw}); "
                                 f"дробные координаты поддерживает алгоритм Ву")
            return int(v)
        return v

    def _orient(self) -> int:
        return 1 if self.opt_orient.get() == "Против часовой" else -1

    # ---- действия ---------------------------------------------------------
    def _set_status(self, text: str, error: bool = False) -> None:
        self.lbl_status.configure(text=text, text_color=("#c92a2a" if error else ("gray10", "gray90")))

    def _set_calc(self, text: str) -> None:
        self.txt_calc.configure(state="normal")
        self.txt_calc.delete("0.0", "end")
        self.txt_calc.insert("0.0", text)
        self.txt_calc.configure(state="disabled")

    def on_clear(self) -> None:
        self.vgrid.clear()
        self.vgrid2.clear()
        self.painter.markers = []
        self.painter.overlay = None
        self.painter.request_redraw()
        self._set_calc("")
        self._set_status("Растр очищен.")

    def on_draw(self) -> None:
        self.vgrid.clear()
        self.vgrid2.clear()
        self.painter.overlay = None
        self.painter.markers = []
        key = self.alg_key
        try:
            if key in LINE_KEYS:
                self._draw_line(key)
            elif key == "circle":
                self._draw_circle()
            else:
                self._draw_conic()
        except ValueError as ex:
            self._set_status(str(ex), error=True)
            self.painter.request_redraw()
            return
        self.painter.request_redraw()

    def _draw_line(self, key: str) -> None:
        integer = key != "wu"
        x0 = self._num("line.x0", "A.x", integer)
        y0 = self._num("line.y0", "A.y", integer)
        x1 = self._num("line.x1", "B.x", integer)
        y1 = self._num("line.y1", "B.y", integer)
        fn = eng.LINE_ALGORITHMS[key]
        fn(self.vgrid, x0, y0, x1, y1)
        if integer:
            text, _ = {"step": explain.explain_step, "dda": explain.explain_dda,
                       "bresenham": explain.explain_bresenham_line}[key](x0, y0, x1, y1)
            marks = [(x0, y0, "A"), (x1, y1, "B")]
        else:
            text, _ = explain.explain_wu(x0, y0, x1, y1)
            marks = [(round(x0), round(y0), "A"), (round(x1), round(y1), "B")]
        self.painter.markers = marks
        outside = [m for m in marks if not self.vgrid.in_bounds(m[0], m[1])]
        mcs = bench.measure_single(fn, (x0, y0, x1, y1))
        msg = (f"{ALG_NAME[key]}: пикселей в растре — {self.vgrid.count_filled()}; "
               f"время одного вызова (пустой приёмник) — {mcs:.1f} мкс.")
        if outside:
            msg += "  Внимание: конец отрезка вне растра — результат обрезан; увеличьте размер растра."
        # режим сравнения
        if self.sw_compare.get() and key != "wu":
            other = ALG_KEY[self.opt_compare.get()]
            if other == key:
                msg += "  (Сравнение: выберите другой алгоритм.)"
            else:
                eng.LINE_ALGORITHMS[other](self.vgrid2, x0, y0, x1, y1)
                a, b = self.vgrid.filled_set(), self.vgrid2.filled_set()
                self.painter.overlay = self.vgrid2
                msg += (f"  Сравнение с «{ALG_NAME[other]}» (оранжевые рамки): совпало {len(a & b)}, "
                        f"только основной — {len(a - b)}, только второй — {len(b - a)}.")
        elif self.sw_compare.get() and key == "wu":
            msg += "  (Сравнение недоступно для Ву: у него градации яркости.)"
        self._set_status(msg)
        self._set_calc(text)

    def _draw_circle(self) -> None:
        cx = self._num("circle.cx", "центр x")
        cy = self._num("circle.cy", "центр y")
        r = self._num("circle.r", "радиус")
        if r < 0:
            raise ValueError("Радиус не может быть отрицательным")
        eng.bresenham_circle(self.vgrid, cx, cy, r)
        text, _ = explain.explain_circle(cx, cy, r)
        self.painter.markers = [(cx, cy, "O")]
        mcs = bench.measure_single(eng.bresenham_circle, (cx, cy, r))
        msg = f"Окружность: пикселей в растре — {self.vgrid.count_filled()}; время одного вызова — {mcs:.1f} мкс."
        if not (self.vgrid.in_bounds(cx - r, cy) and self.vgrid.in_bounds(cx + r, cy)
                and self.vgrid.in_bounds(cx, cy - r) and self.vgrid.in_bounds(cx, cy + r)):
            msg += "  Внимание: окружность частично вне растра — результат обрезан."
        self._set_status(msg)
        self._set_calc(text)

    def _conic_spec(self):
        """Возвращает (коэффициенты, список затравок, маркеры, подпись) по выбранному типу коники."""
        g = self.vgrid
        typ = self.opt_conic.get()
        orient = self._orient()
        ext = (g.x_min, g.y_min, g.x_max, g.y_max)
        if typ == "Эллипс / дуга":
            cx, cy = self._num("ell.cx", "cx"), self._num("ell.cy", "cy")
            a, b = self._num("ell.a", "a"), self._num("ell.b", "b")
            if a < 1 or b < 1:
                raise ValueError("Полуоси a и b должны быть положительными целыми")
            c = eng.ellipse_coeffs(cx, cy, a, b)
            t1 = self._num("ell.t1", "t₁", integer=False, allow_empty=True)
            t2 = self._num("ell.t2", "t₂", integer=False, allow_empty=True)
            limit = 8 * (a + b) + 200
            if t1 is None and t2 is None:
                start = eng.conic_snap(c, cx + a, cy)
                return c, [(start, orient, None, False, None, limit)], [(start[0], start[1], "S")], "эллипс"
            if t1 is None or t2 is None:
                raise ValueError("Для дуги заполните оба угла t₁ и t₂ (или оставьте оба пустыми)")
            p1 = (round(cx + a * math.cos(math.radians(t1))), round(cy + b * math.sin(math.radians(t1))))
            p2 = (round(cx + a * math.cos(math.radians(t2))), round(cy + b * math.sin(math.radians(t2))))
            start = eng.conic_snap(c, *p1)
            return c, [(start, orient, p2, False, None, limit)], [(start[0], start[1], "S"), (p2[0], p2[1], "E")], "дуга эллипса"
        if typ == "Парабола":
            vx, vy, p = self._num("par.vx", "vx"), self._num("par.vy", "vy"), self._num("par.p", "p")
            if p == 0:
                raise ValueError("Параметр p не должен быть равен нулю")
            vertical = self.opt_par_axis.get().startswith("Ось вертикальна")
            c = eng.parabola_coeffs(vx, vy, p, vertical)
            start = eng.conic_snap(c, vx, vy)
            return c, [(start, 1, None, True, ext, 100000)], [(start[0], start[1], "V")], "парабола"
        if typ == "Гипербола":
            cx, cy = self._num("hyp.cx", "cx"), self._num("hyp.cy", "cy")
            a, b = self._num("hyp.a", "a"), self._num("hyp.b", "b")
            if a < 1 or b < 1:
                raise ValueError("Полуоси a и b должны быть положительными целыми")
            horizontal = self.opt_hyp_axis.get() == "Ветви слева и справа"
            c = eng.hyperbola_coeffs(cx, cy, a, b, horizontal)
            seeds, marks = [], []
            for sgn in (1, -1):
                v = (cx + sgn * a, cy) if horizontal else (cx, cy + sgn * a)
                s = eng.conic_snap(c, *v)
                seeds.append((s, 1, None, True, ext, 100000))
                marks.append((s[0], s[1], "V"))
            return c, seeds, marks, "гипербола"
        # общее уравнение
        coef = tuple(self._num(f"gen.{k}", k) for k in "ABCDEF")
        sx, sy = self._num("gen.sx", "старт x"), self._num("gen.sy", "старт y")
        if coef[0] == coef[1] == coef[2] == 0:
            raise ValueError("Это не кривая второго порядка: A = B = C = 0")
        big = 2 * max(g.width, g.height)
        wide = (g.x_min - big, g.y_min - big, g.x_max + big, g.y_max + big)
        start = eng.conic_snap(coef, sx, sy)
        if eng.conic_distance(coef, *start) > 1.5:
            raise ValueError("Стартовая точка далеко от кривой: выберите точку, лежащую вблизи F(x, y) = 0")
        return coef, [(start, self._orient(), None, True, wide, 50000)], [(start[0], start[1], "S")], "коническое сечение"

    def _draw_conic(self) -> None:
        c, seeds, marks, name = self._conic_spec()
        total = 0
        for (start, orient, stop_at, both, bounds, limit) in seeds:
            total += eng.castle_pitteway(self.vgrid, c, start, orient, bounds, stop_at, both, limit)
        self.painter.markers = marks
        first = seeds[0]
        text = explain.explain_conic(c, first[0], first[1], steps=60, bounds=first[4])
        s0 = first
        mcs = bench.measure_single(eng.castle_pitteway, (c, s0[0], s0[1], s0[4], s0[2], s0[3], s0[5]))
        msg = (f"Кастл–Питвей, {name}: F = {explain._poly(c)} = 0; пикселей в трассе — {total}, "
               f"в растре — {self.vgrid.count_filled()}; время одного вызова — {mcs:.1f} мкс.")
        if self.vgrid.count_filled() == 0:
            msg += "  Кривая не попала в видимую область растра."
        self._set_status(msg)
        self._set_calc(text)

    def on_example(self) -> None:
        key = self.alg_key
        ex = REPORT_EXAMPLE[key]
        if key in LINE_KEYS:
            for k, v in zip(("x0", "y0", "x1", "y1"), ex):
                self._put(f"line.{k}", v)
        elif key == "circle":
            for k, v in zip(("cx", "cy", "r"), ex):
                self._put(f"circle.{k}", v)
        else:
            self.opt_conic.set("Эллипс / дуга")
            self._on_conic_type("Эллипс / дуга")
            self.opt_orient.set("Против часовой")
            for k, v in zip(("cx", "cy", "a", "b"), ex):
                self._put(f"ell.{k}", v)
            self._put("ell.t1", "")
            self._put("ell.t2", "")
        self.on_draw()

    def _put(self, key: str, value) -> None:
        e = self.entries[key]
        e.delete(0, "end")
        e.insert(0, str(value))

    def on_random(self) -> None:
        g = self.vgrid
        key = self.alg_key
        rx0, rx1 = g.x_min + 2, g.x_max - 2
        ry0, ry1 = g.y_min + 2, g.y_max - 2
        if key in LINE_KEYS:
            for k, hi, lo in (("x0", rx1, rx0), ("y0", ry1, ry0), ("x1", rx1, rx0), ("y1", ry1, ry0)):
                v = random.randint(lo, hi)
                self._put(f"line.{k}", f"{v + random.choice([0.0, 0.25, 0.5, 0.75]):g}" if key == "wu" else v)
        elif key == "circle":
            r = random.randint(3, max(3, min(g.width, g.height) // 2 - 3))
            self._put("circle.cx", random.randint(g.x_min + r, g.x_max - r) if g.x_max - r >= g.x_min + r else 0)
            self._put("circle.cy", random.randint(g.y_min + r, g.y_max - r) if g.y_max - r >= g.y_min + r else 0)
            self._put("circle.r", r)
        else:
            self.opt_conic.set("Эллипс / дуга")
            self._on_conic_type("Эллипс / дуга")
            a = random.randint(4, max(4, g.width // 2 - 4))
            b = random.randint(3, max(3, g.height // 2 - 4))
            self._put("ell.cx", 0)
            self._put("ell.cy", 0)
            self._put("ell.a", a)
            self._put("ell.b", b)
            t1 = random.randint(0, 300)
            self._put("ell.t1", t1)
            self._put("ell.t2", t1 + random.randint(40, 60))
        self.on_draw()

    def on_fan(self) -> None:
        """«Солнце»: лучи по 8 октантам выбранным алгоритмом отрезка + концентрические окружности Брезенхема."""
        self.vgrid.clear()
        self.vgrid2.clear()
        self.painter.overlay = None
        self.painter.markers = []
        g = self.vgrid
        key = self.alg_key if self.alg_key in LINE_KEYS else "bresenham"
        fn = eng.LINE_ALGORITHMS[key]
        radius = max(4, min(g.width, g.height) // 2 - 2)
        rays = 32
        hist = [0] * 8
        rows = [f"ВЕЕР: алгоритм «{ALG_NAME[key]}», {rays} лучей длиной {radius} из центра (0; 0)", "",
                f"{'луч':>4} {'угол,°':>8} {'конец':>12} {'октант':>7} {'шагов':>6}"]
        for i in range(rays):
            ang = 2 * math.pi * i / rays
            ex, ey = round(radius * math.cos(ang)), round(radius * math.sin(ang))
            fn(g, 0, 0, ex, ey)
            o = selftest.octant_of(ex, ey)
            hist[o] += 1
            rows.append(f"{i:>4} {360 * i / rays:>8.2f} {('(%d; %d)' % (ex, ey)):>12} {o:>7} {eng.steps_of_line(0, 0, ex, ey):>6}")
        for rr in (radius // 4, radius // 2, 3 * radius // 4):
            if rr > 0:
                eng.bresenham_circle(g, 0, 0, rr)
        rows += ["", "Лучей в октантах 0…7: " + ", ".join(map(str, hist)) +
                 "  (октант 0 — угол 0…45°, далее против часовой стрелки).",
                 "Окружности Брезенхема радиусов R/4, R/2, 3R/4 нарисованы поверх."]
        self._set_calc("\n".join(rows))
        self._set_status(f"Веер из {rays} лучей по всем 8 октантам, пикселей в растре — {g.count_filled()}.")
        self.painter.request_redraw()

    def on_resize(self) -> None:
        try:
            w = int(self.ent_w.get())
            h = int(self.ent_h.get())
            if not (5 <= w <= 2001 and 5 <= h <= 2001):
                raise ValueError
        except ValueError:
            self._set_status("Размер растра: целые числа от 5 до 2001.", error=True)
            return
        self.vgrid = VirtualGrid(w, h)
        self.vgrid2 = VirtualGrid(w, h)
        self.painter.overlay = None
        self.painter.set_grid(self.vgrid)
        self.on_draw()

    def on_save_png(self) -> None:
        path = filedialog.asksaveasfilename(defaultextension=".png", filetypes=[("PNG", "*.png")], title="Сохранить растр")
        if path:
            self.painter.export_png(path)
            self._set_status(f"Растр сохранён: {path}")

    def on_save_csv(self) -> None:
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")], title="Сохранить пиксели")
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["x", "y", "intensity"])
            for (x, y, v) in sorted(self.vgrid.pixels(), key=lambda p: (p[1], p[0])):
                w.writerow([x, y, f"{v:.6f}"])
        self._set_status(f"Пиксели сохранены: {path}")

    # ---- вид --------------------------------------------------------------
    def _apply_view(self) -> None:
        p = self.painter
        p.show_grid = bool(self.sw_grid.get())
        p.show_axes = bool(self.sw_axes.get())
        p.show_labels = bool(self.sw_labels.get())
        p.show_centers = bool(self.sw_centers.get())
        p.show_hint = bool(self.sw_hint.get())
        p.request_redraw()

    def _on_zoom_slider(self, value: float) -> None:
        self.painter.zoom_to(float(value))

    def _on_painter_zoom(self, cell: float) -> None:
        self.sld_zoom.set(max(2, min(60, cell)))

    def _on_theme(self, value: str) -> None:
        self.theme = "light" if value == "Светлая" else "dark"
        ctk.set_appearance_mode(self.theme)
        self.painter.set_theme(self.theme)
        for ch in self.charts:
            ch.set_theme(self.theme)

    def _on_hover(self, ix, iy, lx, ly, val) -> None:
        if ix is None:
            self.lbl_hover.configure(text="Наведите курсор на растр")
            return
        if val is None:
            self.lbl_hover.configure(text=f"Курсор: ({lx:.2f}; {ly:.2f}) — вне виртуального растра")
            return
        self.lbl_hover.configure(
            text=(f"Пиксель ({ix}; {iy}): центр в точке ({ix}; {iy}), границы x ∈ [{ix - 0.5}; {ix + 0.5}], "
                  f"y ∈ [{iy - 0.5}; {iy + 0.5}];  индекс в массиве {(iy - self.vgrid.y_min) * self.vgrid.width + (ix - self.vgrid.x_min)};  "
                  f"значение = {val:.3f};  курсор ({lx:.2f}; {ly:.2f})"))

    # ============================ ВКЛАДКА «БЕНЧМАРК» ====================
    def _build_bench_tab(self) -> None:
        t = self.tab_bench
        t.grid_columnconfigure(1, weight=1)
        t.grid_rowconfigure(0, weight=1)
        left = ctk.CTkScrollableFrame(t, width=300)
        left.grid(row=0, column=0, sticky="ns", padx=(0, 8))
        ctk.CTkLabel(left, text="Стресс-тест растеризации", font=self.f_head, anchor="w").pack(fill="x")
        ctk.CTkLabel(left, text="Замеряется только генерация виртуального растра (без интерфейса), time.perf_counter().",
                     anchor="w", justify="left", wraplength=280).pack(fill="x", pady=(0, 6))
        self.bench_entries: Dict[str, ctk.CTkEntry] = {}
        defaults = [("n_lines", "Отрезков в веере", "100000"), ("n_circles", "Окружностей", "50000"),
                    ("max_len", "Макс. длина отрезка", "200"), ("max_radius", "Макс. радиус", "200"),
                    ("grid", "Размер растра (N×N)", "1024"), ("seed", "Зерно ГСЧ", "20261117"),
                    ("repeats", "Повторов (мин. из них)", "1")]
        for key, label, d in defaults:
            row = ctk.CTkFrame(left, fg_color="transparent")
            row.pack(fill="x", pady=2)
            ctk.CTkLabel(row, text=label, width=170, anchor="w").pack(side="left")
            e = ctk.CTkEntry(row, width=95)
            e.pack(side="left")
            e.insert(0, d)
            self.bench_entries[key] = e
        self.sw_quick = ctk.CTkSwitch(left, text="Быстрый режим (÷10)")
        self.sw_quick.pack(anchor="w", pady=(8, 2))
        row = ctk.CTkFrame(left, fg_color="transparent")
        row.pack(fill="x", pady=(6, 0))
        self.btn_bench = ctk.CTkButton(row, text="Запустить", command=self.on_bench_start, width=120, height=34)
        self.btn_bench.pack(side="left", padx=(0, 6))
        self.btn_bench_stop = ctk.CTkButton(row, text="Остановить", command=self.on_bench_stop, width=110, height=34,
                                            fg_color="gray50", hover_color="gray35", state="disabled")
        self.btn_bench_stop.pack(side="left")
        self.bar_bench = ctk.CTkProgressBar(left)
        self.bar_bench.pack(fill="x", pady=(10, 2))
        self.bar_bench.set(0)
        self.lbl_bench = ctk.CTkLabel(left, text="Готов к запуску", anchor="w", justify="left", wraplength=280)
        self.lbl_bench.pack(fill="x")
        ctk.CTkButton(left, text="Сохранить результаты в CSV", command=self.on_bench_csv, width=230).pack(anchor="w", pady=(10, 0))
        ctk.CTkLabel(left, text="Полный прогон (100 000 + 50 000) занимает от десятков секунд до нескольких минут "
                                "в зависимости от компьютера.", anchor="w", justify="left", wraplength=280,
                     text_color="gray50").pack(fill="x", pady=(10, 0))

        self.bench_tabs = ctk.CTkTabview(t)
        self.bench_tabs.grid(row=0, column=1, sticky="nsew")
        tb1 = self.bench_tabs.add("Время — количество")
        tb2 = self.bench_tabs.add("Время — длина / радиус")
        tb3 = self.bench_tabs.add("Арифметика шага")
        tb4 = self.bench_tabs.add("Итоги")
        self.charts: List[ChartCanvas] = []

        def pair(tab):
            tab.grid_columnconfigure(0, weight=1)
            tab.grid_rowconfigure(0, weight=1)
            tab.grid_rowconfigure(1, weight=1)
            a = ChartCanvas(tab, theme=self.theme)
            b = ChartCanvas(tab, theme=self.theme)
            a.grid(row=0, column=0, sticky="nsew", pady=(0, 4))
            b.grid(row=1, column=0, sticky="nsew")
            self.charts += [a, b]
            return a, b

        self.ch_cnt_l, self.ch_cnt_c = pair(tb1)
        self.ch_len_l, self.ch_len_c = pair(tb2)
        tb3.grid_columnconfigure(0, weight=1)
        tb3.grid_rowconfigure(0, weight=1)
        self.ch_arith = ChartCanvas(tb3, theme=self.theme)
        self.ch_arith.grid(row=0, column=0, sticky="nsew")
        self.charts.append(self.ch_arith)
        tb4.grid_columnconfigure(0, weight=1)
        tb4.grid_rowconfigure(0, weight=1)
        self.txt_bench = ctk.CTkTextbox(tb4, wrap="none", font=self.f_mono)
        self.txt_bench.grid(row=0, column=0, sticky="nsew")

        self.bench_q: "queue.Queue" = queue.Queue()
        self.bench_cancel = threading.Event()
        self.bench_running = False
        self.bench_result: Optional[bench.BenchResult] = None

    def _bench_config(self) -> bench.BenchConfig:
        def iv(key: str, lo: int, hi: int, name: str) -> int:
            try:
                v = int(self.bench_entries[key].get().strip())
            except ValueError:
                raise ValueError(f"«{name}»: нужно целое число")
            if not lo <= v <= hi:
                raise ValueError(f"«{name}»: допустимо от {lo} до {hi}")
            return v
        cfg = bench.BenchConfig(
            n_lines=iv("n_lines", 10, 5_000_000, "Отрезков"),
            n_circles=iv("n_circles", 10, 5_000_000, "Окружностей"),
            max_len=iv("max_len", 2, 2000, "Макс. длина"),
            max_radius=iv("max_radius", 2, 2000, "Макс. радиус"),
            grid_size=iv("grid", 64, 3000, "Размер растра"),
            seed=iv("seed", 0, 2 ** 31, "Зерно"),
            repeats=iv("repeats", 1, 10, "Повторов"),
        )
        if self.sw_quick.get():
            cfg.n_lines = max(10, cfg.n_lines // 10)
            cfg.n_circles = max(10, cfg.n_circles // 10)
            cfg.len_segments = 300
            cfg.radius_circles = 80
            cfg.overhead_segments = max(1000, cfg.n_lines)
            cfg.overhead_repeats = 3
        return cfg

    def on_bench_start(self) -> None:
        if self.bench_running:
            return
        try:
            cfg = self._bench_config()
        except ValueError as ex:
            self.lbl_bench.configure(text=str(ex), text_color="#c92a2a")
            return
        self.lbl_bench.configure(text="Запуск…", text_color=("gray10", "gray90"))
        self.bench_cancel.clear()
        self.bench_running = True
        self.btn_bench.configure(state="disabled")
        self.btn_bench_stop.configure(state="normal")
        self.bar_bench.set(0)
        threading.Thread(target=self._bench_worker, args=(cfg,), daemon=True).start()
        self.after(150, self._poll_bench)

    def on_bench_stop(self) -> None:
        self.bench_cancel.set()
        self.lbl_bench.configure(text="Останавливаю…")

    def _bench_worker(self, cfg: bench.BenchConfig) -> None:
        try:
            res = bench.run_benchmark(cfg, progress=lambda f, m: self.bench_q.put(("p", f, m)),
                                      cancel=lambda: self.bench_cancel.is_set())
            self.bench_q.put(("done", res))
        except Exception:
            self.bench_q.put(("err", traceback.format_exc()))

    def _poll_bench(self) -> None:
        last_p = None
        finished = False
        try:
            while True:
                msg = self.bench_q.get_nowait()
                if msg[0] == "p":
                    last_p = msg
                elif msg[0] == "done":
                    self._bench_done(msg[1])
                    finished = True
                elif msg[0] == "err":
                    self._bench_failed(msg[1])
                    finished = True
        except queue.Empty:
            pass
        if last_p and not finished:
            self.bar_bench.set(last_p[1])
            self.lbl_bench.configure(text=f"{last_p[1] * 100:.0f}%  {last_p[2]}")
        if not finished and self.bench_running:
            self.after(150, self._poll_bench)

    def _bench_failed(self, tb: str) -> None:
        self.bench_running = False
        self.btn_bench.configure(state="normal")
        self.btn_bench_stop.configure(state="disabled")
        self.lbl_bench.configure(text="Ошибка бенчмарка (см. окно)", text_color="#c92a2a")
        messagebox.showerror("Ошибка бенчмарка", tb[-1500:])

    def _bench_done(self, res: bench.BenchResult) -> None:
        self.bench_running = False
        self.bench_result = res
        self.btn_bench.configure(state="normal")
        self.btn_bench_stop.configure(state="disabled")
        self.bar_bench.set(1.0 if not res.cancelled else self.bar_bench.get())
        self.lbl_bench.configure(text="Остановлено" if res.cancelled else "Готово", text_color=("gray10", "gray90"))
        T = bench.LINE_TITLES
        self.ch_cnt_l.plot([{"name": T[k], "points": res.lines_vs_count.get(k, [])} for k in bench.LINE_KEYS],
                           "Отрезки: суммарное время генерации растра", "число отрезков", "время, с")
        self.ch_cnt_c.plot([{"name": bench.CIRCLE_TITLE, "points": res.circles_vs_count}],
                           "Окружности: суммарное время генерации растра", "число окружностей", "время, с")
        self.ch_len_l.plot([{"name": T[k], "points": res.lines_vs_length.get(k, [])} for k in bench.LINE_KEYS],
                           "Время одного отрезка от его длины", "длина отрезка, пикс.", "мкс на отрезок", x_int_ticks=True)
        self.ch_len_c.plot([{"name": bench.CIRCLE_TITLE, "points": res.circles_vs_radius}],
                           "Время одной окружности от радиуса", "радиус, пикс.", "мкс на окружность", x_int_ticks=True)
        labels = [T[k] for k in bench.LINE_KEYS if k in res.pure_arith_ns]
        vals = [res.pure_arith_ns[k] for k in bench.LINE_KEYS if k in res.pure_arith_ns]
        if res.pure_arith_ns:
            labels.append("пустой set_pixel")
            vals.append(res.empty_call_ns)
        self.ch_arith.bars(labels, vals, "Чистая арифметика шага (без стоимости вызова set_pixel)", "нс на шаг", unit=" нс")
        self.txt_bench.configure(state="normal")
        self.txt_bench.delete("0.0", "end")
        self.txt_bench.insert("0.0", bench.summary_text(res))
        self.txt_bench.configure(state="disabled")

    def on_bench_csv(self) -> None:
        if not self.bench_result:
            self.lbl_bench.configure(text="Сначала выполните замер")
            return
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")], title="Сохранить результаты")
        if path:
            with open(path, "w", encoding="utf-8-sig") as f:
                f.write(bench.to_csv(self.bench_result))
            self.lbl_bench.configure(text=f"Сохранено: {path}")

    # ============================ ВКЛАДКА «СПРАВКА» =====================
    def _build_help_tab(self) -> None:
        t = self.tab_help
        t.grid_columnconfigure(0, weight=3)
        t.grid_columnconfigure(1, weight=2)
        t.grid_rowconfigure(0, weight=1)
        self.txt_help = ctk.CTkTextbox(t, wrap="word", font=self.f_small)
        self.txt_help.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        self.txt_help.insert("0.0", HELP_TEXT)
        self.txt_help.configure(state="disabled")
        right = ctk.CTkFrame(t, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_rowconfigure(1, weight=1)
        right.grid_columnconfigure(0, weight=1)
        self.btn_selftest = ctk.CTkButton(right, text="Запустить самопроверку алгоритмов", command=self.on_selftest)
        self.btn_selftest.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        self.txt_self = ctk.CTkTextbox(right, wrap="word", font=self.f_small)
        self.txt_self.grid(row=1, column=0, sticky="nsew")
        self.txt_self.insert("0.0", "Самопроверка сравнивает каждый алгоритм с определением (идеальной прямой, окружностью, кривой) "
                                    "во всех 8 октантах. Занимает около 20–60 секунд.")
        self.txt_self.configure(state="disabled")
        self.self_q: "queue.Queue" = queue.Queue()

    def on_selftest(self) -> None:
        self.btn_selftest.configure(state="disabled")
        self._set_self_text("Выполняется…")

        def work():
            try:
                res = selftest.run_all()
                ok_tables = explain.check_explain_matches_engine()
                res.append(("Таблицы «Расчётов» совпадают с результатом движка", ok_tables, ""))
                self.self_q.put(selftest.format_report(res))
            except Exception:
                self.self_q.put(traceback.format_exc())
        threading.Thread(target=work, daemon=True).start()
        self.after(300, self._poll_self)

    def _poll_self(self) -> None:
        try:
            text = self.self_q.get_nowait()
        except queue.Empty:
            self.after(300, self._poll_self)
            return
        self._set_self_text(text)
        self.btn_selftest.configure(state="normal")

    def _set_self_text(self, text: str) -> None:
        self.txt_self.configure(state="normal")
        self.txt_self.delete("0.0", "end")
        self.txt_self.insert("0.0", text)
        self.txt_self.configure(state="disabled")
