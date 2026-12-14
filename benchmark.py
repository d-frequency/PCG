# -*- coding: utf-8 -*-
"""
Модуль стресс-тестирования (Benchmark). Интерфейс не используется.

Замеряется суммарное время генерации «чистого» виртуального растра
(time.perf_counter, сборщик мусора на время замера отключается):

  1. «веер» из N случайных отрезков (углы равномерны, значит все 8 октантов
     представлены поровну) и M окружностей случайных радиусов — время как
     функция числа примитивов (кумулятивно, контрольные точки);
  2. время одного отрезка / окружности как функция длины / радиуса;
  3. «чистая» стоимость арифметики алгоритма: время работы с пустым приёмником
     минус время такого же числа пустых вызовов set_pixel (вычитается накладной
     расход вызова, одинаковый у всех алгоритмов).
"""
import gc
import math
import platform
import random
import sys
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import raster_engine as eng
from virtual_grid import VirtualGrid

LINE_KEYS = ("step", "dda", "bresenham", "wu")
LINE_TITLES = {
    "step": "Пошаговый",
    "dda": "ЦДА",
    "bresenham": "Брезенхем",
    "wu": "Ву",
}
CIRCLE_TITLE = "Брезенхем (окружность)"


@dataclass
class BenchConfig:
    n_lines: int = 100_000
    n_circles: int = 50_000
    max_len: int = 200            # максимальная длина отрезка веера, пикс.
    max_radius: int = 200         # максимальный радиус окружности, пикс.
    grid_size: int = 1024
    seed: int = 20261117
    checkpoints: int = 10         # число контрольных точек графика «время — количество»
    repeats: int = 1              # повторы; для каждой контрольной точки берётся минимум
    len_values: Tuple[int, ...] = (10, 25, 50, 100, 200, 300, 400)
    len_segments: int = 2000      # отрезков на каждую длину
    radius_values: Tuple[int, ...] = (5, 10, 25, 50, 100, 200, 400)
    radius_circles: int = 500     # окружностей на каждый радиус
    overhead_segments: int = 40_000
    overhead_repeats: int = 5

    def fitted(self) -> "BenchConfig":
        """Подгоняет параметры под размер растра, чтобы примитивы не выходили за его края."""
        half = self.grid_size // 2 - 2
        self.max_len = max(1, min(self.max_len, half))
        self.max_radius = max(1, min(self.max_radius, half))
        self.len_values = tuple(v for v in self.len_values if v <= half) or (min(10, half),)
        self.radius_values = tuple(v for v in self.radius_values if v <= half) or (min(10, half),)
        return self


@dataclass
class BenchResult:
    config: BenchConfig
    meta: Dict[str, str] = field(default_factory=dict)
    octants: List[int] = field(default_factory=lambda: [0] * 8)
    lines_vs_count: Dict[str, List[Tuple[int, float]]] = field(default_factory=dict)
    circles_vs_count: List[Tuple[int, float]] = field(default_factory=list)
    lines_vs_length: Dict[str, List[Tuple[int, float]]] = field(default_factory=dict)   # L -> мкс на отрезок
    circles_vs_radius: List[Tuple[int, float]] = field(default_factory=list)            # R -> мкс на окружность
    line_steps_total: int = 0
    circle_plots_total: int = 0
    pure_arith_ns: Dict[str, float] = field(default_factory=dict)       # нс на шаг, без set_pixel
    full_ns_per_step: Dict[str, float] = field(default_factory=dict)    # нс на шаг, с записью в растр
    empty_call_ns: float = 0.0                                          # нс на пустой вызов set_pixel
    slopes: Dict[str, Tuple[float, float]] = field(default_factory=dict)  # (нс/шаг, нс) по МНК
    cancelled: bool = False


class _NullTarget:
    """Приёмник, который ничего не делает (для замера арифметики самих алгоритмов)."""

    def set_pixel(self, x, y, intensity=1.0):
        pass


def linfit(xs: Sequence[float], ys: Sequence[float]) -> Tuple[float, float]:
    """МНК: y ≈ slope·x + intercept."""
    n = len(xs)
    if n < 2:
        return 0.0, ys[0] if ys else 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        return 0.0, my
    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    return slope, my - slope * mx


