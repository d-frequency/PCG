import numpy as np

from parallel import run_bands


def histogram(img):
    parts = []

    def job(r0, r1):
        parts.append(np.bincount(img[r0:r1].ravel(), minlength=256))

    run_bands(job, img.shape[0])
    return np.sum(parts, axis=0).astype(np.int64)


def stats(img, hist=None):
    if hist is None:
        hist = histogram(img)
    n = hist.sum()
    levels = np.arange(256, dtype=np.float64)
    mean = float((levels * hist).sum() / n)
    var = float((((levels - mean) ** 2) * hist).sum() / n)
    nz = np.nonzero(hist)[0]
    return {
        "mean": mean,
        "std": var ** 0.5,
        "min": int(nz[0]),
        "max": int(nz[-1]),
        "n": int(n),
    }


def percentile_bounds(hist, low_pct, high_pct):
    n = hist.sum()
    cdf = np.cumsum(hist)
    lo = int(np.searchsorted(cdf, n * low_pct / 100.0, side="left"))
    hi = int(np.searchsorted(cdf, n * high_pct / 100.0, side="left"))
    lo = min(max(lo, 0), 255)
    hi = min(max(hi, 0), 255)
    if hi <= lo:
        hi = min(lo + 1, 255)
        lo = max(hi - 1, 0)
    return lo, hi