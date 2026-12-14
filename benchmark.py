import gc
import platform
import sys
import time
from dataclasses import asdict, dataclass, field

import numpy as np

import datasets
import seg_clip
from geometry import Ops, window_polygon
from spatial import QuadTree, SegmentSet, results_equal

DIST_NAMES = ("равномерная", "кластеры")


@dataclass
class BenchConfig:
    big_n: int = 500_000
    ops_n: int = 100_000
    extent: float = 1000.0
    max_len: float = 20.0
    window_frac: float = 0.1
    windows: int = 40
    depths: tuple = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10)
    densities: tuple = (50_000, 100_000, 250_000, 500_000, 1_000_000)
    window_fracs: tuple = (0.01, 0.02, 0.05, 0.1, 0.2, 0.4)
    seed: int = 20261124


@dataclass
class BenchResult:
    config: dict = field(default_factory=dict)
    meta: dict = field(default_factory=dict)
    ops: dict = field(default_factory=dict)
    baseline: dict = field(default_factory=dict)
    depth_series: dict = field(default_factory=dict)
    density_series: list = field(default_factory=list)
    window_series: list = field(default_factory=list)
    best_depth: int = 0
    cancelled: bool = False


class Cancelled(Exception):
    pass


def _windows(cfg, frac, rng, k=None):
    k = k or cfg.windows
    s = cfg.extent * frac
    x = rng.uniform(0.0, cfg.extent - s, k)
    y = rng.uniform(0.0, cfg.extent - s, k)
    return [(float(a), float(b), float(a + s), float(b + s)) for a, b in zip(x, y)]


def _time_calls(fn, wins):
    fn(wins[0])
    gc.disable()
    try:
        ts = []
        for w in wins:
            t0 = time.perf_counter()
            fn(w)
            ts.append((time.perf_counter() - t0) * 1000.0)
    finally:
        gc.enable()
    return float(np.mean(ts)), float(np.std(ts))


def _make(dist, n, cfg, seed):
    gen = datasets.GENERATORS[dist]
    extent = (0.0, 0.0, cfg.extent, cfg.extent)
    return SegmentSet(*gen(n, extent=extent, max_len=cfg.max_len, seed=seed))


SCENARIOS = ("смесь (много отбраковок)", "все пересекают окно")


def _scenario_segments(name, n, rng):
    if name == SCENARIOS[0]:
        pts = rng.uniform(-60.0, 160.0, (n, 4))
    else:
        th = rng.uniform(0.0, 2.0 * np.pi, n)
        th2 = th + rng.normal(0.0, 0.2, n)
        r = 300.0
        pts = np.column_stack((50.0 + r * np.cos(th), 50.0 + r * np.sin(th),
                               50.0 - r * np.cos(th2), 50.0 - r * np.sin(th2)))
    return [tuple(map(float, row)) for row in pts]


def ops_experiment(cfg, progress=None, check=None):
    rng = np.random.default_rng(cfg.seed)
    win = (0.0, 0.0, 100.0, 100.0)
    edges = seg_clip.prepare_convex(window_polygon(win))

    def cb(x1, y1, x2, y2, w, o):
        return seg_clip.cyrus_beck(x1, y1, x2, y2, edges, o)

    algs = [
        ("Сазерленд–Коэн", seg_clip.cohen_sutherland),
        ("Лианг–Барски", seg_clip.liang_barsky),
        ("Сайрус–Бек", cb),
        ("Средняя точка", seg_clip.midpoint_clip),
    ]
    out = {}
    k = 0
    for sc in SCENARIOS:
        segs = _scenario_segments(sc, cfg.ops_n, rng)
        out[sc] = {}
        for name, fn in algs:
            if check:
                check()
            ops = Ops()
            gc.disable()
            t0 = time.perf_counter()
            vis = 0
            for s in segs:
                if fn(s[0], s[1], s[2], s[3], win, ops) is not None:
                    vis += 1
            dt = time.perf_counter() - t0
            gc.enable()
            n = len(segs)
            out[sc][name] = dict(time_s=dt, mul=ops.mul, div=ops.div, add=ops.add, cmp=ops.cmp,
                                 mul_per=ops.mul / n, div_per=ops.div / n, add_per=ops.add / n, cmp_per=ops.cmp / n,
                                 md_per=(ops.mul + ops.div) / n, visible=vis, rejected=n - vis, n=n)
            k += 1
            if progress:
                progress(0.02 + 0.08 * k / (len(algs) * len(SCENARIOS)), f"Операции: {name}")
    return out


