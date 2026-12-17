from geometry import EPS, Ops, ensure_ccw

LEFT = 1
RIGHT = 2
BOTTOM = 4
TOP = 8


def outcode(x, y, lox, hix, loy, hiy, ops):
    code = 0
    if x < lox:
        code |= LEFT
    elif x > hix:
        code |= RIGHT
    if y < loy:
        code |= BOTTOM
    elif y > hiy:
        code |= TOP
    ops.cmp += 4
    return code


def cohen_sutherland(x1, y1, x2, y2, win, ops=None):
    if ops is None:
        ops = Ops()
    xmin, ymin, xmax, ymax = win
    lox, hix, loy, hiy = xmin - EPS, xmax + EPS, ymin - EPS, ymax + EPS
    dx = x2 - x1
    dy = y2 - y1
    ops.add += 2
    vertical = -EPS <= dx <= EPS
    ops.cmp += 1
    k = 0.0
    b = 0.0
    if not vertical:
        k = dy / dx
        b = y1 - k * x1
        ops.div += 1
        ops.mul += 1
        ops.add += 1
    c1 = outcode(x1, y1, lox, hix, loy, hiy, ops)
    c2 = outcode(x2, y2, lox, hix, loy, hiy, ops)
    for _ in range(12):
        ops.cmp += 2
        if (c1 | c2) == 0:
            return (True, x1, y1, x2, y2)
        if c1 & c2:
            return None
        c = c1 if c1 else c2
        if c & TOP:
            y = ymax
            x = x1 if vertical else (y - b) / k
            ops.add += 1
            ops.div += 0 if vertical else 1
        elif c & BOTTOM:
            y = ymin
            x = x1 if vertical else (y - b) / k
            ops.add += 1
            ops.div += 0 if vertical else 1
        elif c & RIGHT:
            x = xmax
            y = k * x + b
            ops.mul += 1
            ops.add += 1
        else:
            x = xmin
            y = k * x + b
            ops.mul += 1
            ops.add += 1
        ops.cmp += 3
        if x < xmin and x >= lox:
            x = xmin
        elif x > xmax and x <= hix:
            x = xmax
        if y < ymin and y >= loy:
            y = ymin
        elif y > ymax and y <= hiy:
            y = ymax
        if c == c1:
            x1, y1 = x, y
            c1 = outcode(x1, y1, lox, hix, loy, hiy, ops)
        else:
            x2, y2 = x, y
            c2 = outcode(x2, y2, lox, hix, loy, hiy, ops)
    return None


def liang_barsky(x1, y1, x2, y2, win, ops=None):
    if ops is None:
        ops = Ops()
    xmin, ymin, xmax, ymax = win
    dx = x2 - x1
    dy = y2 - y1
    ops.add += 2
    t0 = 0.0
    t1 = 1.0
    p = (-dx, dx, -dy, dy)
    q = (x1 - xmin, xmax - x1, y1 - ymin, ymax - y1)
    ops.add += 4
    for i in range(4):
        pi = p[i]
        qi = q[i]
        ops.cmp += 1
        if -EPS <= pi <= EPS:
            ops.cmp += 1
            if qi < -EPS:
                return None
            continue
        r = qi / pi
        ops.div += 1
        ops.cmp += 2
        if pi < 0:
            if r > t1 + EPS:
                return None
            if r > t0:
                t0 = r
        else:
            if r < t0 - EPS:
                return None
            if r < t1:
                t1 = r
    ops.cmp += 1
    if t0 > t1 + EPS:
        return None
    if t0 > t1:
        t1 = t0
    nx1, ny1, nx2, ny2 = x1, y1, x2, y2
    if t0 > 0.0:
        nx1 = x1 + t0 * dx
        ny1 = y1 + t0 * dy
        ops.mul += 2
        ops.add += 2
    if t1 < 1.0:
        nx2 = x1 + t1 * dx
        ny2 = y1 + t1 * dy
        ops.mul += 2
        ops.add += 2
    nx1 = min(max(nx1, xmin), xmax)
    nx2 = min(max(nx2, xmin), xmax)
    ny1 = min(max(ny1, ymin), ymax)
    ny2 = min(max(ny2, ymin), ymax)
    return (True, nx1, ny1, nx2, ny2)


