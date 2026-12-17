# -*- coding: utf-8 -*-
"""
Сопроводительные вычисления: пошаговые таблицы работы каждого алгоритма.

Модули здесь только ПОЯСНЯЮТ работу алгоритмов (печатают промежуточные значения);
пиксели в растр они не записывают. Совпадение таблиц с реальным результатом
RasterEngine проверяется в selftest (см. check_explain_matches_engine).
"""
from math import floor
from typing import List, Optional, Tuple

import raster_engine as eng

MAX_ROWS = 400


def _f(v: float, nd: int = 4) -> str:
    s = f"{v:.{nd}f}"
    return "0" + s[1:] if s.startswith("-0.") and float(s) == 0 else s


def _cut(rows: List[str], limit: int = MAX_ROWS) -> List[str]:
    if len(rows) <= limit:
        return rows
    return rows[:limit] + [f"… (показаны первые {limit} строк из {len(rows)})"]


def _octant_name(dx: int, dy: int) -> str:
    adx, ady = abs(dx), abs(dy)
    ax = "X" if adx >= ady else "Y"
    sx = "вправо" if dx > 0 else ("влево" if dx < 0 else "—")
    sy = "вверх" if dy > 0 else ("вниз" if dy < 0 else "—")
    return f"ведущая ось {ax}, шаг по X: {sx}, шаг по Y: {sy}"


# ---------------------------------------------------------------------------
def explain_step(x0: int, y0: int, x1: int, y1: int) -> Tuple[str, List[Tuple[int, int]]]:
    dx, dy = x1 - x0, y1 - y0
    pts: List[Tuple[int, int]] = []
    out = ["ПОШАГОВЫЙ АЛГОРИТМ", f"Отрезок ({x0}; {y0}) → ({x1}; {y1}),  dx = {dx},  dy = {dy}"]
    if dx == 0 and dy == 0:
        return "\n".join(out + ["Отрезок вырожден в точку."]), [(x0, y0)]
    if abs(dx) >= abs(dy):
        k = dy / dx
        b = y0 - k * x0
        out.append(f"|dx| ≥ |dy| → ведущая ось X.  k = dy/dx = {dy}/{dx} = {_f(k, 6)},  b = y0 − k·x0 = {_f(b, 6)}")
        out.append("y = k·x + b,  Y = floor(y + 0,5)")
        out.append("")
        out.append(f"{'i':>3} {'x':>5} {'y = k·x + b':>16} {'Y':>5}")
        step = 1 if dx > 0 else -1
        for i, x in enumerate(range(x0, x1 + step, step)):
            y = k * x + b
            yy = floor(y + 0.5)
            pts.append((x, yy))
            out.append(f"{i:>3} {x:>5} {_f(y):>16} {yy:>5}")
    else:
        k = dx / dy
        b = x0 - k * y0
        out.append(f"|dy| > |dx| → ведущая ось Y.  k' = dx/dy = {dx}/{dy} = {_f(k, 6)},  b' = x0 − k'·y0 = {_f(b, 6)}")
        out.append("x = k'·y + b',  X = floor(x + 0,5)")
        out.append("")
        out.append(f"{'i':>3} {'y':>5} {'x = k·y + b':>16} {'X':>5}")
        step = 1 if dy > 0 else -1
        for i, y in enumerate(range(y0, y1 + step, step)):
            x = k * y + b
            xx = floor(x + 0.5)
            pts.append((xx, y))
            out.append(f"{i:>3} {y:>5} {_f(x):>16} {xx:>5}")
    out.append("")
    out.append(f"Итого пикселей: {len(pts)}")
    return "\n".join(_cut(out)), pts


def explain_dda(x0: int, y0: int, x1: int, y1: int) -> Tuple[str, List[Tuple[int, int]]]:
    dx, dy = x1 - x0, y1 - y0
    length = max(abs(dx), abs(dy))
    pts: List[Tuple[int, int]] = []
    out = ["АЛГОРИТМ ЦДА", f"Отрезок ({x0}; {y0}) → ({x1}; {y1}),  dx = {dx},  dy = {dy}"]
    if length == 0:
        return "\n".join(out + ["Отрезок вырожден в точку."]), [(x0, y0)]
    xinc, yinc = dx / length, dy / length
    out.append(f"L = max(|dx|, |dy|) = {length};  xinc = dx/L = {_f(xinc, 6)},  yinc = dy/L = {_f(yinc, 6)}")
    out.append("На каждом шаге: вывести (floor(x + 0,5); floor(y + 0,5)), затем x += xinc, y += yinc")
    out.append("")
    out.append(f"{'i':>3} {'x':>12} {'y':>12} {'X':>5} {'Y':>5}")
    x, y = float(x0), float(y0)
    for i in range(length + 1):
        px, py = floor(x + 0.5), floor(y + 0.5)
        pts.append((px, py))
        out.append(f"{i:>3} {_f(x):>12} {_f(y):>12} {px:>5} {py:>5}")
        x += xinc
        y += yinc
    out.append("")
    out.append(f"Итого пикселей: {len(pts)}")
    return "\n".join(_cut(out)), pts


