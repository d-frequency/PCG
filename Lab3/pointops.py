import numpy as np

from histogram import percentile_bounds
from parallel import run_bands


def _lut_to_u8(values):
    return np.clip(np.rint(values), 0, 255).astype(np.uint8)


def apply_lut(img, lut):
    out = np.empty_like(img)

    def job(r0, r1):
        out[r0:r1] = lut[img[r0:r1]]

    run_bands(job, img.shape[0])
    return out


def lut_add(c):
    return _lut_to_u8(np.arange(256) + c)


def lut_mul(k):
    return _lut_to_u8(np.arange(256) * k)


def lut_negative():
    return _lut_to_u8(255 - np.arange(256))


def lut_log(c=1.0):
    i = np.arange(256, dtype=np.float64)
    return _lut_to_u8(c * 255.0 * np.log1p(i) / np.log(256.0))


def lut_gamma(gamma):
    i = np.arange(256, dtype=np.float64) / 255.0
    return _lut_to_u8(255.0 * np.power(i, gamma))


TWO_IMAGE_OPS = {
    "add": "A + B (с насыщением)",
    "sub": "A - B (с насыщением)",
    "absdiff": "|A - B|",
    "mul": "A * B / 255",
    "avg": "(A + B) / 2",
    "min": "min(A, B)",
    "max": "max(A, B)",
}


def two_image_op(a, b, op):
    out = np.empty_like(a)

    def job(r0, r1):
        x = a[r0:r1].astype(np.int32)
        y = b[r0:r1].astype(np.int32)
        if op == "add":
            r = x + y
        elif op == "sub":
            r = x - y
        elif op == "absdiff":
            r = np.abs(x - y)
        elif op == "mul":
            r = (x * y + 127) // 255
        elif op == "avg":
            r = (x + y + 1) // 2
        elif op == "min":
            r = np.minimum(x, y)
        elif op == "max":
            r = np.maximum(x, y)
        else:
            raise ValueError(op)
        out[r0:r1] = np.clip(r, 0, 255).astype(np.uint8)

    run_bands(job, a.shape[0])
    return out


def lut_linear(in_lo, in_hi, out_lo=0, out_hi=255):
    if in_hi <= in_lo:
        in_hi = in_lo + 1
    i = np.arange(256, dtype=np.float64)
    f = out_lo + (i - in_lo) * (out_hi - out_lo) / float(in_hi - in_lo)
    f = np.where(i <= in_lo, out_lo, np.where(i >= in_hi, out_hi, f))
    return _lut_to_u8(f)


def linear_contrast_auto(img, hist):
    nz = np.nonzero(hist)[0]
    lo, hi = int(nz[0]), int(nz[-1])
    return apply_lut(img, lut_linear(lo, hi)), (lo, hi)


def linear_contrast_percentile(img, hist, low_pct, high_pct):
    lo, hi = percentile_bounds(hist, low_pct, high_pct)
    return apply_lut(img, lut_linear(lo, hi)), (lo, hi)


def linear_contrast_manual(img, in_lo, in_hi, out_lo, out_hi):
    return apply_lut(img, lut_linear(in_lo, in_hi, out_lo, out_hi))