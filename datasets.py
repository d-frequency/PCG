import numpy as np

from geometry import make_window


def generate_uniform(n, extent=(0.0, 0.0, 1000.0, 1000.0), max_len=20.0, seed=1):
    rng = np.random.default_rng(seed)
    x0, y0, x1, y1 = extent
    cx = rng.uniform(x0, x1, n)
    cy = rng.uniform(y0, y1, n)
    ang = rng.uniform(0.0, 2.0 * np.pi, n)
    ln = rng.uniform(0.0, max_len, n)
    dx = np.cos(ang) * ln * 0.5
    dy = np.sin(ang) * ln * 0.5
    return cx - dx, cy - dy, cx + dx, cy + dy


def generate_clustered(n, extent=(0.0, 0.0, 1000.0, 1000.0), max_len=20.0, clusters=40, sigma=0.03, seed=1):
    rng = np.random.default_rng(seed)
    x0, y0, x1, y1 = extent
    w = x1 - x0
    h = y1 - y0
    centers = np.column_stack((rng.uniform(x0, x1, clusters), rng.uniform(y0, y1, clusters)))
    weights = rng.dirichlet(np.ones(clusters) * 0.7)
    which = rng.choice(clusters, size=n, p=weights)
    cx = centers[which, 0] + rng.normal(0.0, sigma * w, n)
    cy = centers[which, 1] + rng.normal(0.0, sigma * h, n)
    ang = rng.uniform(0.0, 2.0 * np.pi, n)
    ln = rng.uniform(0.0, max_len, n)
    dx = np.cos(ang) * ln * 0.5
    dy = np.sin(ang) * ln * 0.5
    return cx - dx, cy - dy, cx + dx, cy + dy


def generate_mixed(n, extent=(0.0, 0.0, 1000.0, 1000.0), max_len=20.0, long_fraction=0.002, seed=1):
    rng = np.random.default_rng(seed)
    n_long = int(n * long_fraction)
    a = generate_clustered(n - n_long, extent, max_len, seed=seed)
    x0, y0, x1, y1 = extent
    lx1 = rng.uniform(x0, x1, n_long)
    ly1 = rng.uniform(y0, y1, n_long)
    lx2 = rng.uniform(x0, x1, n_long)
    ly2 = rng.uniform(y0, y1, n_long)
    return (np.concatenate((a[0], lx1)), np.concatenate((a[1], ly1)),
            np.concatenate((a[2], lx2)), np.concatenate((a[3], ly2)))


GENERATORS = {
    "равномерная": generate_uniform,
    "кластеры": generate_clustered,
    "смешанная": generate_mixed,
}


def parse_segments_text(text):
    tokens = text.replace(",", ".").split()
    vals = []
    for t in tokens:
        try:
            vals.append(float(t))
        except ValueError:
            continue
    if not vals:
        raise ValueError("файл пуст")
    n = int(vals[0])
    need = 1 + 4 * n + 4
    if len(vals) < need:
        raise ValueError(f"ожидалось {need} чисел, найдено {len(vals)}")
    segs = []
    p = 1
    for _ in range(n):
        segs.append((vals[p], vals[p + 1], vals[p + 2], vals[p + 3]))
        p += 4
    win = make_window(vals[p], vals[p + 1], vals[p + 2], vals[p + 3])
    return segs, win


def format_segments_text(segs, win):
    lines = [str(len(segs))]
    for s in segs:
        lines.append(" ".join(_num(v) for v in s))
    lines.append(" ".join(_num(v) for v in win))
    return "\n".join(lines) + "\n"


def _num(v):
    if abs(v - round(v)) < 1e-9:
        return str(int(round(v)))
    return f"{v:.6f}".rstrip("0").rstrip(".")