def explain_bresenham_line(x0: int, y0: int, x1: int, y1: int) -> Tuple[str, List[Tuple[int, int]]]:
    dx, dy = x1 - x0, y1 - y0
    sx = 1 if dx > 0 else -1
    sy = 1 if dy > 0 else -1
    adx, ady = abs(dx), abs(dy)
    pts: List[Tuple[int, int]] = []
    out = ["АЛГОРИТМ БРЕЗЕНХЕМА (ОТРЕЗОК, ВСЕ 8 ОКТАНТОВ)", f"Отрезок ({x0}; {y0}) → ({x1}; {y1}),  dx = {dx},  dy = {dy}"]
    out.append("Октант: " + _octant_name(dx, dy))
    steep = ady > adx
    if steep:
        big, small = ady, adx
        out.append(f"Крутая линия: роли осей меняются местами. M = |dy| = {big} (ведущая), m = |dx| = {small}")
    else:
        big, small = adx, ady
        out.append(f"Пологая линия. M = |dx| = {big} (ведущая), m = |dy| = {small}")
    d = 2 * small - big
    out.append(f"d0 = 2m − M = {d};  если d > 0: шаг и по ведомой оси, d += 2(m − M) = {2 * (small - big)};  иначе d += 2m = {2 * small}")
    out.append("")
    out.append(f"{'i':>3} {'x':>5} {'y':>5} {'d':>7} {'решение':<24}")
    x, y = x0, y0
    for i in range(big + 1):
        pts.append((x, y))
        if d > 0:
            note = "d > 0: ведомая +1, d += " + str(2 * (small - big))
            dn = d + 2 * (small - big)
            if steep:
                x += sx
            else:
                y += sy
        else:
            note = "d ≤ 0: d += " + str(2 * small)
            dn = d + 2 * small
        out.append(f"{i:>3} {pts[-1][0]:>5} {pts[-1][1]:>5} {d:>7} {note:<24}")
        d = dn
        if steep:
            y += sy
        else:
            x += sx
    out.append("")
    out.append(f"Итого пикселей: {len(pts)}. Все вычисления целочисленные, умножений и дробных чисел нет.")
    return "\n".join(_cut(out)), pts


def explain_wu(x0: float, y0: float, x1: float, y1: float) -> Tuple[str, List[Tuple[int, int, float]]]:
    out = ["АЛГОРИТМ ВУ (СГЛАЖИВАНИЕ)", f"Отрезок ({_f(x0, 3)}; {_f(y0, 3)}) → ({_f(x1, 3)}; {_f(y1, 3)})"]
    steep = abs(y1 - y0) > abs(x1 - x0)
    a0, b0, a1, b1 = (y0, x0, y1, x1) if steep else (x0, y0, x1, y1)
    if a0 > a1:
        a0, b0, a1, b1 = a1, b1, a0, b0
    da, db = a1 - a0, b1 - b0
    grad = 1.0 if da == 0 else db / da
    out.append("Ведущая ось: " + ("Y (оси поменяны местами)" if steep else "X") + f";  градиент = {_f(grad, 6)}")
    out.append("Для столбца i: yэт = точная ведомая координата, f = yэт − floor(yэт);")
    out.append("интенсивность нижнего пикселя = 1 − f, верхнего = f (линейная интерполяция между центрами)")
    out.append("")
    out.append(f"{'столбец':>8} {'yэт':>10} {'нижн. пиксель':>16} {'I ниж.':>8} {'верх. пиксель':>16} {'I верх.':>8}")
    pts: List[Tuple[int, int, float]] = []

    def mk(a: int, b: int) -> str:
        return f"({b}; {a})" if steep else f"({a}; {b})"

    # начало
    xend = floor(a0 + 0.5)
    yend = b0 + grad * (xend - a0)
    xgap = 1.0 - ((a0 + 0.5) - floor(a0 + 0.5))
    iy = floor(yend)
    fr = yend - iy
    lo, hi = (1 - fr) * xgap, fr * xgap
    pts += [((iy if steep else xend), (xend if steep else iy), lo), ((iy + 1 if steep else xend), (xend if steep else iy + 1), hi)]
    out.append(f"{xend:>8} {_f(yend):>10} {mk(xend, iy):>16} {_f(lo):>8} {mk(xend, iy + 1):>16} {_f(hi):>8}   ← начало, xgap = {_f(xgap)}")
    first = xend
    inter = yend + grad
    xend2 = floor(a1 + 0.5)
    for col in range(first + 1, xend2):
        iy = floor(inter)
        fr = inter - iy
        pts += [((iy if steep else col), (col if steep else iy), 1 - fr), ((iy + 1 if steep else col), (col if steep else iy + 1), fr)]
        out.append(f"{col:>8} {_f(inter):>10} {mk(col, iy):>16} {_f(1 - fr):>8} {mk(col, iy + 1):>16} {_f(fr):>8}")
        inter += grad
    yend = b1 + grad * (xend2 - a1)
    xgap = (a1 + 0.5) - floor(a1 + 0.5)
    iy = floor(yend)
    fr = yend - iy
    lo, hi = (1 - fr) * xgap, fr * xgap
    pts += [((iy if steep else xend2), (xend2 if steep else iy), lo), ((iy + 1 if steep else xend2), (xend2 if steep else iy + 1), hi)]
    out.append(f"{xend2:>8} {_f(yend):>10} {mk(xend2, iy):>16} {_f(lo):>8} {mk(xend2, iy + 1):>16} {_f(hi):>8}   ← конец, xgap = {_f(xgap)}")
    out.append("")
    out.append("Для внутренних столбцов сумма интенсивностей пары равна 1 — суммарная «яркость» линии постоянна.")
    return "\n".join(_cut(out)), pts


