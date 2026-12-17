# -*- coding: utf-8 -*-
"""
RasterEngine — чистые растровые алгоритмы.

Модуль ничего не знает ни об окне, ни о холсте: каждый алгоритм получает
координаты и объект-приёмник (IRasterTarget) с единственным методом

    set_pixel(x: int, y: int, intensity: float) -> None

и только вызывает этот метод. Никаких функций рисования примитивов здесь нет.

Соглашение о координатах: пиксель (x, y) — квадрат со стороной 1, центр
которого лежит в точке (x, y) целочисленной сетки. Ось X направлена вправо,
ось Y — вверх. Дробные координаты имеют смысл только для алгоритма Ву.
"""
from math import floor, sqrt
from typing import Iterable, List, Optional, Protocol, Tuple

Coeffs = Tuple[int, int, int, int, int, int]  # A, B, C, D, E, F


class IRasterTarget(Protocol):
    """Приёмник пикселей: единственная операция — установить пиксель."""

    def set_pixel(self, x: int, y: int, intensity: float = 1.0) -> None:
        ...


def _round_half_up(v: float) -> int:
    """Округление «половина вверх»: floor(v + 0.5). Одинаково для любых знаков."""
    return floor(v + 0.5)


# ---------------------------------------------------------------------------
# 1. Пошаговый алгоритм (по уравнению прямой y = k x + b)
# ---------------------------------------------------------------------------
def step_line(target: IRasterTarget, x0: int, y0: int, x1: int, y1: int) -> None:
    """
    Пошаговый алгоритм. Ведущей выбирается ось с большим приращением:
    если |dx| >= |dy|, то для каждого целого x вычисляется y = k·x + b,
    иначе для каждого целого y вычисляется x = k'·y + b' (k' = dx/dy).
    Так корректно обрабатываются все 8 октантов, вертикали и точка.
    """
    plot = target.set_pixel
    dx = x1 - x0
    dy = y1 - y0
    if dx == 0 and dy == 0:
        plot(x0, y0, 1.0)
        return
    if abs(dx) >= abs(dy):
        k = dy / dx
        b = y0 - k * x0
        step = 1 if dx > 0 else -1
        for x in range(x0, x1 + step, step):
            plot(x, floor(k * x + b + 0.5), 1.0)
    else:
        k = dx / dy
        b = x0 - k * y0
        step = 1 if dy > 0 else -1
        for y in range(y0, y1 + step, step):
            plot(floor(k * y + b + 0.5), y, 1.0)


# ---------------------------------------------------------------------------
# 2. ЦДА (цифровой дифференциальный анализатор)
# ---------------------------------------------------------------------------
def dda_line(target: IRasterTarget, x0: int, y0: int, x1: int, y1: int) -> None:
    """
    ЦДА: число шагов L = max(|dx|, |dy|), приращения xinc = dx/L, yinc = dy/L
    (одно из них равно ±1). На каждом шаге к координатам прибавляются приращения,
    а на экран выводится округлённая точка. Ведущая ось выбирается автоматически,
    поэтому алгоритм работает во всех 8 октантах.
    """
    plot = target.set_pixel
    dx = x1 - x0
    dy = y1 - y0
    length = max(abs(dx), abs(dy))
    if length == 0:
        plot(x0, y0, 1.0)
        return
    xinc = dx / length
    yinc = dy / length
    x = float(x0)
    y = float(y0)
    for _ in range(length + 1):
        plot(floor(x + 0.5), floor(y + 0.5), 1.0)
        x += xinc
        y += yinc


