import math
import random
import sys
import time
from fractions import Fraction

import numpy as np

import cases
import datasets
import poly_clip
import seg_clip
import spatial
from geometry import (EPS, Ops, eq, ge, gt, is_zero, le, lt, on_boundary, point_in_polygon,
                      point_in_rings, signed_area, window_polygon)


def exact_clip(seg, win):
    x1, y1, x2, y2 = (Fraction(v) for v in seg)
    xmin, ymin, xmax, ymax = (Fraction(v) for v in win)
    dx = x2 - x1
    dy = y2 - y1
    t0 = Fraction(0)
    t1 = Fraction(1)
    for p, q in ((-dx, x1 - xmin), (dx, xmax - x1), (-dy, y1 - ymin), (dy, ymax - y1)):
        if p == 0:
            if q < 0:
                return None
            continue
        r = q / p
        if p < 0:
            if r > t1:
                return None
            if r > t0:
                t0 = r
        else:
            if r < t0:
                return None
            if r < t1:
                t1 = r
    if t0 > t1:
        return None
    return (float(x1 + t0 * dx), float(y1 + t0 * dy), float(x1 + t1 * dx), float(y1 + t1 * dy))


def _close(a, b, tol=1e-5):
    return all(abs(p - q) <= tol for p, q in zip(a, b))


def _same(r, exp, tol=1e-5):
    if exp is None:
        return r is None
    if r is None:
        return False
    got = tuple(r[1:])
    return _close(got, exp, tol) or _close(got, (exp[2], exp[3], exp[0], exp[1]), tol)


def _algs(win):
    edges = seg_clip.prepare_convex(window_polygon(win))
    algs = dict(seg_clip.ALGORITHMS)
    algs["Сайрус–Бек"] = lambda x1, y1, x2, y2, w, o: seg_clip.cyrus_beck(x1, y1, x2, y2, edges, o)
    return algs


def test_epsilon():
    ok = (eq(1.0, 1.0 + 5e-8) and not eq(1.0, 1.0 + 2e-7) and lt(0.0, 1e-6) and not lt(0.0, 5e-8)
          and gt(1e-6, 0.0) and not gt(5e-8, 0.0) and le(5e-8, 0.0) and ge(-5e-8, 0.0)
          and is_zero(9e-8) and not is_zero(2e-7) and (0.1 + 0.2) != 0.3 and eq(0.1 + 0.2, 0.3))
    return [("ε-сравнения (ε = 1e-7)", ok, "eq/lt/gt/le/ge/is_zero и случай 0,1 + 0,2 ≠ 0,3")]


def test_segments_random():
    rng = random.Random(5)
    win = (0.0, 0.0, 10.0, 10.0)
    algs = _algs(win)
    out = []
    for kind in ("вещественные", "целочисленная сетка"):
        bad = {k: 0 for k in algs}
        total = 3000
        for _ in range(total):
            if kind == "вещественные":
                s = tuple(rng.uniform(-8, 18) for _ in range(4))
            else:
                s = tuple(float(rng.randint(-3, 13)) for _ in range(4))
            exp = exact_clip(s, win)
            for k, fn in algs.items():
                if not _same(fn(s[0], s[1], s[2], s[3], win, Ops()), exp):
                    bad[k] += 1
        for k in algs:
            out.append((f"Отсечение отрезков, {kind}: {k}", bad[k] == 0, f"{total} отрезков, расхождений с точной арифметикой: {bad[k]}"))
    return out


def test_segment_cases():
    out = []
    algs = _algs(cases.WINDOW)
    for k, fn in algs.items():
        bad = []
        for name, marker, seg, exp in cases.SEGMENT_CASES:
            if not _same(fn(seg[0], seg[1], seg[2], seg[3], cases.WINDOW, Ops()), exp):
                bad.append(name)
        out.append((f"Вырожденные случаи отрезков: {k}", not bad, f"{len(cases.SEGMENT_CASES)} кейсов, ошибок: {len(bad)} {bad[:2]}"))
    return out


def test_direction_symmetry():
    rng = random.Random(9)
    win = (0.0, 0.0, 10.0, 10.0)
    algs = _algs(win)
    bad = 0
    for _ in range(1500):
        s = tuple(rng.uniform(-8, 18) for _ in range(4))
        for fn in algs.values():
            a = fn(s[0], s[1], s[2], s[3], win, Ops())
            b = fn(s[2], s[3], s[0], s[1], win, Ops())
            if (a is None) != (b is None):
                bad += 1
            elif a is not None and not _close(a[1:], (b[3], b[4], b[1], b[2])):
                bad += 1
    return [("Симметрия: отрезок AB и BA", bad == 0, f"1500 отрезков × 4 алгоритма, расхождений: {bad}")]


