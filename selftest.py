# -*- coding: utf-8 -*-
"""
Самопроверка алгоритмов (без интерфейса).

Каждый алгоритм проверяется не «на глаз», а по определению: отклонение
каждого пикселя от идеальной прямой/окружности/кривой, отсутствие пропусков и
дублей, корректность во всех 8 октантах. Запуск:  python selftest.py
"""
import math
import random
import sys
from typing import Callable, List, Tuple

import raster_engine as eng
from virtual_grid import VirtualGrid

Result = Tuple[str, bool, str]


def _draw(fn: Callable, *args) -> VirtualGrid:
    g = VirtualGrid(401, 401)
    fn(g, *args)
    return g


def octant_of(dx: int, dy: int) -> int:
    """Номер октанта 0..7 по направлению (dx, dy); 0 — угол от 0° до 45° и далее против часовой."""
    ang = math.atan2(dy, dx) % (2 * math.pi)
    return int(ang // (math.pi / 4)) % 8


def check_line(fn: Callable, x0: int, y0: int, x1: int, y1: int) -> str:
    """Возвращает '' если отрезок корректен, иначе описание ошибки."""
    g = _draw(fn, x0, y0, x1, y1)
    pts = sorted(g.filled_set())
    dx, dy = x1 - x0, y1 - y0
    major = max(abs(dx), abs(dy))
    if len(pts) != major + 1:
        return f"число пикселей {len(pts)} != {major + 1}"
    if (x0, y0) not in pts or (x1, y1) not in pts:
        return "в растре нет конечной или начальной точки"
    # отклонение от идеальной прямой вдоль ведомой оси
    for (x, y) in pts:
        if abs(dx) >= abs(dy):
            exact = y0 + (x - x0) * dy / dx if dx else y0
            if abs(exact - y) > 0.5 + 1e-9:
                return f"пиксель {(x, y)} дальше 0.5 от прямой"
        else:
            exact = x0 + (y - y0) * dx / dy
            if abs(exact - x) > 0.5 + 1e-9:
                return f"пиксель {(x, y)} дальше 0.5 от прямой"
    # 8-связность и отсутствие пропусков по ведущей оси
    key = 0 if abs(dx) >= abs(dy) else 1
    cols = {}
    for p in pts:
        cols.setdefault(p[key], []).append(p)
    if any(len(v) != 1 for v in cols.values()):
        return "на одно значение ведущей координаты приходится не один пиксель"
    return ""


def test_lines_all_octants() -> List[Result]:
    rnd = random.Random(7)
    out: List[Result] = []
    special = [(0, 0, 0, 0), (0, 0, 10, 0), (0, 0, -10, 0), (0, 0, 0, 10), (0, 0, 0, -10),
               (0, 0, 10, 10), (0, 0, -10, 10), (0, 0, 10, -10), (0, 0, -10, -10), (3, 4, 3, 4)]
    cases = list(special)
    for _ in range(2500):
        cases.append((rnd.randint(-90, 90), rnd.randint(-90, 90), rnd.randint(-90, 90), rnd.randint(-90, 90)))
    # лучи «солнца» по всем углам
    for deg in range(0, 360, 3):
        a = math.radians(deg)
        cases.append((0, 0, round(80 * math.cos(a)), round(80 * math.sin(a))))
    names = {"step": "Пошаговый", "dda": "ЦДА", "bresenham": "Брезенхем (линия)"}
    for key, title in names.items():
        fn = eng.LINE_ALGORITHMS[key]
        bad = []
        octs = set()
        for c in cases:
            err = check_line(fn, *c)
            octs.add(octant_of(c[2] - c[0], c[3] - c[1]))
            if err:
                bad.append((c, err))
        ok = not bad and len(octs) == 8
        det = f"{len(cases)} отрезков, октантов охвачено: {len(octs)}/8"
        if bad:
            det += f"; ошибок: {len(bad)}, первая: {bad[0]}"
        out.append((f"{title}: корректность во всех 8 октантах", ok, det))
    return out


def test_line_agreement() -> List[Result]:
    """ЦДА, пошаговый и Брезенхем могут расходиться только в точках, где ровно 0.5."""
    rnd = random.Random(11)
    total = diff = non_tie = 0
    for _ in range(3000):
        x0, y0, x1, y1 = (rnd.randint(-60, 60) for _ in range(4))
        a = _draw(eng.bresenham_line, x0, y0, x1, y1).filled_set()
        b = _draw(eng.dda_line, x0, y0, x1, y1).filled_set()
        c = _draw(eng.step_line, x0, y0, x1, y1).filled_set()
        dx, dy = x1 - x0, y1 - y0
        major, minor = (abs(dx), abs(dy)) if abs(dx) >= abs(dy) else (abs(dy), abs(dx))
        has_tie = major > 0 and any((2 * i * minor) % (2 * major) == major for i in range(major + 1))
        total += 1
        if a != b or a != c:
            diff += 1
            if not has_tie:
                non_tie += 1
    ok = non_tie == 0
    return [("Совпадение ЦДА / пошагового / Брезенхема вне «ничьих» (ровно 0,5)", ok,
             f"{total} отрезков; отличий {diff}, из них без точек-ничьих: {non_tie}")]


def test_wu() -> List[Result]:
    rnd = random.Random(5)
    bad = []
    cases = [(rnd.uniform(-60, 60), rnd.uniform(-60, 60), rnd.uniform(-60, 60), rnd.uniform(-60, 60)) for _ in range(800)]
    cases += [(0.0, 0.0, 40.0, 0.0), (0.0, 0.0, 0.0, 40.0), (0.0, 0.0, 30.0, 30.0), (1.0, 1.0, 9.0, 4.0)]
    for (x0, y0, x1, y1) in cases:
        g = _draw(eng.wu_line, x0, y0, x1, y1)
        pts = list(g.pixels())
        if any(not (0.0 <= v <= 1.0 + 1e-12) for _, _, v in pts):
            bad.append(("интенсивность вне [0;1]", (x0, y0, x1, y1)))
            continue
        steep = abs(y1 - y0) > abs(x1 - x0)
        # группируем по ведущей координате
        cols = {}
        for (x, y, v) in pts:
            cols.setdefault(y if steep else x, []).append((x if steep else y, v))
        a0, b0, a1, b1 = (y0, x0, y1, x1) if steep else (x0, y0, x1, y1)
        if a0 > a1:
            a0, b0, a1, b1 = a1, b1, a0, b0
        grad = (b1 - b0) / (a1 - a0) if a1 != a0 else 1.0
        first, last = math.floor(a0 + 0.5), math.floor(a1 + 0.5)
        for col, items in cols.items():
            if col <= first or col >= last:
                continue  # крайние столбцы дополнительно ослаблены xgap
            s = sum(v for _, v in items)
            exact = b0 + grad * (col - a0)
            centroid = sum(m * v for m, v in items) / s if s else None
            if abs(s - 1.0) > 1e-9 or centroid is None or abs(centroid - exact) > 1e-6:
                bad.append(("сумма/центр масс", (x0, y0, x1, y1, col, s, centroid, exact)))
                break
    ok = not bad
    return [("Алгоритм Ву: сумма интенсивностей столбца = 1, центр масс = точная координата", ok,
             f"{len(cases)} отрезков (вещественные концы, все октанты)" + (f"; ошибка: {bad[0]}" if bad else ""))]


def circle_issues(cx: int, cy: int, r: int) -> str:
    g = _draw(eng.bresenham_circle, cx, cy, r)
    pts = g.filled_set()
    for (x, y) in pts:
        dist = math.hypot(x - cx, y - cy)
        if abs(dist - r) > 0.71:
            return f"пиксель {(x, y)} на расстоянии {dist:.3f} от центра"
        for sx, sy in ((x - cx, y - cy),):
            for (u, v) in ((sy, sx), (-sx, sy), (sx, -sy), (-sx, -sy), (-sy, sx), (sy, -sx), (-sy, -sx)):
                if (cx + u, cy + v) not in pts:
                    return f"нет симметричного пикселя для {(x, y)}"
    # замкнутость: у каждого пикселя ровно >=2 соседа по 8-связности (для r>=1)
    if r >= 2:
        for (x, y) in pts:
            nb = sum(1 for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (dx or dy) and (x + dx, y + dy) in pts)
            if nb < 2:
                return f"разрыв контура у {(x, y)}"
    return ""


def test_circle() -> List[Result]:
    bad = []
    for r in list(range(0, 60)) + [80, 99, 150, 190]:
        err = circle_issues(0, 0, r)
        if err:
            bad.append((r, err))
    bad2 = [(c, circle_issues(*c)) for c in [(5, -7, 13), (-40, 30, 25), (100, 100, 77)] if circle_issues(*c)]
    ok = not bad and not bad2
    return [("Окружность Брезенхема: симметрия, отклонение < 0,71, замкнутость", ok,
             f"радиусы 0…59, 80, 99, 150, 190 и со смещением центра" + (f"; ошибки: {(bad + bad2)[:2]}" if (bad or bad2) else ""))]


def _ellipse_distance(cx, cy, a, b, x, y) -> float:
    """Точное (численное) расстояние от точки до эллипса: сетка по параметру + уточнение."""
    n = 72
    best_t, best_d = 0.0, 1e18
    for k in range(n):
        t = 2 * math.pi * k / n
        d = (cx + a * math.cos(t) - x) ** 2 + (cy + b * math.sin(t) - y) ** 2
        if d < best_d:
            best_d, best_t = d, t
    lo, hi = best_t - math.pi / n, best_t + math.pi / n
    for _ in range(40):
        m1, m2 = lo + (hi - lo) / 3, hi - (hi - lo) / 3
        d1 = (cx + a * math.cos(m1) - x) ** 2 + (cy + b * math.sin(m1) - y) ** 2
        d2 = (cx + a * math.cos(m2) - x) ** 2 + (cy + b * math.sin(m2) - y) ** 2
        if d1 < d2:
            hi = m2
        else:
            lo = m1
    t = (lo + hi) / 2
    return math.sqrt(min(best_d, (cx + a * math.cos(t) - x) ** 2 + (cy + b * math.sin(t) - y) ** 2))


def _path_issues(c, path, tol=0.8, dist_fn=None) -> str:
    for i, (x, y) in enumerate(path):
        dist = dist_fn(x, y) if dist_fn else eng.conic_distance(c, x, y)
        if dist > tol:
            return f"пиксель {(x, y)}: расстояние до кривой {dist:.2f}"
        if i:
            px, py = path[i - 1]
            if max(abs(x - px), abs(y - py)) != 1:
                return f"разрыв/дубль между {path[i - 1]} и {(x, y)}"
    return ""


def test_conics() -> List[Result]:
    rnd = random.Random(3)
    out: List[Result] = []
    bad = []
    n = 0
    for _ in range(150):
        a, b = rnd.randint(2, 60), rnd.randint(2, 60)
        cx, cy = rnd.randint(-30, 30), rnd.randint(-30, 30)
        c = eng.ellipse_coeffs(cx, cy, a, b)
        start = eng.conic_snap(c, cx + a, cy)
        path, reason = eng.conic_trace(c, start, 1, None, 200000)
        err = _path_issues(c, path, 0.75, lambda px, py: _ellipse_distance(cx, cy, a, b, px, py))
        if reason != "closed":
            err = err or f"не замкнулась ({reason})"
        # полнота: плотная выборка кривой должна лежать вблизи трассы
        if not err:
            pset = set(path)
            for k in range(720):
                t = 2 * math.pi * k / 720
                px, py = cx + a * math.cos(t), cy + b * math.sin(t)
                rx, ry = round(px), round(py)
                if not any((rx + i, ry + j) in pset for i in (-1, 0, 1) for j in (-1, 0, 1)):
                    err = f"в трассе нет пикселей рядом с точкой кривой ({px:.2f}, {py:.2f})"
                    break
        n += 1
        if err:
            bad.append(((cx, cy, a, b), err))
    out.append(("Кастл–Питвей: эллипсы (замкнутость, отклонение, полнота)", not bad,
                f"{n} эллипсов с полуосями 2…60" + (f"; ошибка: {bad[0]}" if bad else "")))

    # окружность как частный случай, обе ориентации
    bad = []
    for r in range(1, 70):
        c = eng.ellipse_coeffs(0, 0, r, r)
        for orient in (1, -1):
            path, reason = eng.conic_trace(c, eng.conic_snap(c, r, 0), orient, None, 200000)
            err = _path_issues(c, path) or ("" if reason == "closed" else reason)
            if err:
                bad.append((r, orient, err))
    out.append(("Кастл–Питвей: окружности, обе ориентации обхода", not bad,
                "r = 1…69" + (f"; ошибка: {bad[0]}" if bad else "")))

    # параболы и гиперболы, обрезка по границам
    bad = []
    bnds = (-100, -100, 100, 100)
    cnt = 0
    for _ in range(150):
        p = rnd.randint(1, 30)
        vx, vy = rnd.randint(-20, 20), rnd.randint(-20, 20)
        for vertical in (True, False):
            c = eng.parabola_coeffs(vx, vy, p, vertical)
            path, reason = eng.conic_trace(c, eng.conic_snap(c, vx, vy), 1, bnds)
            back, _ = eng.conic_trace(c, path[0], -1, bnds)
            full = list(reversed(back[1:])) + path
            cnt += 1
            err = _path_issues(c, full, 0.85)
            if not err and len(full) < 5:
                err = "слишком короткая трасса"
            if err:
                bad.append(("парабола", (vx, vy, p, vertical), err))
        a, b = rnd.randint(2, 30), rnd.randint(2, 30)
        cx, cy = rnd.randint(-20, 20), rnd.randint(-20, 20)
        for horizontal in (True, False):
            c = eng.hyperbola_coeffs(cx, cy, a, b, horizontal)
            for sgn in (1, -1):
                sx, sy = (cx + sgn * a, cy) if horizontal else (cx, cy + sgn * a)
                s = eng.conic_snap(c, sx, sy)
                path, reason = eng.conic_trace(c, s, 1, bnds)
                back, _ = eng.conic_trace(c, s, -1, bnds)
                full = list(reversed(back[1:])) + path
                cnt += 1
                err = _path_issues(c, full, 0.85)
                if err:
                    bad.append(("гипербола", (cx, cy, a, b, horizontal, sgn), err))
    out.append(("Кастл–Питвей: параболы и ветви гипербол (обе оси, оба направления)", not bad,
                f"{cnt} кривых" + (f"; ошибка: {bad[0]}" if bad else "")))

    # повёрнутая коника (B != 0)
    bad = []
    for k in range(2, 40):
        c = (1, 1, 1, 0, 0, -k * k)   # x² + xy + y² = k²
        t0 = int(round(k / math.sqrt(3.0)))
        s = eng.conic_snap(c, t0, t0)
        path, reason = eng.conic_trace(c, s, 1, None, 100000)
        err = _path_issues(c, path, 0.85) or ("" if reason == "closed" else reason)
        if err:
            bad.append((k, err))
    out.append(("Кастл–Питвей: повёрнутый эллипс x² + xy + y² = k² (B ≠ 0)", not bad,
                "k = 2…39" + (f"; ошибка: {bad[0]}" if bad else "")))
    return out


def test_grid() -> List[Result]:
    g = VirtualGrid(11, 11)
    g.set_pixel(0, 0, 1.0)
    g.set_pixel(5, 5, 0.5)
    g.set_pixel(6, 0, 1.0)     # вне растра — игнорируется
    g.set_pixel(0, 0, 0.3)     # меньшая интенсивность не затирает
    ok = g.count_filled() == 2 and g.get(0, 0) == 1.0 and g.get(6, 0) == 0.0
    g.clear()
    ok = ok and g.count_filled() == 0 and g.get(5, 5) == 0.0
    a = VirtualGrid(4, 4, accumulate=True)
    for _ in range(3):
        a.set_pixel(-2, -2, 1.0)
    ok = ok and a.get(-2, -2) == 3.0 and a.total_hits() == 3.0
    return [("Виртуальный растр: границы, максимум интенсивности, накопление, сброс", ok, "")]


def run_all() -> List[Result]:
    res: List[Result] = []
    for t in (test_grid, test_lines_all_octants, test_line_agreement, test_wu, test_circle, test_conics):
        res.extend(t())
    return res


def format_report(res: List[Result]) -> str:
    lines = []
    for title, ok, det in res:
        lines.append(("[ OK ] " if ok else "[FAIL] ") + title + (f"\n         {det}" if det else ""))
    passed = sum(1 for _, ok, _ in res if ok)
    lines.append(f"\nИтого: {passed} из {len(res)} проверок пройдено")
    return "\n".join(lines)


if __name__ == "__main__":
    results = run_all()
    print(format_report(results))
    sys.exit(0 if all(ok for _, ok, _ in results) else 1)
