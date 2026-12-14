import os
import sys

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter


def phantom(h, w, rng):
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (x / w - 0.5) * 2
    ny = (y / h - 0.5) * 2
    img = np.zeros((h, w), np.float32)

    body = (nx / 0.88) ** 2 + (ny / 0.98) ** 2 < 1
    img[body] = 0.55

    for sx in (-1, 1):
        lung = ((nx - sx * 0.40) / 0.30) ** 2 + ((ny + 0.05) / 0.62) ** 2 < 1
        img[lung] = 0.22
    heart = ((nx + 0.18) / 0.26) ** 2 + ((ny - 0.30) / 0.30) ** 2 < 1
    img[heart] = 0.62
    spine = (np.abs(nx) < 0.05) & body
    img[spine] = 0.85

    for k in range(9):
        c = -0.75 + k * 0.17
        curve = c + 0.35 * nx ** 2
        rib = np.abs(ny - curve) < 0.018
        rib &= (np.abs(nx) > 0.07) & (np.abs(nx) < 0.78) & body
        img[rib] = np.maximum(img[rib], 0.72)

    img = gaussian_filter(img, sigma=max(1.0, h / 220))
    img += gaussian_filter(rng.normal(0, 1, (h, w)).astype(np.float32), h / 40) * 0.05
    return np.clip(img, 0, 1)


def to_u8(a):
    return np.clip(np.rint(a * 255), 0, 255).astype(np.uint8)


def make(out_dir):
    os.makedirs(out_dir, exist_ok=True)
    rng = np.random.default_rng(6)
    jobs = []

    def add(name, h, w, fn):
        base = phantom(h, w, rng)
        a = fn(base, h, w)
        path = os.path.join(out_dir, name)
        Image.fromarray(to_u8(a), "L").save(path)
        jobs.append((name, w, h))

    ygrid = lambda h, w: np.mgrid[0:h, 0:w][1].astype(np.float32) / w
    add("xray_256_normal.png", 256, 256, lambda a, h, w: a)
    add("xray_512_lowcontrast.png", 512, 512, lambda a, h, w: 0.38 + 0.22 * a)
    add("xray_512_noisy.png", 512, 512,
        lambda a, h, w: a + rng.normal(0, 0.07, a.shape).astype(np.float32))
    add("xray_1024_uneven_light.png", 1024, 1024,
        lambda a, h, w: a * (0.25 + 0.95 * ygrid(h, w)))
    add("xray_1024_blurred.png", 1024, 1024,
        lambda a, h, w: gaussian_filter(a, 6))
    add("xray_1024_normal.png", 1024, 1024, lambda a, h, w: a)
    add("xray_2048_uneven_noisy.png", 2048, 2048,
        lambda a, h, w: a * (0.3 + 0.9 * ygrid(h, w))
        + rng.normal(0, 0.05, a.shape).astype(np.float32))
    add("xray_2500x3000_lowcontrast.png", 3000, 2500,
        lambda a, h, w: 0.30 + 0.30 * a)
    return jobs


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "test_images"
    for name, w, h in make(out):
        print(f"{name:36s} {w}x{h}")