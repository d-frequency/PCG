import numpy as np

from geometry import EPS

LEFT = 1
RIGHT = 2
BOTTOM = 4
TOP = 8


def outcodes(x, y, win):
    xmin, ymin, xmax, ymax = win
    c = (x < xmin - EPS).view(np.uint8)
    c = c | ((x > xmax + EPS).view(np.uint8) << 1)
    c = c | ((y < ymin - EPS).view(np.uint8) << 2)
    c = c | ((y > ymax + EPS).view(np.uint8) << 3)
    return c


def liang_barsky_np(x1, y1, x2, y2, win):
    xmin, ymin, xmax, ymax = win
    dx = x2 - x1
    dy = y2 - y1
    t0 = np.zeros_like(dx)
    t1 = np.ones_like(dx)
    ok = np.ones(dx.shape, dtype=bool)
    for p, q in ((-dx, x1 - xmin), (dx, xmax - x1), (-dy, y1 - ymin), (dy, ymax - y1)):
        par = np.abs(p) <= EPS
        ok &= ~(par & (q < -EPS))
        safe = np.where(par, 1.0, p)
        r = q / safe
        neg = p < -EPS
        pos = p > EPS
        t0 = np.where(neg & (r > t0), r, t0)
        t1 = np.where(pos & (r < t1), r, t1)
    ok &= t0 <= t1 + EPS
    t1 = np.maximum(t1, t0)
    cx1 = np.clip(x1 + t0 * dx, xmin, xmax)
    cy1 = np.clip(y1 + t0 * dy, ymin, ymax)
    cx2 = np.clip(x1 + t1 * dx, xmin, xmax)
    cy2 = np.clip(y1 + t1 * dy, ymin, ymax)
    return ok, cx1, cy1, cx2, cy2


def _subtree_size(h):
    return (4 ** (h + 1) - 1) // 3


class SegmentSet:
    def __init__(self, x1, y1, x2, y2):
        self.x1 = np.ascontiguousarray(x1, dtype=np.float64)
        self.y1 = np.ascontiguousarray(y1, dtype=np.float64)
        self.x2 = np.ascontiguousarray(x2, dtype=np.float64)
        self.y2 = np.ascontiguousarray(y2, dtype=np.float64)
        self.n = self.x1.size
        self.ids = np.arange(self.n, dtype=np.int64)

    def bounds(self):
        xs = np.concatenate((self.x1, self.x2))
        ys = np.concatenate((self.y1, self.y2))
        return float(xs.min()), float(ys.min()), float(xs.max()), float(ys.max())

    def brute_force(self, win):
        ok, a, b, c, d = liang_barsky_np(self.x1, self.y1, self.x2, self.y2, win)
        idx = np.flatnonzero(ok)
        return idx, a[idx], b[idx], c[idx], d[idx]

    def prefilter(self, win):
        c1 = outcodes(self.x1, self.y1, win)
        c2 = outcodes(self.x2, self.y2, win)
        reject = (c1 & c2) != 0
        cand = np.flatnonzero(~reject)
        inside = (c1[cand] | c2[cand]) == 0
        acc = cand[inside]
        rest = cand[~inside]
        ok, a, b, c, d = liang_barsky_np(self.x1[rest], self.y1[rest], self.x2[rest], self.y2[rest], win)
        rest = rest[ok]
        idx = np.concatenate((acc, rest))
        ox1 = np.concatenate((self.x1[acc], a[ok]))
        oy1 = np.concatenate((self.y1[acc], b[ok]))
        ox2 = np.concatenate((self.x2[acc], c[ok]))
        oy2 = np.concatenate((self.y2[acc], d[ok]))
        return idx, ox1, oy1, ox2, oy2