def test_ops_counters():
    rng = random.Random(11)
    win = (0.0, 0.0, 100.0, 100.0)
    sc, lb = Ops(), Ops()
    n = 5000
    for _ in range(n):
        s = tuple(rng.uniform(-60, 160) for _ in range(4))
        seg_clip.cohen_sutherland(*s, win, sc)
        seg_clip.liang_barsky(*s, win, lb)
    ok = lb.div <= 4 * n and sc.mul + sc.div > 0 and lb.mul + lb.div > 0
    return [("Счётчики операций", ok, f"на отрезок: Сазерленд–Коэн ×/÷ = {(sc.mul + sc.div) / n:.2f}, Лианг–Барски ×/÷ = {(lb.mul + lb.div) / n:.2f}")]


def _random_convex(rng, n=7, r=6.0, cx=5.0, cy=5.0):
    angs = sorted(rng.uniform(0, 2 * math.pi) for _ in range(n))
    pts = [(cx + r * rng.uniform(0.6, 1.0) * math.cos(a), cy + r * rng.uniform(0.6, 1.0) * math.sin(a)) for a in angs]
    hull = _hull(pts)
    return hull


def _hull(pts):
    pts = sorted(set(pts))

    def half(seq):
        h = []
        for p in seq:
            while len(h) >= 2 and (h[-1][0] - h[-2][0]) * (p[1] - h[-2][1]) - (h[-1][1] - h[-2][1]) * (p[0] - h[-2][0]) <= 0:
                h.pop()
            h.append(p)
        return h

    lo = half(pts)
    up = half(reversed(pts))
    return lo[:-1] + up[:-1]


def test_convex_polygons():
    rng = random.Random(3)
    bad = 0
    area_bad = 0
    for _ in range(300):
        subj = _random_convex(rng, 8, rng.uniform(3, 8), rng.uniform(2, 8), rng.uniform(2, 8))
        if len(subj) < 3:
            continue
        x0, y0 = rng.uniform(0, 6), rng.uniform(0, 6)
        win = window_polygon((x0, y0, x0 + rng.uniform(2, 8), y0 + rng.uniform(2, 8)))
        a = poly_clip.sutherland_hodgman(subj, win)
        b, _ = poly_clip.weiler_atherton_checked([subj], win)
        area_a = abs(signed_area(a)) if a else 0.0
        area_b = poly_clip.result_area(b)
        if abs(area_a - area_b) > 1e-6:
            area_bad += 1
        for _ in range(60):
            pt = (rng.uniform(-3, 14), rng.uniform(-3, 14))
            if on_boundary(pt, subj, 1e-3) or on_boundary(pt, win, 1e-3):
                continue
            exp = point_in_polygon(pt, subj) and point_in_polygon(pt, win)
            got = point_in_polygon(pt, a) if a else False
            if exp != got:
                bad += 1
    return [("Сазерленд–Ходжман: выпуклые фигуры", bad == 0 and area_bad == 0, f"300 пар; ошибок точек: {bad}; расхождений площади с Вейлером–Атертоном: {area_bad}")]


def test_polygon_cases():
    out = []
    bad = []
    fb = 0
    for c in cases.POLYGON_CASES:
        res, used = poly_clip.weiler_atherton_checked(c["rings"], window_polygon(c["win"]))
        fb += 1 if used else 0
        holes = sum(len(i["holes"]) for i in res)
        area = poly_clip.result_area(res)
        ok = len(res) == c["parts"] and holes == c["holes"] and (c["area"] is None or abs(area - c["area"]) < 1e-6)
        if not ok:
            bad.append(c["name"])
    out.append(("Вейлер–Атертон: вырожденные случаи и особые формы", not bad,
                f"{len(cases.POLYGON_CASES)} кейсов, ошибок: {len(bad)} {bad[:2]}; запасной путь использован: {fb}"))
    bad = []
    for c in cases.CONVEX_POLYGON_CASES:
        r = poly_clip.sutherland_hodgman(c["subject"], c["clip"])
        ref, _ = poly_clip.weiler_atherton_checked([c["subject"]], c["clip"])
        if not r or abs(abs(signed_area(r)) - poly_clip.result_area(ref)) > 1e-6:
            bad.append(c["name"])
    out.append(("Сазерленд–Ходжман: выпуклые кейсы", not bad, f"{len(cases.CONVEX_POLYGON_CASES)} кейсов, ошибок: {len(bad)}"))
    return out


def test_weiler_random():
    out = []
    for nr in (1, 2, 3):
        rng = random.Random(70 + nr)
        bad = 0
        pts_total = 0
        exc = 0
        fb = 0
        for _ in range(700):
            rings = [[(rng.randint(-4, 4), rng.randint(-4, 4)) for _ in range(rng.randint(3, 7))] for _ in range(nr)]
            if rng.random() < 0.7:
                x0, y0 = rng.randint(-4, 2), rng.randint(-4, 2)
                win = window_polygon((x0, y0, x0 + rng.randint(1, 5), y0 + rng.randint(1, 5)))
            else:
                win = [(-3, 0), (-1, -3), (2, -3), (4, 0), (2, 3), (-1, 3)]
            try:
                res, used = poly_clip.weiler_atherton_checked(rings, win)
            except Exception:
                exc += 1
                continue
            fb += 1 if used else 0
            allb = list(rings) + [win] + [i["shell"] for i in res] + [h for i in res for h in i["holes"]]
            wrong = 0
            for _ in range(80):
                pt = (rng.uniform(-6, 6), rng.uniform(-6, 6))
                if any(on_boundary(pt, p, 2e-4) for p in allb):
                    continue
                pts_total += 1
                exp = point_in_rings(pt, rings) and point_in_polygon(pt, win)
                if exp != poly_clip.result_contains(res, pt):
                    wrong += 1
            bad += 1 if wrong else 0
        out.append((f"Вейлер–Атертон, случайные многоугольники ({nr} контур.)",
                    bad == 0 and exc == 0, f"700 сцен, {pts_total} проверенных точек; неверных сцен: {bad}; исключений: {exc}; запасной путь: {fb}"))
    return out