def explain_circle(cx: int, cy: int, r: int) -> Tuple[str, List[Tuple[int, int]]]:
    r = abs(r)
    out = ["АЛГОРИТМ БРЕЗЕНХЕМА (ОКРУЖНОСТЬ, МЕТОД СРЕДНЕЙ ТОЧКИ)", f"Центр ({cx}; {cy}),  R = {r}"]
    out.append("Считается октант от (0; R) до диагонали x = y, остальные 7 получаются симметрией:")
    out.append("(±x; ±y) и (±y; ±x) относительно центра.  d0 = 1 − R")
    out.append("d < 0 → (x+1, y),   d += 2x + 3;    d ≥ 0 → (x+1, y−1),  d += 2(x − y) + 5")
    out.append("")
    out.append(f"{'шаг':>4} {'x':>5} {'y':>5} {'d':>7}  {'решение':<28}  8 точек")
    pts: List[Tuple[int, int]] = []
    x, y, d = 0, r, 1 - r
    i = 0
    while x <= y:
        eight = {(cx + x, cy + y), (cx - x, cy + y), (cx + x, cy - y), (cx - x, cy - y),
                 (cx + y, cy + x), (cx - y, cy + x), (cx + y, cy - x), (cx - y, cy - x)}
        pts += sorted(eight)
        if d < 0:
            note = f"d<0: d += 2·{x}+3 = {d + 2 * x + 3}"
            dn = d + 2 * x + 3
            ny = y
        else:
            note = f"d≥0: d += 2({x}−{y})+5 = {d + 2 * (x - y) + 5}; y−−"
            dn = d + 2 * (x - y) + 5
            ny = y - 1
        shown = ", ".join(f"({a - cx:+d};{b - cy:+d})" for a, b in sorted(eight)[:2]) + ", …"
        out.append(f"{i:>4} {x:>5} {y:>5} {d:>7}  {note:<28}  {shown}")
        d, y, x, i = dn, ny, x + 1, i + 1
    out.append("")
    out.append(f"Итого шагов в октанте: {i}; уникальных пикселей: {len(set(pts))}")
    return "\n".join(_cut(out)), pts


def _poly(c: eng.Coeffs) -> str:
    """Читаемая запись F(x, y) с пропуском нулевых слагаемых."""
    names = ("x²", "xy", "y²", "x", "y", "")
    parts = []
    for coef, nm in zip(c, names):
        if coef == 0:
            continue
        mag = abs(coef)
        term = (str(mag) if (mag != 1 or not nm) else "") + nm
        parts.append(("− " if coef < 0 else "+ ") + term)
    if not parts:
        return "0"
    txt = " ".join(parts)
    return ("−" + txt[2:]) if txt.startswith("− ") else txt[2:]