# ---------------------------------------------------------------------------
# 3. Алгоритм Брезенхема для отрезка (обобщённый, все 8 октантов)
# ---------------------------------------------------------------------------
def bresenham_line(target: IRasterTarget, x0: int, y0: int, x1: int, y1: int) -> None:
    """
    Целочисленный алгоритм Брезенхема. Обобщение на все октанты выполнено
    «перестановкой ролей осей» без дублирования кода:

      * dx = |x1 - x0|, dy = |y1 - y0|, sx = sign(x1 - x0), sy = sign(y1 - y0);
      * если dy > dx (крутая линия), ведущей становится ось Y: dx и dy меняются
        местами, а шаг по ведущей оси делается по Y;
      * дальше действует единая схема для 0 <= dy <= dx:
            d0 = 2·dy − dx;  d > 0 → шаг по ведомой оси, d += 2(dy − dx);
            иначе            → d += 2·dy.

    Все величины целые, умножений и дробных чисел в цикле нет.
    """
    plot = target.set_pixel
    dx = x1 - x0
    dy = y1 - y0
    sx = 1 if dx > 0 else -1
    sy = 1 if dy > 0 else -1
    dx = -dx if dx < 0 else dx
    dy = -dy if dy < 0 else dy
    x = x0
    y = y0
    if dy > dx:  # крутая: ведущая ось Y
        d = 2 * dx - dy
        d_up = 2 * (dx - dy)
        d_keep = 2 * dx
        for _ in range(dy + 1):
            plot(x, y, 1.0)
            if d > 0:
                x += sx
                d += d_up
            else:
                d += d_keep
            y += sy
    else:  # пологая (в том числе точка и диагональ): ведущая ось X
        d = 2 * dy - dx
        d_up = 2 * (dy - dx)
        d_keep = 2 * dy
        for _ in range(dx + 1):
            plot(x, y, 1.0)
            if d > 0:
                y += sy
                d += d_up
            else:
                d += d_keep
            x += sx


# ---------------------------------------------------------------------------
# 4. Алгоритм Ву (сглаженный отрезок)
# ---------------------------------------------------------------------------
def wu_line(target: IRasterTarget, x0: float, y0: float, x1: float, y1: float) -> None:
    """
    Алгоритм Ву. Для каждого целого значения ведущей координаты точное значение
    ведомой координаты лежит между центрами двух соседних пикселей; интенсивности
    этих двух пикселей равны 1 − f и f, где f — дробная часть ведомой координаты
    (расстояние от центра нижнего пикселя). Крайние столбцы дополнительно
    умножаются на долю покрытия концом отрезка (xgap).
    Принимает вещественные координаты, работает во всех 8 октантах.
    """
    plot = target.set_pixel
    steep = abs(y1 - y0) > abs(x1 - x0)
    if steep:
        x0, y0 = y0, x0
        x1, y1 = y1, x1
    if x0 > x1:
        x0, x1 = x1, x0
        y0, y1 = y1, y0
    dx = x1 - x0
    dy = y1 - y0
    gradient = 1.0 if dx == 0.0 else dy / dx

    # --- начальная точка ---
    xend = floor(x0 + 0.5)
    yend = y0 + gradient * (xend - x0)
    xgap = 1.0 - ((x0 + 0.5) - floor(x0 + 0.5))      # rfpart(x0 + 0.5)
    xpxl1 = xend
    ypxl1 = floor(yend)
    f = yend - ypxl1
    if steep:
        plot(ypxl1, xpxl1, (1.0 - f) * xgap)
        plot(ypxl1 + 1, xpxl1, f * xgap)
    else:
        plot(xpxl1, ypxl1, (1.0 - f) * xgap)
        plot(xpxl1, ypxl1 + 1, f * xgap)
    intery = yend + gradient

    # --- конечная точка ---
    xend = floor(x1 + 0.5)
    yend = y1 + gradient * (xend - x1)
    xgap = (x1 + 0.5) - floor(x1 + 0.5)               # fpart(x1 + 0.5)
    xpxl2 = xend
    ypxl2 = floor(yend)
    f2 = yend - ypxl2
    if steep:
        plot(ypxl2, xpxl2, (1.0 - f2) * xgap)
        plot(ypxl2 + 1, xpxl2, f2 * xgap)
    else:
        plot(xpxl2, ypxl2, (1.0 - f2) * xgap)
        plot(xpxl2, ypxl2 + 1, f2 * xgap)

    # --- тело отрезка ---
    if steep:
        for x in range(xpxl1 + 1, xpxl2):
            iy = floor(intery)
            fr = intery - iy
            plot(iy, x, 1.0 - fr)
            plot(iy + 1, x, fr)
            intery += gradient
    else:
        for x in range(xpxl1 + 1, xpxl2):
            iy = floor(intery)
            fr = intery - iy
            plot(x, iy, 1.0 - fr)
            plot(x, iy + 1, fr)
            intery += gradient


