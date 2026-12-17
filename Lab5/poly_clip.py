import math

from geometry import (EPS, dedupe, ensure_ccw, ensure_cw, interior_point,
                      dist_point_segment, on_boundary, point_in_polygon,
                      point_in_rings, same_point, seg_intersection, signed_area)


def sutherland_hodgman(subject, clip):
    clip = ensure_ccw(dedupe(clip))
    out = dedupe(list(subject))
    n = len(clip)
    for i in range(n):
        if not out:
            break
        a = clip[i]
        b = clip[(i + 1) % n]
        ex = b[0] - a[0]
        ey = b[1] - a[1]
        L = math.hypot(ex, ey)
        if L <= EPS:
            continue
        inp = out
        out = []
        s = inp[-1]
        ss = (ex * (s[1] - a[1]) - ey * (s[0] - a[0])) / L
        for e in inp:
            se = (ex * (e[1] - a[1]) - ey * (e[0] - a[0])) / L
            in_e = se >= -EPS
            in_s = ss >= -EPS
            if in_e:
                if not in_s:
                    t = ss / (ss - se)
                    out.append((s[0] + t * (e[0] - s[0]), s[1] + t * (e[1] - s[1])))
                out.append(e)
            elif in_s:
                t = ss / (ss - se)
                out.append((s[0] + t * (e[0] - s[0]), s[1] + t * (e[1] - s[1])))
            s, ss = e, se
        out = dedupe(out)
    return out if len(out) >= 3 and abs(signed_area(out)) > EPS * EPS else []


def _key(p):
    return (round(p[0] * 1e6), round(p[1] * 1e6))


def _evenodd(pt, rings):
    x, y = pt
    inside = False
    for r in rings:
        n = len(r)
        j = n - 1
        for i in range(n):
            xi, yi = r[i]
            xj, yj = r[j]
            if (yi > y) != (yj > y):
                if x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                    inside = not inside
            j = i
    return inside


def _ring_edges(rings):
    edges = []
    for ri, r in enumerate(rings):
        n = len(r)
        for i in range(n):
            edges.append((ri, i, n, r[i], r[(i + 1) % n]))
    return edges


def _is_simple(rings):
    edges = _ring_edges(rings)
    m = len(edges)
    for i in range(m):
        ri, ii, ni, a, b = edges[i]
        for j in range(i + 1, m):
            rj, jj, nj, c, d = edges[j]
            if ri == rj and (jj == (ii + 1) % ni or ii == (jj + 1) % ni):
                continue
            if (max(a[0], b[0]) < min(c[0], d[0]) - EPS or max(c[0], d[0]) < min(a[0], b[0]) - EPS
                    or max(a[1], b[1]) < min(c[1], d[1]) - EPS or max(c[1], d[1]) < min(a[1], b[1]) - EPS):
                continue
            r = seg_intersection(a, b, c, d)
            if r is None:
                for p, (q1, q2) in ((a, (c, d)), (b, (c, d)), (c, (a, b)), (d, (a, b))):
                    if dist_point_segment(p[0], p[1], q1[0], q1[1], q2[0], q2[1]) <= EPS:
                        return False
                continue
            t, u = r
            te = EPS / max(math.hypot(b[0] - a[0], b[1] - a[1]), EPS)
            ue = EPS / max(math.hypot(d[0] - c[0], d[1] - c[1]), EPS)
            if -te <= t <= 1 + te and -ue <= u <= 1 + ue:
                return False
    return True


def _split_pinches(loop):
    stack = []
    pos = {}
    parts = []
    for p in loop:
        k = _key(p)
        if k in pos:
            idx = pos[k]
            parts.append([q for _, q in stack[idx:]])
            for kk, _ in stack[idx + 1:]:
                del pos[kk]
            stack = stack[:idx + 1]
        else:
            pos[k] = len(stack)
            stack.append((k, p))
    parts.append([q for _, q in stack])
    return [q for q in parts if len(q) >= 3 and abs(signed_area(q)) > EPS * EPS]