def test_quadtree():
    out = []
    for dist in ("равномерная", "кластеры", "смешанная"):
        seg = spatial.SegmentSet(*datasets.GENERATORS[dist](100_000, seed=4))
        rng = np.random.default_rng(8)
        wins = [(float(a), float(b), float(a) + float(s), float(b) + float(s)) for a, b, s in
                zip(rng.uniform(-50, 950, 25), rng.uniform(-50, 950, 25), rng.uniform(1, 400, 25))]
        wins += [(-100.0, -100.0, 1100.0, 1100.0), (500.0, 500.0, 500.0, 500.0), (2000.0, 2000.0, 2100.0, 2100.0),
                 (0.0, 0.0, 1000.0, 0.0), (300.0, 300.0, 300.0, 700.0)]
        bad = 0
        for d in (0, 1, 3, 6, 9):
            tree = spatial.QuadTree(seg, d)
            for w in wins:
                if not spatial.results_equal(tree.query(w), seg.brute_force(w)):
                    bad += 1
                if not spatial.results_equal(tree.query(w, use_prefilter=False), seg.brute_force(w)):
                    bad += 1
                if not spatial.results_equal(seg.prefilter(w), seg.brute_force(w)):
                    bad += 1
        out.append((f"Quadtree и AABB = полный перебор, «{dist}»", bad == 0, f"100 000 отрезков, 5 глубин × {len(wins)} окон; расхождений: {bad}"))
    return out


def test_bitmasks():
    rng = np.random.default_rng(2)
    win = (10.0, 20.0, 60.0, 70.0)
    x = rng.uniform(-20, 100, 20000)
    y = rng.uniform(-20, 100, 20000)
    x[:5] = (10.0, 60.0, 10.0, 60.0, 35.0)
    y[:5] = (20.0, 70.0, 70.0, 20.0, 45.0)
    c = spatial.outcodes(x, y, win)
    bad = 0
    for i in range(x.size):
        code = 0
        if x[i] < win[0] - EPS:
            code |= 1
        elif x[i] > win[2] + EPS:
            code |= 2
        if y[i] < win[1] - EPS:
            code |= 4
        elif y[i] > win[3] + EPS:
            code |= 8
        if code != int(c[i]):
            bad += 1
    return [("AABB на битовых масках (4 бита)", bad == 0, f"20 000 точек, включая вершины окна; расхождений со скалярным кодом: {bad}")]


def test_file_format():
    text = "3\n0 0 10 10\n-5 5 15 5\n2,5 3,5 7 1\n0 0 10 10\n"
    segs, win = datasets.parse_segments_text(text)
    back, win2 = datasets.parse_segments_text(datasets.format_segments_text(segs, win))
    ok = len(segs) == 3 and win == (0.0, 0.0, 10.0, 10.0) and back == segs and win2 == win and segs[2][0] == 2.5
    return [("Формат входного файла", ok, "n, n строк X1 Y1 X2 Y2, окно Xmin Ymin Xmax Ymax; запятая как разделитель; запись и чтение")]


def run_all(progress=None):
    groups = [test_epsilon, test_segments_random, test_segment_cases, test_direction_symmetry, test_ops_counters,
              test_convex_polygons, test_polygon_cases, test_weiler_random, test_quadtree, test_bitmasks, test_file_format]
    res = []
    for i, g in enumerate(groups):
        t0 = time.perf_counter()
        try:
            part = g()
        except Exception as e:
            part = [(g.__name__, False, f"исключение: {e!r}")]
        dt = time.perf_counter() - t0
        res.extend((n, ok, f"{d}  [{dt:.1f} с]") for n, ok, d in part)
        if progress:
            progress((i + 1) / len(groups), g.__name__)
    return res


def format_report(res):
    lines = []
    for n, ok, d in res:
        lines.append(f"[{'OK ' if ok else 'ОШИБКА'}] {n}\n         {d}")
    passed = sum(1 for _, ok, _ in res if ok)
    lines.append("")
    lines.append(f"Итого: {passed} из {len(res)} проверок пройдено")
    return "\n".join(lines)


if __name__ == "__main__":
    r = run_all()
    print(format_report(r))
    sys.exit(0 if all(ok for _, ok, _ in r) else 1)