def _nearest_visible(ax, ay, bx, by, lox, hix, loy, hiy, ops):
    stack = [(ax, ay, bx, by)]
    while stack:
        ax, ay, bx, by = stack.pop()
        ca = outcode(ax, ay, lox, hix, loy, hiy, ops)
        if ca == 0:
            return (ax, ay)
        cb = outcode(bx, by, lox, hix, loy, hiy, ops)
        ops.cmp += 1
        if ca & cb:
            continue
        ops.cmp += 2
        if -EPS <= bx - ax <= EPS and -EPS <= by - ay <= EPS:
            if cb == 0:
                return (bx, by)
            continue
        mx = (ax + bx) * 0.5
        my = (ay + by) * 0.5
        ops.add += 4
        stack.append((mx, my, bx, by))
        stack.append((ax, ay, mx, my))
    return None


def midpoint_clip(x1, y1, x2, y2, win, ops=None):
    if ops is None:
        ops = Ops()
    xmin, ymin, xmax, ymax = win
    lox, hix, loy, hiy = xmin - EPS, xmax + EPS, ymin - EPS, ymax + EPS
    c1 = outcode(x1, y1, lox, hix, loy, hiy, ops)
    c2 = outcode(x2, y2, lox, hix, loy, hiy, ops)
    ops.cmp += 2
    if c1 & c2:
        return None
    if (c1 | c2) == 0:
        return (True, x1, y1, x2, y2)
    pa = _nearest_visible(x1, y1, x2, y2, lox, hix, loy, hiy, ops)
    if pa is None:
        return None
    pb = _nearest_visible(x2, y2, x1, y1, lox, hix, loy, hiy, ops)
    if pb is None:
        return None
    ax = min(max(pa[0], xmin), xmax)
    ay = min(max(pa[1], ymin), ymax)
    bx = min(max(pb[0], xmin), xmax)
    by = min(max(pb[1], ymin), ymax)
    return (True, ax, ay, bx, by)


def prepare_convex(poly):
    poly = ensure_ccw(poly)
    n = len(poly)
    edges = []
    for i in range(n):
        px, py = poly[i]
        qx, qy = poly[(i + 1) % n]
        ex = qx - px
        ey = qy - py
        L = (ex * ex + ey * ey) ** 0.5
        if L <= EPS:
            continue
        edges.append((px, py, -ey / L, ex / L))
    return edges


def cyrus_beck(x1, y1, x2, y2, edges, ops=None):
    if ops is None:
        ops = Ops()
    dx = x2 - x1
    dy = y2 - y1
    ops.add += 2
    te = 0.0
    tl = 1.0
    for px, py, nx, ny in edges:
        N = nx * (x1 - px) + ny * (y1 - py)
        D = nx * dx + ny * dy
        ops.mul += 4
        ops.add += 4
        ops.cmp += 1
        if -EPS <= D <= EPS:
            ops.cmp += 1
            if N < -EPS:
                return None
            continue
        t = -N / D
        ops.div += 1
        ops.cmp += 2
        if D > 0:
            if t > te:
                te = t
        else:
            if t < tl:
                tl = t
        ops.cmp += 1
        if te > tl + EPS:
            return None
    if te > tl:
        tl = te
    nx1, ny1, nx2, ny2 = x1, y1, x2, y2
    if te > 0.0:
        nx1 = x1 + te * dx
        ny1 = y1 + te * dy
        ops.mul += 2
        ops.add += 2
    if tl < 1.0:
        nx2 = x1 + tl * dx
        ny2 = y1 + tl * dy
        ops.mul += 2
        ops.add += 2
    return (True, nx1, ny1, nx2, ny2)


ALGORITHMS = {
    "Сазерленд–Коэн": cohen_sutherland,
    "Лианг–Барски": liang_barsky,
    "Средняя точка": midpoint_clip,
}


def clip_segments(segments, win, fn):
    out = []
    ops = Ops()
    for s in segments:
        r = fn(s[0], s[1], s[2], s[3], win, ops)
        out.append(r)
    return out, ops