def explain_conic(c: eng.Coeffs, start: Tuple[int, int], orient: int = 1, steps: int = 60,
                  bounds: Optional[Tuple[int, int, int, int]] = None) -> str:
    a, b, cc, d, e, f0 = c
    x, y = start
    fv = eng.conic_value(c, x, y)
    fx = 2 * a * x + b * y + d
    fy = b * x + 2 * cc * y + e
    out = ["АЛГОРИТМ КАСТЛА — ПИТВЕЯ (КОНИЧЕСКОЕ СЕЧЕНИЕ)",
           "F(x, y) = " + _poly(c) + " = 0",
           f"Старт ({x}; {y}),  направление {'+' if orient > 0 else '−'}.  F_x = 2Ax + By + D,  F_y = Bx + 2Cy + E",
           "Касательная t = (−F_y; F_x)·направление. Ведущая ось — где |t| больше. Кандидаты: P1 — шаг по ведущей оси,",
           "P2 — диагональный шаг. G = 4·F(M), M — середина P1P2: G = 4F + 2(F_x·s + F_y·t) + A·s² + B·s·t + C·t²",
           "(s, t — суммы шагов P1 и P2). Если знак G совпадает с направлением роста F к P2 → берём P1, иначе P2.",
           "",
           f"{'шаг':>4} {'x':>5} {'y':>5} {'F':>9} {'F_x':>8} {'F_y':>8} {'P1':>8} {'P2':>8} {'G':>10}  выбор"]
    path, reason = eng.conic_trace(c, start, orient, bounds, steps)
    for i in range(min(steps, len(path) - 1)):
        x, y = path[i]
        nx, ny = path[i + 1]
        fv = eng.conic_value(c, x, y)
        fx = 2 * a * x + b * y + d
        fy = b * x + 2 * cc * y + e
        tx, ty = -fy * orient, fx * orient
        if abs(tx) >= abs(ty):
            m1 = (1 if tx > 0 else -1, 0)
            sy_ = 1 if ty > 0 else (-1 if ty < 0 else (-eng._sign((fv + a) * (fy + b * m1[0]))))
            m2 = (m1[0], sy_)
        else:
            m1 = (0, 1 if ty > 0 else -1)
            sx_ = 1 if tx > 0 else (-1 if tx < 0 else (-eng._sign((fv + cc) * (fx + b * m1[1]))))
            m2 = (sx_, m1[1])
        s_, t_ = m1[0] + m2[0], m1[1] + m2[1]
        g = 4 * fv + 2 * (fx * s_ + fy * t_) + a * s_ * s_ + b * s_ * t_ + cc * t_ * t_
        chosen = "P1" if (nx - x, ny - y) == m1 and m1 != m2 else ("P2" if m1 != m2 else "P1=P2")
        out.append(f"{i:>4} {x:>5} {y:>5} {fv:>9} {fx:>8} {fy:>8} "
                   f"{('(%+d;%+d)' % m1):>8} {('(%+d;%+d)' % m2):>8} {g:>10}  {chosen} → ({nx}; {ny})")
    out.append("")
    reasons = {"closed": "кривая замкнулась", "bounds": "трасса вышла за границы растра",
               "steps": "достигнут предел показанных шагов", "singular": "особая точка"}
    out.append(f"Показано шагов: {min(steps, len(path) - 1)}. Остановка/продолжение: {reasons.get(reason, reason)}.")
    return "\n".join(_cut(out))


def check_explain_matches_engine() -> bool:
    """Таблицы «Расчётов» должны давать те же пиксели, что и RasterEngine."""
    from virtual_grid import VirtualGrid
    import random
    rnd = random.Random(2)
    for _ in range(400):
        c = [rnd.randint(-40, 40) for _ in range(4)]
        for fn, ex in ((eng.step_line, explain_step), (eng.dda_line, explain_dda), (eng.bresenham_line, explain_bresenham_line)):
            g = VirtualGrid(201, 201)
            fn(g, *c)
            if g.filled_set() != set(ex(*c)[1]):
                return False
        g = VirtualGrid(201, 201)
        r = rnd.randint(0, 40)
        eng.bresenham_circle(g, c[0], c[1], r)
        if g.filled_set() != set(explain_circle(c[0], c[1], r)[1]):
            return False
        w = [rnd.uniform(-40, 40) for _ in range(4)]
        g = VirtualGrid(201, 201)
        eng.wu_line(g, *w)
        got = {}
        for x, y, v in explain_wu(*w)[1]:
            got[(x, y)] = max(got.get((x, y), 0.0), v)
        have = {(x, y): v for x, y, v in g.pixels()}
        keys = set(k for k, v in got.items() if v > 0) | set(have)
        if any(abs(got.get(k, 0.0) - have.get(k, 0.0)) > 1e-9 for k in keys):
            return False
    return True


if __name__ == "__main__":
    print(check_explain_matches_engine())
    print(explain_step(-3, -2, 6, 4)[0])
