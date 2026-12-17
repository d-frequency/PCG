import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None

LUMA_R, LUMA_G, LUMA_B = 0.299, 0.587, 0.114


def rgb_to_gray(rgb):
    r = rgb[..., 0].astype(np.float32)
    g = rgb[..., 1].astype(np.float32)
    b = rgb[..., 2].astype(np.float32)
    y = LUMA_R * r + LUMA_G * g + LUMA_B * b
    return np.clip(np.rint(y), 0, 255).astype(np.uint8)


def load_gray(path):
    img = Image.open(path)
    img.load()
    mode = img.mode
    note = f"режим {mode}"

    if mode in ("I;16", "I;16B", "I;16L", "I", "F"):
        a = np.asarray(img).astype(np.float64)
        lo, hi = float(a.min()), float(a.max())
        if hi <= lo:
            hi = lo + 1.0
        arr = np.rint((a - lo) * (255.0 / (hi - lo))).astype(np.uint8)
        note += f", исходный диапазон {lo:.0f}..{hi:.0f} сжат в 0..255"
        return arr, note

    if mode == "L":
        return np.ascontiguousarray(np.asarray(img)), note
    if mode == "1":
        return np.ascontiguousarray(np.asarray(img.convert("L"))), note + " -> L"
    if mode == "LA":
        return np.ascontiguousarray(np.asarray(img.convert("L"))), note + " -> L"

    rgb = np.asarray(img.convert("RGB"))
    return rgb_to_gray(rgb), note + " -> яркость"


def save_gray(path, arr):
    Image.fromarray(arr, mode="L").save(path)


def _index_clamp(n, r):
    return np.clip(np.arange(-r, n + r), 0, n - 1)


def _index_reflect(n, r):
    if n == 1:
        return np.zeros(n + 2 * r, dtype=np.int64)
    period = 2 * (n - 1)
    i = np.arange(-r, n + r) % period
    return np.where(i >= n, period - i, i)


def pad_image(img, r, edge="clamp"):
    h, w = img.shape
    f = _index_clamp if edge == "clamp" else _index_reflect
    iy, ix = f(h, r), f(w, r)
    return img[np.ix_(iy, ix)]


def resize_nearest(img, new_h, new_w):
    h, w = img.shape
    if (h, w) == (new_h, new_w):
        return img
    ys = np.minimum((np.arange(new_h) * h) // new_h, h - 1)
    xs = np.minimum((np.arange(new_w) * w) // new_w, w - 1)
    return img[np.ix_(ys, xs)]


def to_pil_fit(arr, max_w, max_h):
    im = Image.fromarray(arr, mode="L")
    h, w = arr.shape
    s = min(max_w / w, max_h / h, 1.0)
    if s < 1.0:
        im = im.resize((max(1, int(w * s)), max(1, int(h * s))), Image.BILINEAR)
    return im