def resolve_rings(rings):
    edges = _ring_edges(rings)
    verts = [p for r in rings for p in r]
    hits = [[] for _ in edges]
    for i, (_, _, _, a, b) in enumerate(edges):
        lab = math.hypot(b[0] - a[0], b[1] - a[1])
        if lab <= EPS:
            continue
        for v in verts:
            if same_point(v, a) or same_point(v, b):
                continue
            if dist_point_segment(v[0], v[1], a[0], a[1], b[0], b[1]) <= EPS:
                t = ((v[0] - a[0]) * (b[0] - a[0]) + (v[1] - a[1]) * (b[1] - a[1])) / (lab * lab)
                hits[i].append((t, v))
        for j in range(i + 1, len(edges)):
            c, d = edges[j][3], edges[j][4]
            r = seg_intersection(a, b, c, d)
            if r is None:
                continue
            t, u = r
            lcd = math.hypot(d[0] - c[0], d[1] - c[1])
            if lcd <= EPS:
                continue
            te = EPS / lab
            ue = EPS / lcd
            if te < t < 1 - te and ue < u < 1 - ue:
                p = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
                hits[i].append((t, p))
                hits[j].append((u, p))
    canon = {}
    sub = {}
    scale = 1.0
    for (_, _, _, a, b) in edges:
        scale = max(scale, abs(a[0]), abs(a[1]))
    for i, (_, _, _, a, b) in enumerate(edges):
        seq = [a] + [p for _, p in sorted(hits[i], key=lambda h: h[0])] + [b]
        for k in range(len(seq) - 1):
            p, q = seq[k], seq[k + 1]
            kp, kq = _key(p), _key(q)
            if kp == kq:
                continue
            p = canon.setdefault(kp, p)
            q = canon.setdefault(kq, q)
            sub.setdefault(frozenset((kp, kq)), (p, q))
    out_edges = {}
    for p, q in sub.values():
        dx = q[0] - p[0]
        dy = q[1] - p[1]
        L = math.hypot(dx, dy)
        delta = min(1e-6 * scale, 0.25 * L)
        mx = (p[0] + q[0]) / 2.0
        my = (p[1] + q[1]) / 2.0
        nx = -dy / L
        ny = dx / L
        left = _evenodd((mx + nx * delta, my + ny * delta), rings)
        right = _evenodd((mx - nx * delta, my - ny * delta), rings)
        if left and not right:
            out_edges.setdefault(_key(p), []).append((p, q))
        elif right and not left:
            out_edges.setdefault(_key(q), []).append((q, p))
    used = set()
    loops = []
    for start_key, lst in list(out_edges.items()):
        for first in lst:
            if (_key(first[0]), _key(first[1])) in used:
                continue
            loop = []
            cur = first
            guard = 0
            while True:
                used.add((_key(cur[0]), _key(cur[1])))
                loop.append(cur[0])
                guard += 1
                if guard > 100000:
                    break
                v = cur[1]
                if _key(v) == _key(first[0]):
                    break
                cands = [e for e in out_edges.get(_key(v), []) if (_key(e[0]), _key(e[1])) not in used]
                if not cands:
                    loop = []
                    break
                din = (cur[1][0] - cur[0][0], cur[1][1] - cur[0][1])
                best = None
                best_ang = None
                for e in cands:
                    dout = (e[1][0] - e[0][0], e[1][1] - e[0][1])
                    ang = math.atan2(din[0] * dout[1] - din[1] * dout[0], din[0] * dout[0] + din[1] * dout[1])
                    if best is None or ang > best_ang:
                        best, best_ang = e, ang
                cur = best
            loops.extend(_split_pinches(loop))
    return loops


def _has_extent(r):
    ax, ay = r[0]
    for i in range(1, len(r)):
        for j in range(i + 1, len(r)):
            c = (r[i][0] - ax) * (r[j][1] - ay) - (r[i][1] - ay) * (r[j][0] - ax)
            if abs(c) > EPS:
                return True
    return False


def normalize_rings(rings):
    rings = [dedupe(list(r)) for r in rings]
    rings = [r for r in rings if len(r) >= 3 and _has_extent(r)]
    if not rings:
        return []
    if not _is_simple(rings):
        return resolve_rings(rings)
    out = []
    for i, lp in enumerate(rings):
        depth = 0
        for v in lp:
            if any(j != i and on_boundary(v, other) for j, other in enumerate(rings)):
                continue
            depth = sum(1 for j, other in enumerate(rings)
                        if j != i and point_in_polygon(v, other, EPS, closed=False))
            break
        out.append(ensure_ccw(lp) if depth % 2 == 0 else ensure_cw(lp))
    return out


class _Node:
    __slots__ = ("x", "y", "inter", "entering", "visited", "nb", "nxt", "prv")

    def __init__(self, x, y):
        self.x = x
        self.y = y
        self.inter = False
        self.entering = False
        self.visited = False
        self.nb = None
        self.nxt = None
        self.prv = None


def _link(nodes):
    n = len(nodes)
    for i, nd in enumerate(nodes):
        nd.nxt = nodes[(i + 1) % n]
        nd.prv = nodes[i - 1]