def octant_of(dx: int, dy: int) -> int:
    ang = math.atan2(dy, dx) % (2 * math.pi)
    return int(ang // (math.pi / 4)) % 8


def make_fan(cfg: BenchConfig, rnd: random.Random, count: int, max_len: int):
    """Веер: случайный центр, равномерный угол, длина 1…max_len. Возвращает (отрезки, гистограмма октантов)."""
    n = cfg.grid_size
    lo, hi = max_len + 1, n - max_len - 2
    segs = []
    hist = [0] * 8
    for _ in range(count):
        a = rnd.uniform(0.0, 2.0 * math.pi)
        ln = rnd.uniform(1.0, float(max_len))
        cx, cy = rnd.randint(lo, hi), rnd.randint(lo, hi)
        dx, dy = round(ln * math.cos(a)), round(ln * math.sin(a))
        segs.append((cx, cy, cx + dx, cy + dy))
        hist[octant_of(dx, dy)] += 1
    return segs, hist


def make_sun(cfg: BenchConfig, rnd: random.Random, count: int, length: int):
    """Солнце: отрезки одинаковой длины из центра растра по случайным углам."""
    c = cfg.grid_size // 2
    segs = []
    for _ in range(count):
        a = rnd.uniform(0.0, 2.0 * math.pi)
        segs.append((c, c, c + round(length * math.cos(a)), c + round(length * math.sin(a))))
    return segs


def make_circles(cfg: BenchConfig, rnd: random.Random, count: int, max_r: int, fixed: bool = False):
    n = cfg.grid_size
    lo, hi = max_r + 1, n - max_r - 2
    out = []
    for _ in range(count):
        r = max_r if fixed else rnd.randint(1, max_r)
        out.append((rnd.randint(lo, hi), rnd.randint(lo, hi), r))
    return out


def circle_plots(r: int) -> int:
    """Число обращений к set_pixel при окружности радиуса r (8 за шаг, шагов — по числу итераций)."""
    x, y, d, steps = 0, r, 1 - r, 0
    while x <= y:
        steps += 1
        if d < 0:
            d += 2 * x + 3
        else:
            d += 2 * (x - y) + 5
            y -= 1
        x += 1
    return steps * 8


class _Timer:
    """Контекст: отключает сборщик мусора на время замера."""

    def __enter__(self):
        self._was = gc.isenabled()
        gc.disable()
        return self

    def __exit__(self, *a):
        if self._was:
            gc.enable()


def _run_chunks(fn: Callable, grid: VirtualGrid, items: list, checkpoints: int, cancel) -> List[Tuple[int, float]]:
    """Прогоняет items порциями; возвращает [(число примитивов, накопленное время)]."""
    n = len(items)
    bounds = [max(1, round(n * (i + 1) / checkpoints)) for i in range(checkpoints)]
    bounds[-1] = n
    out = []
    cum = 0.0
    prev = 0
    for b in bounds:
        if b <= prev:
            continue
        chunk = items[prev:b]
        with _Timer():
            t0 = time.perf_counter()
            for it in chunk:
                fn(grid, *it)
            t1 = time.perf_counter()
        cum += t1 - t0
        out.append((b, cum))
        prev = b
        if cancel is not None and cancel():
            break
    return out


def _min_curves(curves: List[List[Tuple[int, float]]]) -> List[Tuple[int, float]]:
    """По нескольким повторам берёт минимум времени каждой порции и накапливает."""
    if len(curves) == 1:
        return curves[0]
    m = min(len(c) for c in curves)
    out, cum, prev_cum = [], 0.0, [0.0] * len(curves)
    for i in range(m):
        parts = [c[i][1] - prev_cum[k] for k, c in enumerate(curves)]
        cum += min(parts)
        prev_cum = [c[i][1] for c in curves]
        out.append((curves[0][i][0], cum))
    return out


def measure_single(fn: Callable, args: tuple, min_time: float = 0.05) -> float:
    """Среднее время одного вызова (мкс) на пустом приёмнике; для строки состояния интерфейса."""
    tgt = _NullTarget()
    reps = 50
    while True:
        with _Timer():
            t0 = time.perf_counter()
            for _ in range(reps):
                fn(tgt, *args)
            dt = time.perf_counter() - t0
        if dt >= min_time or reps >= 200_000:
            return dt / reps * 1e6
        reps *= 4


def run_benchmark(
    cfg: BenchConfig,
    progress: Optional[Callable[[float, str], None]] = None,
    cancel: Optional[Callable[[], bool]] = None,
) -> BenchResult:
    cfg = cfg.fitted()
    res = BenchResult(config=cfg)
    res.meta = {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "processor": platform.processor() or platform.machine(),
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    rnd = random.Random(cfg.seed)

    def report(frac: float, text: str) -> None:
        if progress:
            progress(min(1.0, frac), text)

    def stop() -> bool:
        return bool(cancel and cancel())

    # ---- генерация нагрузки (в замер не входит) -------------------------
    report(0.0, "Генерация набора примитивов…")
    segs, res.octants = make_fan(cfg, rnd, cfg.n_lines, cfg.max_len)
    circles = make_circles(cfg, rnd, cfg.n_circles, cfg.max_radius)
    res.line_steps_total = sum(eng.steps_of_line(*s) for s in segs)
    res.circle_plots_total = sum(circle_plots(c[2]) for c in circles)
    len_sets = {L: make_sun(cfg, rnd, cfg.len_segments, L) for L in cfg.len_values}
    rad_sets = {R: make_circles(cfg, rnd, cfg.radius_circles, R, fixed=True) for R in cfg.radius_values}

    # план работ для индикатора прогресса (в «шагах цикла»)
    w_fan = res.line_steps_total * len(LINE_KEYS) * cfg.repeats
    w_circ = res.circle_plots_total * cfg.repeats
    w_len = sum(L for L in cfg.len_values) * cfg.len_segments * len(LINE_KEYS) * cfg.repeats
    w_rad = sum(circle_plots(R) for R in cfg.radius_values) * cfg.radius_circles * cfg.repeats
    w_ovh = sum(eng.steps_of_line(*s) for s in segs[: cfg.overhead_segments]) * (len(LINE_KEYS) + 1) * cfg.overhead_repeats
    total = float(w_fan + w_circ + w_len + w_rad + w_ovh) or 1.0
    done = [0.0]

    def tick(units: float, text: str) -> None:
        done[0] += units
        report(done[0] / total, text)

    def new_grid() -> VirtualGrid:
        return VirtualGrid(cfg.grid_size, cfg.grid_size, 0, 0, accumulate=True)

    # ---- 1. время — число примитивов -----------------------------------
    for key in LINE_KEYS:
        fn = eng.LINE_ALGORITHMS[key]
        curves = []
        for rep in range(cfg.repeats):
            if stop():
                res.cancelled = True
                return res
            curves.append(_run_chunks(fn, new_grid(), segs, cfg.checkpoints, cancel))
            tick(res.line_steps_total, f"Отрезки: {LINE_TITLES[key]} (повтор {rep + 1}/{cfg.repeats})")
        res.lines_vs_count[key] = _min_curves(curves)
    curves = []
    for rep in range(cfg.repeats):
        if stop():
            res.cancelled = True
            return res
        curves.append(_run_chunks(eng.bresenham_circle, new_grid(), circles, cfg.checkpoints, cancel))
        tick(res.circle_plots_total, f"Окружности (повтор {rep + 1}/{cfg.repeats})")
    res.circles_vs_count = _min_curves(curves)

    for key in LINE_KEYS:
        if res.lines_vs_count[key]:
            res.full_ns_per_step[key] = res.lines_vs_count[key][-1][1] / res.line_steps_total * 1e9

    # ---- 2. время — длина / радиус --------------------------------------
    for key in LINE_KEYS:
        fn = eng.LINE_ALGORITHMS[key]
        pts = []
        for L in cfg.len_values:
            if stop():
                res.cancelled = True
                return res
            best = None
            for _ in range(cfg.repeats):
                g = new_grid()
                cur = _run_chunks(fn, g, len_sets[L], 1, cancel)
                t = cur[-1][1]
                best = t if best is None else min(best, t)
                tick(L * cfg.len_segments, f"Длина {L}: {LINE_TITLES[key]}")
            pts.append((L, best / cfg.len_segments * 1e6))
        res.lines_vs_length[key] = pts
        xs = [p[0] for p in pts]
        ys = [p[1] * 1e3 for p in pts]            # нс на отрезок
        res.slopes[key] = linfit(xs, ys)
    for R in cfg.radius_values:
        if stop():
            res.cancelled = True
            return res
        best = None
        for _ in range(cfg.repeats):
            cur = _run_chunks(eng.bresenham_circle, new_grid(), rad_sets[R], 1, cancel)
            best = cur[-1][1] if best is None else min(best, cur[-1][1])
            tick(circle_plots(R) * cfg.radius_circles, f"Радиус {R}")
        res.circles_vs_radius.append((R, best / cfg.radius_circles * 1e6))

    # ---- 3. «чистая» арифметика алгоритмов ------------------------------
    sub = segs[: cfg.overhead_segments]
    steps = sum(eng.steps_of_line(*s) for s in sub)
    nt = _NullTarget()
    plot = nt.set_pixel

    def empty_loop():
        for _ in range(steps):
            plot(0, 0, 1.0)

    def timed(callable_) -> float:
        best = None
        for _ in range(cfg.overhead_repeats):
            with _Timer():
                t0 = time.perf_counter()
                callable_()
                dt = time.perf_counter() - t0
            best = dt if best is None else min(best, dt)
        return best

    if stop():
        res.cancelled = True
        return res
    t_empty = timed(empty_loop)
    tick(steps * cfg.overhead_repeats, "Базовая стоимость вызова set_pixel")
    res.empty_call_ns = t_empty / steps * 1e9
    for key in LINE_KEYS:
        fn = eng.LINE_ALGORITHMS[key]
        if stop():
            res.cancelled = True
            return res

        def run(fn=fn):
            for s in sub:
                fn(nt, *s)

        t_alg = timed(run)
        wu_factor = 2 if key == "wu" else 1      # у Ву два вызова set_pixel на шаг
        extra = t_empty * (wu_factor - 1)
        res.pure_arith_ns[key] = (t_alg - t_empty - extra) / steps * 1e9
        tick(steps * cfg.overhead_repeats, f"Арифметика алгоритма: {LINE_TITLES[key]}")
    report(1.0, "Готово")
    return res


# ---------------------------------------------------------------------------
# Текстовые представления результатов
# ---------------------------------------------------------------------------
def summary_text(res: BenchResult) -> str:
    c = res.config
    L: List[str] = []
    L.append(f"Python {res.meta.get('python', '?')}, {res.meta.get('platform', '')}")
    L.append(f"Растр {c.grid_size}×{c.grid_size}, зерно ГСЧ {c.seed}, повторов: {c.repeats}")
    L.append(f"Отрезков: {c.n_lines:,}".replace(",", " ") + f" (длина 1…{c.max_len}), окружностей: {c.n_circles:,}".replace(",", " ") + f" (радиус 1…{c.max_radius})")
    L.append("Распределение отрезков по октантам (0 — угол 0…45°, далее против часовой): " + ", ".join(str(v) for v in res.octants))
    L.append(f"Суммарно шагов циклов отрезков: {res.line_steps_total:,}".replace(",", " ")
             + f"; обращений к set_pixel при окружностях: {res.circle_plots_total:,}".replace(",", " "))
    L.append("")
    L.append("Суммарное время генерации растра (с)")
    L.append(f"{'Алгоритм':<28}{'Время, с':>10}{'нс/шаг':>10}")
    for k in LINE_KEYS:
        if k in res.lines_vs_count and res.lines_vs_count[k]:
            t = res.lines_vs_count[k][-1][1]
            L.append(f"{LINE_TITLES[k]:<28}{t:>10.3f}{res.full_ns_per_step.get(k, 0):>10.0f}")
    if res.circles_vs_count:
        t = res.circles_vs_count[-1][1]
        L.append(f"{CIRCLE_TITLE:<28}{t:>10.3f}{t / max(1, res.circle_plots_total) * 1e9:>10.0f}  (нс на вызов set_pixel)")
    if res.pure_arith_ns:
        L.append("")
        L.append(f"Стоимость пустого вызова set_pixel: {res.empty_call_ns:.0f} нс")
        L.append("Чистая арифметика алгоритма, нс/шаг (время с пустым приёмником минус пустые вызовы)")
        base = res.pure_arith_ns.get("bresenham") or 0.0
        for k in LINE_KEYS:
            if k in res.pure_arith_ns:
                v = res.pure_arith_ns[k]
                rel = f"  (×{v / base:.2f} к Брезенхему)" if base > 0 else ""
                L.append(f"  {LINE_TITLES[k]:<26}{v:>8.0f}{rel}")
    if res.slopes:
        L.append("")
        L.append("МНК: время отрезка T(L) = a·L + b  (a — нс на шаг, b — накладные расходы вызова, нс)")
        for k in LINE_KEYS:
            if k in res.slopes:
                a, b = res.slopes[k]
                L.append(f"  {LINE_TITLES[k]:<26} a = {a:7.1f}   b = {b:8.0f}")
    if res.cancelled:
        L.append("")
        L.append("Замер прерван пользователем — данные неполные.")
    return "\n".join(L)


def to_csv(res: BenchResult) -> str:
    rows = ["# Время генерации растра (кумулятивно): алгоритм;число примитивов;время, с"]
    for k in LINE_KEYS:
        for n, t in res.lines_vs_count.get(k, []):
            rows.append(f"{LINE_TITLES[k]};{n};{t:.6f}")
    for n, t in res.circles_vs_count:
        rows.append(f"{CIRCLE_TITLE};{n};{t:.6f}")
    rows.append("# Время одного примитива: алгоритм;длина или радиус;мкс")
    for k in LINE_KEYS:
        for L_, t in res.lines_vs_length.get(k, []):
            rows.append(f"{LINE_TITLES[k]};{L_};{t:.4f}")
    for R, t in res.circles_vs_radius:
        rows.append(f"{CIRCLE_TITLE};{R};{t:.4f}")
    rows.append("# Чистая арифметика: алгоритм;нс на шаг")
    for k, v in res.pure_arith_ns.items():
        rows.append(f"{LINE_TITLES[k]};{v:.2f}")
    return "\n".join(rows)