# ---------------------------------------------------------------------------
# 5. Алгоритм Брезенхема для окружности (средняя точка, 8-кратная симметрия)
# ---------------------------------------------------------------------------
def bresenham_circle(target: IRasterTarget, cx: int, cy: int, r: int) -> None:
    """
    Окружность алгоритмом Брезенхема (метод средней точки).
    Вычисляется только октант 0° ≤ φ ≤ 45° (x от 0 до y), остальные семь
    получаются симметрией относительно осей и диагоналей: всего 8 точек на шаг.

        d0 = 1 − r;   d < 0 → (x+1, y),   d += 2x + 3
                      d ≥ 0 → (x+1, y−1), d += 2(x − y) + 5
    """
    plot = target.set_pixel
    if r < 0:
        r = -r
    x = 0
    y = r
    d = 1 - r
    while x <= y:
        plot(cx + x, cy + y, 1.0)
        plot(cx - x, cy + y, 1.0)
        plot(cx + x, cy - y, 1.0)
        plot(cx - x, cy - y, 1.0)
        plot(cx + y, cy + x, 1.0)
        plot(cx - y, cy + x, 1.0)
        plot(cx + y, cy - x, 1.0)
        plot(cx - y, cy - x, 1.0)
        if d < 0:
            d += 2 * x + 3
        else:
            d += 2 * (x - y) + 5
            y -= 1
        x += 1


# ---------------------------------------------------------------------------
# 6. Алгоритм Кастла — Питвея: целочисленная трассировка конических сечений
# ---------------------------------------------------------------------------
def conic_value(c: Coeffs, x: int, y: int) -> int:
    """Значение F(x, y) = A x² + B xy + C y² + D x + E y + F (целое)."""
    a, b, cc, d, e, f = c
    return a * x * x + b * x * y + cc * y * y + d * x + e * y + f


def _sign(v: int) -> int:
    return (v > 0) - (v < 0)