def _insert(a, b, new):
    prev = a
    for nd in new:
        prev.nxt = nd
        nd.prv = prev
        prev = nd
    prev.nxt = b
    b.prv = prev


def _distinct_next(nd):
    m = nd.nxt
    guard = 0
    while abs(m.x - nd.x) <= EPS and abs(m.y - nd.y) <= EPS and guard < 1000:
        m = m.nxt
        guard += 1
    return m


def _distinct_prev(nd):
    m = nd.prv
    guard = 0
    while abs(m.x - nd.x) <= EPS and abs(m.y - nd.y) <= EPS and guard < 1000:
        m = m.prv
        guard += 1
    return m


def _coincide(a, b):
    return abs(a.x - b.x) <= EPS and abs(a.y - b.y) <= EPS


def _walk(start):
    out = [start]
    cur = start.nxt
    while cur is not start:
        out.append(cur)
        cur = cur.nxt
    return out


def weiler_atherton(subject_rings, clip):
    clip_poly = ensure_ccw(dedupe(list(clip)))
    loops = normalize_rings(subject_rings)
    if not loops or len(clip_poly) < 3:
        return []
    ring_nodes = []
    for lp in loops:
        nodes = [_Node(x, y) for x, y in lp]
        _link(nodes)
        ring_nodes.append(nodes)
    cnodes = [_Node(x, y) for x, y in clip_poly]
    _link(cnodes)
    m = len(cnodes)

    s_hits = {}
    c_hits = {}
    seen = set()
    for ri, nodes in enumerate(ring_nodes):
        n = len(nodes)
        for i in range(n):
            a = nodes[i]
            b = nodes[(i + 1) % n]
            lab = math.hypot(b.x - a.x, b.y - a.y)
            for j in range(m):
                c = cnodes[j]
                d = cnodes[(j + 1) % m]
                r = seg_intersection((a.x, a.y), (b.x, b.y), (c.x, c.y), (d.x, d.y))
                if r is None:
                    continue
                t, u = r
                lcd = math.hypot(d.x - c.x, d.y - c.y)
                te = EPS / max(lab, EPS)
                ue = EPS / max(lcd, EPS)
                if t < -te or t > 1 + te or u < -ue or u > 1 + ue:
                    continue
                if t <= te:
                    sk, sn = id(a), a
                elif t >= 1 - te:
                    sk, sn = id(b), b
                else:
                    sk, sn = ("s", ri, i), None
                if u <= ue:
                    ck, cn = id(c), c
                elif u >= 1 - ue:
                    ck, cn = id(d), d
                else:
                    ck, cn = ("c", j), None
                if (sk, ck) in seen:
                    continue
                seen.add((sk, ck))
                if sn is not None:
                    px, py = sn.x, sn.y
                elif cn is not None:
                    px, py = cn.x, cn.y
                else:
                    px = a.x + t * (b.x - a.x)
                    py = a.y + t * (b.y - a.y)
                if sn is not None and sn.inter:
                    sn = None
                if cn is not None and cn.inter:
                    cn = None
                if sn is None:
                    sn = _Node(px, py)
                    s_hits.setdefault((ri, i), []).append((min(max(t, 0.0), 1.0), sn))
                if cn is None:
                    cn = _Node(px, py)
                    c_hits.setdefault(j, []).append((min(max(u, 0.0), 1.0), cn))
                sn.inter = True
                cn.inter = True
                sn.nb = cn
                cn.nb = sn

    for (ri, i), lst in s_hits.items():
        nodes = ring_nodes[ri]
        lst.sort(key=lambda h: h[0])
        _insert(nodes[i], nodes[(i + 1) % len(nodes)], [nd for _, nd in lst])
    for j, lst in c_hits.items():
        lst.sort(key=lambda h: h[0])
        _insert(cnodes[j], cnodes[(j + 1) % m], [nd for _, nd in lst])

    s_inter = []
    for ri, nodes in enumerate(ring_nodes):
        for nd in _walk(nodes[0]):
            if nd.inter:
                s_inter.append((ri, nd))
    for _, nd in s_inter:
        nxt = _distinct_next(nd)
        prv = _distinct_prev(nd)
        after = point_in_polygon(((nd.x + nxt.x) / 2.0, (nd.y + nxt.y) / 2.0), clip_poly)
        before = point_in_polygon(((nd.x + prv.x) / 2.0, (nd.y + prv.y) / 2.0), clip_poly)
        if before == after:
            nd.inter = False
            nd.nb.inter = False
        else:
            nd.entering = after
    s_inter = [(ri, nd) for ri, nd in s_inter if nd.inter]

    shells = []
    holes = []
    if s_inter:
        budget = 4 * (len(s_inter) + 2 * m + sum(len(r) for r in ring_nodes)) + 16
        for _, start in s_inter:
            if not start.entering or start.visited:
                continue
            loop = []
            cur = start
            steps = 0
            ok = True
            while True:
                cur.visited = True
                loop.append((cur.x, cur.y))
                nd = cur.nxt
                while not (nd.inter and not nd.entering and not _coincide(nd, cur)):
                    loop.append((nd.x, nd.y))
                    nd = nd.nxt
                    steps += 1
                    if steps > budget:
                        ok = False
                        break
                if not ok:
                    break
                loop.append((nd.x, nd.y))
                c = nd.nb.nxt
                while not (c.inter and c.nb.entering and (c.nb is start or not _coincide(c, nd))):
                    loop.append((c.x, c.y))
                    c = c.nxt
                    steps += 1
                    if steps > budget:
                        ok = False
                        break
                if not ok:
                    break
                cur = c.nb
                if cur is start:
                    break
                if cur.visited:
                    ok = False
                    break
            if ok:
                poly = dedupe(loop)
                if len(poly) >= 3:
                    area = signed_area(poly)
                    if abs(area) > EPS * EPS:
                        shells.append(poly if area > 0 else list(reversed(poly)))

    ring_has_inter = [any(nd.inter for nd in _walk(nodes[0])) for nodes in ring_nodes]
    for ri, lp in enumerate(loops):
        if ring_has_inter[ri]:
            continue
        probe = next((v for v in lp if not on_boundary(v, clip_poly)), lp[0])
        if point_in_polygon(probe, clip_poly):
            if signed_area(lp) > 0:
                shells.append(list(lp))
            else:
                holes.append(list(lp))
    if not s_inter:
        cands = list(clip_poly) + [((clip_poly[i][0] + clip_poly[(i + 1) % m][0]) / 2.0,
                                    (clip_poly[i][1] + clip_poly[(i + 1) % m][1]) / 2.0) for i in range(m)]
        probe = next((p for p in cands if not any(on_boundary(p, lp) for lp in loops)), None)
        if probe is not None and _evenodd(probe, loops):
            shells.append(list(clip_poly))

    return _group(shells, holes)