class QuadTree:
    def __init__(self, seg, depth, bounds=None):
        self.depth = int(depth)
        n = seg.n
        minx = np.minimum(seg.x1, seg.x2)
        maxx = np.maximum(seg.x1, seg.x2)
        miny = np.minimum(seg.y1, seg.y2)
        maxy = np.maximum(seg.y1, seg.y2)
        if bounds is None:
            bounds = seg.bounds()
        x0, y0, x1, y1 = bounds
        size = max(x1 - x0, y1 - y0, 1e-9) * (1.0 + 1e-9) + 1e-9
        self.X0 = x0
        self.Y0 = y0
        self.size = size
        inv = 1.0 / size
        fx0 = (minx - x0) * inv
        fx1 = (maxx - x0) * inv
        fy0 = (miny - y0) * inv
        fy1 = (maxy - y0) * inv
        level = np.zeros(n, dtype=np.int64)
        ixl = np.zeros(n, dtype=np.int64)
        iyl = np.zeros(n, dtype=np.int64)
        for d in range(1, self.depth + 1):
            s = 1 << d
            ix0 = np.minimum((fx0 * s).astype(np.int64), s - 1)
            ix1 = np.minimum((fx1 * s).astype(np.int64), s - 1)
            iy0 = np.minimum((fy0 * s).astype(np.int64), s - 1)
            iy1 = np.minimum((fy1 * s).astype(np.int64), s - 1)
            same = (ix0 == ix1) & (iy0 == iy1)
            level[same] = d
            ixl[same] = ix0[same]
            iyl[same] = iy0[same]
        pre = np.zeros(n, dtype=np.int64)
        for k in range(1, self.depth + 1):
            m = level >= k
            sh = np.where(m, level - k, 0)
            c = ((ixl >> sh) & 1) | (((iyl >> sh) & 1) << 1)
            pre += np.where(m, 1 + c * _subtree_size(self.depth - k), 0)
        order = np.argsort(pre, kind="stable")
        self.pre = pre[order]
        self.ids = seg.ids[order]
        self.x1 = np.ascontiguousarray(seg.x1[order])
        self.y1 = np.ascontiguousarray(seg.y1[order])
        self.x2 = np.ascontiguousarray(seg.x2[order])
        self.y2 = np.ascontiguousarray(seg.y2[order])
        self.n = n
        self.level_counts = np.bincount(level, minlength=self.depth + 1)
        self.last_stats = {}

    def memory_bytes(self):
        return sum(a.nbytes for a in (self.pre, self.ids, self.x1, self.y1, self.x2, self.y2))

    def _collect(self, win):
        xmin, ymin, xmax, ymax = win
        depth = self.depth
        ps = self.pre
        ix = np.zeros(1, dtype=np.int64)
        iy = np.zeros(1, dtype=np.int64)
        pre = np.zeros(1, dtype=np.int64)
        acc_lo = []
        acc_hi = []
        par_lo = []
        par_hi = []
        visited = 0
        for l in range(depth + 1):
            if ix.size == 0:
                break
            visited += ix.size
            cell = self.size / (1 << l)
            cx0 = self.X0 + ix * cell
            cx1 = cx0 + cell
            cy0 = self.Y0 + iy * cell
            cy1 = cy0 + cell
            lo = np.searchsorted(ps, pre, "left")
            hi = np.searchsorted(ps, pre + _subtree_size(depth - l), "left")
            nonempty = hi > lo
            disjoint = (cx1 < xmin - EPS) | (cx0 > xmax + EPS) | (cy1 < ymin - EPS) | (cy0 > ymax + EPS)
            keep = nonempty & ~disjoint
            inside = keep & (cx0 >= xmin - EPS) & (cx1 <= xmax + EPS) & (cy0 >= ymin - EPS) & (cy1 <= ymax + EPS)
            partial = keep & ~inside
            acc_lo.append(lo[inside])
            acc_hi.append(hi[inside])
            pidx = np.flatnonzero(partial)
            if pidx.size:
                own_hi = np.searchsorted(ps, pre[pidx] + 1, "left")
                par_lo.append(lo[pidx])
                par_hi.append(own_hi)
            if l < depth and pidx.size:
                pix = ix[pidx]
                piy = iy[pidx]
                ppre = pre[pidx]
                sz = _subtree_size(depth - l - 1)
                ix = np.concatenate([2 * pix + (c & 1) for c in range(4)])
                iy = np.concatenate([2 * piy + (c >> 1) for c in range(4)])
                pre = np.concatenate([ppre + 1 + c * sz for c in range(4)])
            else:
                ix = ix[:0]
        return acc_lo, acc_hi, par_lo, par_hi, visited

    def _indices(self, los, his):
        if not los:
            return np.zeros(0, dtype=np.int64)
        lo = np.concatenate(los)
        hi = np.concatenate(his)
        cnt = hi - lo
        keep = cnt > 0
        lo = lo[keep]
        cnt = cnt[keep]
        total = int(cnt.sum())
        if total == 0:
            return np.zeros(0, dtype=np.int64)
        starts = np.cumsum(cnt) - cnt
        return np.repeat(lo - starts, cnt) + np.arange(total, dtype=np.int64)

    def query(self, win, use_prefilter=True):
        acc_lo, acc_hi, par_lo, par_hi, visited = self._collect(win)
        aidx = self._indices(acc_lo, acc_hi)
        pidx = self._indices(par_lo, par_hi)
        if use_prefilter and pidx.size:
            c1 = outcodes(self.x1[pidx], self.y1[pidx], win)
            c2 = outcodes(self.x2[pidx], self.y2[pidx], win)
            keep = (c1 & c2) == 0
            whole = keep & ((c1 | c2) == 0)
            needs = keep & ~whole
            widx = pidx[whole]
            nidx = pidx[needs]
        else:
            widx = pidx[:0]
            nidx = pidx
        ok, a, b, c, d = liang_barsky_np(self.x1[nidx], self.y1[nidx], self.x2[nidx], self.y2[nidx], win)
        nidx = nidx[ok]
        whole_idx = np.concatenate((aidx, widx))
        idx = np.concatenate((whole_idx, nidx))
        ox1 = np.concatenate((self.x1[whole_idx], a[ok]))
        oy1 = np.concatenate((self.y1[whole_idx], b[ok]))
        ox2 = np.concatenate((self.x2[whole_idx], c[ok]))
        oy2 = np.concatenate((self.y2[whole_idx], d[ok]))
        self.last_stats = {
            "visited_nodes": int(visited),
            "accepted_whole": int(aidx.size),
            "candidates": int(pidx.size),
            "output": int(idx.size),
        }
        return self.ids[idx], ox1, oy1, ox2, oy2


def canonical(res):
    ids, a, b, c, d = res
    order = np.argsort(ids, kind="stable")
    return ids[order], a[order], b[order], c[order], d[order]


def results_equal(r1, r2, tol=1e-6):
    i1, a1, b1, c1, d1 = canonical(r1)
    i2, a2, b2, c2, d2 = canonical(r2)
    if i1.shape != i2.shape or not np.array_equal(i1, i2):
        return False
    return all(np.allclose(p, q, atol=tol) for p, q in ((a1, a2), (b1, b2), (c1, c2), (d1, d2)))