def conic_trace(
    c: Coeffs,
    start: Tuple[int, int],
    orient: int = 1,
    bounds: Optional[Tuple[int, int, int, int]] = None,
    max_steps: int = 400000,
) -> Tuple[List[Tuple[int, int]], str]:
    """
    Трассировка пикселей кривой F(x, y) = 0 с целыми коэффициентами A..F.

    На каждом шаге определяется направление касательной t = orient·(−F_y, F_x)
    и октант: ведущая ось — та, вдоль которой |t| больше. Двумя кандидатами
    для следующего пикселя являются шаг вдоль ведущей оси (P1) и диагональный
    шаг (P2). Выбор делается по знаку G = 4·F(M), где M — середина отрезка P1P2;
    знак сравнивается с направлением роста F в сторону P2. Значения F, F_x, F_y
    обновляются инкрементально, только целочисленными сложениями.

    Возвращает (список пикселей, причина остановки):
      'closed'  — кривая замкнулась (повторный пиксель),
      'bounds'  — трасса вышла за прямоугольник bounds,
      'steps'   — достигнут предел шагов,
      'singular'— особая точка (градиент равен нулю).
    """
    a, b, cc, d, e, f0 = c
    x, y = start
    fv = conic_value(c, x, y)
    fx = 2 * a * x + b * y + d
    fy = b * x + 2 * cc * y + e
    path = [(x, y)]
    seen = {(x, y)}
    reason = "steps"
    for _ in range(max_steps):
        tx = -fy * orient
        ty = fx * orient
        if tx == 0 and ty == 0:
            reason = "singular"
            break
        if abs(tx) >= abs(ty):               # ведущая ось X
            m1x = 1 if tx > 0 else -1
            m1y = 0
            if ty != 0:
                my = 1 if ty > 0 else -1
            else:                            # касательная горизонтальна: знак по кривизне
                my = -_sign((fv + a) * (fy + b * m1x))
            m2x, m2y = m1x, my
            minx, miny = 0, my
        else:                                # ведущая ось Y
            m1x = 0
            m1y = 1 if ty > 0 else -1
            if tx != 0:
                mx = 1 if tx > 0 else -1
            else:
                mx = -_sign((fv + cc) * (fx + b * m1y))
            m2x, m2y = mx, m1y
            minx, miny = mx, 0
        # середина P1P2 (в удвоенных координатах относительно текущей точки)
        s = m1x + m2x
        t = m1y + m2y
        g = 4 * fv + 2 * (fx * s + fy * t) + a * s * s + b * s * t + cc * t * t
        sigma = _sign(fx * minx + fy * miny)
        if sigma == 0 or minx == 0 and miny == 0:
            dxs, dys = m1x, m1y              # поправки нет: идём по ведущей оси
        elif _sign(g) * sigma > 0:
            dxs, dys = m1x, m1y              # кривая ближе к P1
        else:
            dxs, dys = m2x, m2y              # кривая ближе к P2
        # инкрементальное обновление F, Fx, Fy
        fv += fx * dxs + fy * dys + a * dxs * dxs + b * dxs * dys + cc * dys * dys
        fx += 2 * a * dxs + b * dys
        fy += b * dxs + 2 * cc * dys
        x += dxs
        y += dys
        if (x, y) in seen:
            reason = "closed"
            break
        if bounds is not None and not (bounds[0] <= x <= bounds[2] and bounds[1] <= y <= bounds[3]):
            reason = "bounds"
            break
        seen.add((x, y))
        path.append((x, y))
    return path, reason


def conic_distance(c: Coeffs, x: float, y: float) -> float:
    """
    Расстояние от точки до кривой F = 0 вдоль направления градиента (вещественный
    диагностический расчёт; в самих алгоритмах не используется). Решается
    квадратное уравнение F + |∇F|·s + Q·s² = 0 относительно s, берётся корень
    с наименьшим модулем; если вещественных корней нет — оценка |F|/|∇F|.
    """
    a, b, cc, d, e, f = c
    fv = a * x * x + b * x * y + cc * y * y + d * x + e * y + f
    fx = 2 * a * x + b * y + d
    fy = b * x + 2 * cc * y + e
    g = sqrt(fx * fx + fy * fy)
    if g == 0.0:
        return float("inf")
    nx, ny = fx / g, fy / g
    q = a * nx * nx + b * nx * ny + cc * ny * ny
    if abs(q) < 1e-12:
        return abs(fv) / g
    disc = g * g - 4.0 * q * fv
    if disc < 0.0:
        return abs(fv) / g
    r = sqrt(disc)
    s1 = (-g + r) / (2.0 * q)
    s2 = (-g - r) / (2.0 * q)
    return min(abs(s1), abs(s2))


def conic_snap(c: Coeffs, x: int, y: int, radius: int = 3) -> Tuple[int, int]:
    """Пиксель вблизи (x, y), ближайший к кривой (при равенстве — ближайший к самой точке)."""
    best = None
    best_key = None
    for yy in range(y - radius, y + radius + 1):
        for xx in range(x - radius, x + radius + 1):
            dist = conic_distance(c, xx, yy)
            key = (round(dist, 6), (xx - x) ** 2 + (yy - y) ** 2)
            if best_key is None or key < best_key:
                best_key = key
                best = (xx, yy)
    return best if best is not None else (x, y)