def _group(shells, holes):
    result = [{"shell": sh, "holes": []} for sh in shells]
    for h in holes:
        rep = interior_point(h)
        best = None
        best_area = None
        for item in result:
            if point_in_polygon(rep, item["shell"]):
                a = abs(signed_area(item["shell"]))
                if best is None or a < best_area:
                    best = item
                    best_area = a
        if best is not None:
            best["holes"].append(h)
    return result


def is_convex(poly):
    p = dedupe(list(poly))
    n = len(p)
    if n < 3:
        return False
    sign = 0
    for i in range(n):
        a, b, c = p[i], p[(i + 1) % n], p[(i + 2) % n]
        z = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
        if z > EPS:
            if sign < 0:
                return False
            sign = 1
        elif z < -EPS:
            if sign > 0:
                return False
            sign = -1
    return True


def convex_reference(subject_rings, clip):
    clip_poly = ensure_ccw(dedupe(list(clip)))
    loops = normalize_rings(subject_rings)
    parts = []
    area = 0.0
    for lp in loops:
        c = sutherland_hodgman(lp, clip_poly)
        if c:
            parts.append(c)
            area += signed_area(c)
    return parts, area


def convex_fallback(subject_rings, clip):
    parts, area = convex_reference(subject_rings, clip)
    if not parts:
        return []
    merged = normalize_rings(parts)
    shells = [lp for lp in merged if signed_area(lp) > 0]
    holes = [lp for lp in merged if signed_area(lp) < 0]
    return _group(shells, holes)


def weiler_atherton_checked(subject_rings, clip):
    res = weiler_atherton(subject_rings, clip)
    if not is_convex(clip):
        return res, False
    _, ref = convex_reference(subject_rings, clip)
    got = result_area(res)
    if abs(got - ref) > 1e-6 * (1.0 + abs(ref)):
        return convex_fallback(subject_rings, clip), True
    return res, False


def result_contains(result, pt, eps=EPS):
    for item in result:
        if point_in_polygon(pt, item["shell"], eps):
            inside_hole = False
            for h in item["holes"]:
                if point_in_polygon(pt, h, eps, closed=False):
                    inside_hole = True
                    break
            if not inside_hole:
                return True
    return False


def result_area(result):
    total = 0.0
    for item in result:
        total += abs(signed_area(item["shell"]))
        for h in item["holes"]:
            total -= abs(signed_area(h))
    return total