def run_benchmark(cfg, progress=None, cancel=None):
    res = BenchResult(config=asdict(cfg))
    res.meta = dict(python=sys.version.split()[0], numpy=np.__version__, platform=platform.platform(),
                    cpu=platform.processor() or platform.machine())

    def report(f, text):
        if progress:
            progress(min(max(f, 0.0), 1.0), text)

    def check():
        if cancel and cancel():
            raise Cancelled()

    try:
        report(0.01, "Подсчёт арифметических операций…")
        res.ops = ops_experiment(cfg, report, check)
        rng = np.random.default_rng(cfg.seed + 1)
        wins = _windows(cfg, cfg.window_frac, rng)
        step_total = len(DIST_NAMES) * (len(cfg.depths) + 1)
        done = 0
        for dist in DIST_NAMES:
            check()
            report(0.10 + 0.5 * done / step_total, f"Данные «{dist}»: {cfg.big_n:,} отрезков".replace(",", " "))
            seg = _make(dist, cfg.big_n, cfg, cfg.seed)
            bf, _ = _time_calls(seg.brute_force, wins)
            pf, _ = _time_calls(seg.prefilter, wins)
            vis = float(np.mean([seg.brute_force(w)[0].size for w in wins[:10]]))
            res.baseline[dist] = dict(brute_ms=bf, prefilter_ms=pf, visible=vis)
            done += 1
            rows = []
            for d in cfg.depths:
                check()
                report(0.10 + 0.5 * done / step_total, f"«{dist}», глубина дерева {d}")
                t0 = time.perf_counter()
                tree = QuadTree(seg, d)
                build = time.perf_counter() - t0
                q, qs = _time_calls(tree.query, wins)
                st = tree.last_stats
                vn, cand = [], []
                for w in wins[:10]:
                    tree.query(w)
                    vn.append(tree.last_stats["visited_nodes"])
                    cand.append(tree.last_stats["candidates"])
                ok = results_equal(tree.query(wins[0]), seg.brute_force(wins[0]))
                rows.append(dict(depth=d, build_s=build, query_ms=q, query_std=qs,
                                 visited=float(np.mean(vn)), candidates=float(np.mean(cand)),
                                 memory_mb=tree.memory_bytes() / 1e6, correct=bool(ok),
                                 max_level=int(np.flatnonzero(tree.level_counts)[-1])))
                done += 1
            res.depth_series[dist] = rows
        best = min(res.depth_series[DIST_NAMES[0]], key=lambda r: r["query_ms"])
        res.best_depth = best["depth"]
        for k, n in enumerate(cfg.densities):
            check()
            report(0.62 + 0.25 * k / len(cfg.densities), f"Плотность: {n:,} отрезков".replace(",", " "))
            seg = _make("равномерная", n, cfg, cfg.seed + 2)
            tree = QuadTree(seg, res.best_depth)
            b, _ = _time_calls(seg.brute_force, wins)
            p, _ = _time_calls(seg.prefilter, wins)
            t, _ = _time_calls(tree.query, wins)
            res.density_series.append(dict(n=n, density=n / (cfg.extent ** 2) * 1e4, brute_ms=b, prefilter_ms=p, tree_ms=t))
        seg = _make("кластеры", cfg.big_n, cfg, cfg.seed)
        tree = QuadTree(seg, res.best_depth)
        for k, fr in enumerate(cfg.window_fracs):
            check()
            report(0.88 + 0.1 * k / len(cfg.window_fracs), f"Размер окна: {fr:.0%}")
            w2 = _windows(cfg, fr, np.random.default_rng(cfg.seed + 3), max(10, cfg.windows // 2))
            b, _ = _time_calls(seg.brute_force, w2)
            p, _ = _time_calls(seg.prefilter, w2)
            t, _ = _time_calls(tree.query, w2)
            vis = float(np.mean([tree.query(w)[0].size for w in w2[:5]]))
            res.window_series.append(dict(frac=fr, brute_ms=b, prefilter_ms=p, tree_ms=t, visible=vis))
        report(1.0, "Готово")
    except Cancelled:
        res.cancelled = True
    return res


def summary_text(res):
    cfg = res.config
    L = []
    L.append(f"Python {res.meta.get('python')}, NumPy {res.meta.get('numpy')}, {res.meta.get('platform')}")
    L.append(f"Отрезков в базе: {cfg['big_n']:,}; окон на замер: {cfg['windows']}; окно {cfg['window_frac']:.0%} стороны сцены".replace(",", " "))
    L.append("")
    for sc, table in res.ops.items():
        L.append(f"Арифметика на один отрезок, сценарий «{sc}» (окно 100×100):")
        L.append(f"{'Алгоритм':<18}{'умн.':>8}{'дел.':>8}{'сл.':>8}{'сравн.':>9}{'умн+дел':>9}{'время, с':>10}")
        for name, o in table.items():
            L.append(f"{name:<18}{o['mul_per']:>8.2f}{o['div_per']:>8.2f}{o['add_per']:>8.2f}{o['cmp_per']:>9.2f}{o['md_per']:>9.2f}{o['time_s']:>10.3f}")
        L.append("")
    for dist, b in res.baseline.items():
        L.append("")
        L.append(f"База «{dist}»: полный перебор {b['brute_ms']:.2f} мс; AABB-префильтр {b['prefilter_ms']:.2f} мс; видимых ≈ {b['visible']:.0f}")
        L.append(f"{'глубина':>8}{'построение, с':>15}{'запрос, мс':>12}{'узлов':>9}{'кандидатов':>12}{'память, МБ':>12}")
        for r in res.depth_series.get(dist, []):
            L.append(f"{r['depth']:>8}{r['build_s']:>15.2f}{r['query_ms']:>12.2f}{r['visited']:>9.0f}{r['candidates']:>12.0f}{r['memory_mb']:>12.1f}")
    best = min(res.depth_series[DIST_NAMES[0]], key=lambda r: r["query_ms"]) if res.depth_series else None
    if best:
        L.append("")
        L.append(f"Лучшая глубина: {best['depth']}, запрос {best['query_ms']:.2f} мс ≈ {1000.0 / max(best['query_ms'], 1e-9):.0f} запросов/с")
    return "\n".join(L)


def to_csv(res):
    rows = ["раздел;параметр;значение1;значение2;значение3;значение4"]
    for sc, table in res.ops.items():
        for name, o in table.items():
            rows.append(f"операции {sc};{name};{o['mul_per']:.4f};{o['div_per']:.4f};{o['add_per']:.4f};{o['time_s']:.4f}")
    for dist, lst in res.depth_series.items():
        for r in lst:
            rows.append(f"глубина {dist};{r['depth']};{r['query_ms']:.4f};{r['build_s']:.4f};{r['visited']:.1f};{r['candidates']:.1f}")
    for r in res.density_series:
        rows.append(f"плотность;{r['n']};{r['brute_ms']:.4f};{r['prefilter_ms']:.4f};{r['tree_ms']:.4f};")
    for r in res.window_series:
        rows.append(f"размер окна;{r['frac']};{r['brute_ms']:.4f};{r['prefilter_ms']:.4f};{r['tree_ms']:.4f};{r['visible']:.0f}")
    return "\n".join(rows).replace(".", ",") + "\n"
