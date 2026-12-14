import numpy as np


def hex_to_rgb(color):
    c = color.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def new_buffer(w, h, bg):
    buf = np.empty((h, w, 3), dtype=np.uint8)
    buf[:] = hex_to_rgb(bg)
    return buf


def plot_segments(buf, view, seg, color, chunk=60_000):
    h, w = buf.shape[:2]
    rgb = hex_to_rgb(color)
    x1, y1, x2, y2 = seg
    n = x1.size
    s = view.scale
    for a in range(0, n, chunk):
        b = min(n, a + chunk)
        u1 = view.ox + x1[a:b] * s
        v1 = view.oy - y1[a:b] * s
        u2 = view.ox + x2[a:b] * s
        v2 = view.oy - y2[a:b] * s
        keep = ~(((u1 < 0) & (u2 < 0)) | ((u1 >= w) & (u2 >= w)) | ((v1 < 0) & (v2 < 0)) | ((v1 >= h) & (v2 >= h)))
        if not keep.any():
            continue
        u1, v1, u2, v2 = u1[keep], v1[keep], u2[keep], v2[keep]
        length = np.maximum(np.abs(u2 - u1), np.abs(v2 - v1))
        length = np.minimum(length, 4.0 * (w + h))
        cnt = np.ceil(length).astype(np.int64) + 1
        total = int(cnt.sum())
        idx = np.repeat(np.arange(u1.size), cnt)
        starts = np.cumsum(cnt) - cnt
        local = np.arange(total) - np.repeat(starts, cnt)
        t = local / np.maximum(np.repeat(cnt - 1, cnt), 1)
        pu = (u1[idx] + (u2[idx] - u1[idx]) * t).astype(np.int64)
        pv = (v1[idx] + (v2[idx] - v1[idx]) * t).astype(np.int64)
        m = (pu >= 0) & (pu < w) & (pv >= 0) & (pv < h)
        buf[pv[m], pu[m]] = rgb


def to_ppm(buf):
    h, w = buf.shape[:2]
    return b"P6 %d %d 255\n" % (w, h) + buf.tobytes()