def castle_pitteway(
    target: IRasterTarget,
    c: Coeffs,
    start: Tuple[int, int],
    orient: int = 1,
    bounds: Optional[Tuple[int, int, int, int]] = None,
    stop_at: Optional[Tuple[int, int]] = None,
    both_ways: bool = True,
    max_steps: int = 400000,
) -> int:
    """
    Рисует дугу/кривую второго порядка. Если кривая не замкнулась, а вышла за
    границы bounds, трасса дополнительно прокладывается в обратную сторону.
    stop_at — конечная точка дуги: трасса обрезается на ближайшем к ней пикселе.
    Возвращает число установленных пикселей.
    """
    plot = target.set_pixel
    path, reason = conic_trace(c, start, orient, bounds, max_steps)
    if stop_at is not None:
        ex, ey = stop_at
        best_i = min(range(len(path)), key=lambda i: (path[i][0] - ex) ** 2 + (path[i][1] - ey) ** 2)
        path = path[: best_i + 1]
    elif both_ways and reason in ("bounds", "singular", "steps"):
        back, _ = conic_trace(c, start, -orient, bounds, max_steps)
        path = list(reversed(back[1:])) + path
    for px, py in path:
        plot(px, py, 1.0)
    return len(path)


# ---------------------------------------------------------------------------
# Построение коэффициентов типовых кривых с целыми параметрами
# ---------------------------------------------------------------------------
def ellipse_coeffs(cx: int, cy: int, a: int, b: int) -> Coeffs:
    """(x−cx)²/a² + (y−cy)²/b² = 1  →  b²x² + a²y² − 2b²cx·x − 2a²cy·y + (b²cx² + a²cy² − a²b²) = 0."""
    a2, b2 = a * a, b * b
    return (b2, 0, a2, -2 * b2 * cx, -2 * a2 * cy, b2 * cx * cx + a2 * cy * cy - a2 * b2)


def hyperbola_coeffs(cx: int, cy: int, a: int, b: int, horizontal: bool = True) -> Coeffs:
    """Гипербола (x−cx)²/a² − (y−cy)²/b² = 1 (горизонтальная) или с обратным знаком (вертикальная)."""
    a2, b2 = a * a, b * b
    if horizontal:   # b²(x−cx)² − a²(y−cy)² = a²b²
        return (b2, 0, -a2, -2 * b2 * cx, 2 * a2 * cy, b2 * cx * cx - a2 * cy * cy - a2 * b2)
    # (y−cy)²/a² − (x−cx)²/b² = 1  →  −a²(x−cx)² + b²(y−cy)² = a²b²
    return (-a2, 0, b2, 2 * a2 * cx, -2 * b2 * cy, -a2 * cx * cx + b2 * cy * cy - a2 * b2)


def parabola_coeffs(vx: int, vy: int, p: int, vertical: bool = True) -> Coeffs:
    """(x−vx)² = 2p(y−vy) (ось вертикальна) или (y−vy)² = 2p(x−vx) (ось горизонтальна)."""
    if vertical:
        return (1, 0, 0, -2 * vx, -2 * p, vx * vx + 2 * p * vy)
    return (0, 0, 1, -2 * p, -2 * vy, vy * vy + 2 * p * vx)


# ---------------------------------------------------------------------------
# Реестр алгоритмов (для бенчмарка и интерфейса)
# ---------------------------------------------------------------------------
LINE_ALGORITHMS = {
    "step": step_line,
    "dda": dda_line,
    "bresenham": bresenham_line,
    "wu": wu_line,
}
CIRCLE_ALGORITHMS = {
    "bresenham_circle": bresenham_circle,
}


def steps_of_line(x0: int, y0: int, x1: int, y1: int) -> int:
    """Число шагов цикла отрезка (для пересчёта времени на один шаг)."""
    return max(abs(x1 - x0), abs(y1 - y0)) + 1
