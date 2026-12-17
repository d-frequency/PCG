import math

EPS = 1e-7


class Ops:
    __slots__ = ("mul", "div", "add", "cmp")

    def __init__(self):
        self.mul = 0
        self.div = 0
        self.add = 0
        self.cmp = 0

    def reset(self):
        self.mul = self.div = self.add = self.cmp = 0

    def total_md(self):
        return self.mul + self.div

    def as_tuple(self):
        return (self.mul, self.div, self.add, self.cmp)

    def __iadd__(self, other):
        self.mul += other.mul
        self.div += other.div
        self.add += other.add
        self.cmp += other.cmp
        return self


def eq(a, b, eps=EPS):
    return abs(a - b) <= eps


def lt(a, b, eps=EPS):
    return a < b - eps


def gt(a, b, eps=EPS):
    return a > b + eps


def le(a, b, eps=EPS):
    return a <= b + eps


def ge(a, b, eps=EPS):
    return a >= b - eps


def is_zero(a, eps=EPS):
    return -eps <= a <= eps


def same_point(a, b, eps=EPS):
    return abs(a[0] - b[0]) <= eps and abs(a[1] - b[1]) <= eps


def cross(ax, ay, bx, by):
    return ax * by - ay * bx


def signed_area(poly):
    s = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return s / 2.0


def ensure_ccw(poly):
    return list(poly) if signed_area(poly) >= 0 else list(reversed(poly))


def ensure_cw(poly):
    return list(poly) if signed_area(poly) <= 0 else list(reversed(poly))


def dedupe(poly, eps=EPS):
    out = []
    for p in poly:
        if not out or not same_point(out[-1], p, eps):
            out.append(p)
    while len(out) > 1 and same_point(out[0], out[-1], eps):
        out.pop()
    return out


def bbox(poly):
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return min(xs), min(ys), max(xs), max(ys)


def dist_point_segment(px, py, ax, ay, bx, by):
    dx = bx - ax
    dy = by - ay
    L2 = dx * dx + dy * dy
    if L2 <= 0.0:
        return math.hypot(px - ax, py - ay)
    t = ((px - ax) * dx + (py - ay) * dy) / L2
    t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def on_boundary(pt, poly, eps=EPS):
    n = len(poly)
    for i in range(n):
        a = poly[i]
        b = poly[(i + 1) % n]
        if dist_point_segment(pt[0], pt[1], a[0], a[1], b[0], b[1]) <= eps:
            return True
    return False


def point_in_polygon(pt, poly, eps=EPS, closed=True):
    if on_boundary(pt, poly, eps):
        return closed
    x, y = pt
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y):
            xin = (xj - xi) * (y - yi) / (yj - yi) + xi
            if x < xin:
                inside = not inside
        j = i
    return inside


def point_in_rings(pt, rings, eps=EPS):
    cnt = 0
    for r in rings:
        if on_boundary(pt, r, eps):
            return True
        if point_in_polygon(pt, r, eps, closed=False):
            cnt += 1
    return cnt % 2 == 1


def seg_intersection(a, b, c, d, eps=EPS):
    rx = b[0] - a[0]
    ry = b[1] - a[1]
    sx = d[0] - c[0]
    sy = d[1] - c[1]
    den = rx * sy - ry * sx
    if abs(den) <= eps * eps:
        return None
    qx = c[0] - a[0]
    qy = c[1] - a[1]
    t = (qx * sy - qy * sx) / den
    u = (qx * ry - qy * rx) / den
    return t, u


def interior_point(loop):
    ys = sorted(set(round(p[1], 9) for p in loop))
    if len(ys) < 2:
        return loop[0]
    mid = len(ys) // 2
    y = (ys[mid - 1] + ys[mid]) / 2.0 if mid >= 1 else ys[0]
    xs = []
    n = len(loop)
    for i in range(n):
        x1, y1 = loop[i]
        x2, y2 = loop[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xs.append((x2 - x1) * (y - y1) / (y2 - y1) + x1)
    xs.sort()
    if len(xs) >= 2:
        best = 0
        bw = -1.0
        for i in range(0, len(xs) - 1, 2):
            w = xs[i + 1] - xs[i]
            if w > bw:
                bw = w
                best = i
        return ((xs[best] + xs[best + 1]) / 2.0, y)
    return loop[0]


def make_window(xmin, ymin, xmax, ymax):
    if xmin > xmax:
        xmin, xmax = xmax, xmin
    if ymin > ymax:
        ymin, ymax = ymax, ymin
    return (xmin, ymin, xmax, ymax)


def window_polygon(win):
    xmin, ymin, xmax, ymax = win
    return [(xmin, ymin), (xmax, ymin), (xmax, ymax), (xmin, ymax)]
