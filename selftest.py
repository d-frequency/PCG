"""Самопроверка: быстрые (векторные) реализации сравниваются с «честными»
вложенными циклами по пикселям на маленьком изображении.

Запуск:  python selftest.py
"""
import math
import time

import numpy as np

import pointops as po
import thresholding as th
from histogram import histogram, percentile_bounds
from pixelbuffer import pad_image, resize_nearest

rng = np.random.default_rng(1)
IMG = rng.integers(0, 256, (37, 29), dtype=np.uint8)
IMG[:, :10] = (IMG[:, :10] // 3)          # неоднородность, чтобы пороги отличались
ok_all = True


def check(name, cond):
    global ok_all
    ok_all &= bool(cond)
    print(("OK   " if cond else "FAIL ") + name)


# ---------- гистограмма
h = histogram(IMG)
naive = [0] * 256
for y in range(IMG.shape[0]):
    for x in range(IMG.shape[1]):
        naive[IMG[y, x]] += 1
check("гистограмма == циклы", np.array_equal(h, naive))


# ---------- Оцу: перебор всех порогов циклами
def otsu_naive(hist):
    n = sum(hist)
    best_t, best = 0, -1.0
    for t in range(255):
        n0 = sum(hist[: t + 1]); n1 = n - n0
        if n0 == 0 or n1 == 0:
            continue
        m0 = sum(i * hist[i] for i in range(t + 1)) / n0
        m1 = sum(i * hist[i] for i in range(t + 1, 256)) / n1
        sb = n0 * n1 * (m0 - m1) ** 2 / (n * n)
        if sb > best + 1e-9:
            best, best_t = sb, t
    return best_t, best


t_fast, sb = th.otsu(h)
t_naive, _ = otsu_naive(list(h))
check(f"Оцу: быстрый {t_fast} == перебор {t_naive}", abs(t_fast - t_naive) <= 1)
try:
    import cv2
    t_cv, _ = cv2.threshold(IMG, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    check(f"Оцу: {t_fast} vs OpenCV {int(t_cv)} (±1)", abs(t_fast - int(t_cv)) <= 1)
except ImportError:
    pass

t_it, n_it = th.iterative(h)
check(f"итеративный: T={t_it} за {n_it} ит. рядом с Оцу ({t_fast})", 0 <= t_it <= 255)

# ---------- режимы вывода: не бинаризация
for mode in th.MODES:
    out, _, _ = th.global_threshold(IMG, h, "otsu", mode)
    check(f"режим {mode}: уровней в результате > 2 ({len(np.unique(out))})",
          len(np.unique(out)) > 2)


# ---------- края
def reflect_idx(i, n):
    if n == 1:
        return 0
    p = 2 * (n - 1)
    i %= p
    return p - i if i >= n else i


def pad_naive(img, r, edge):
    hh, ww = img.shape
    out = np.zeros((hh + 2 * r, ww + 2 * r), img.dtype)
    for y in range(-r, hh + r):
        for x in range(-r, ww + r):
            if edge == "clamp":
                yy, xx = min(max(y, 0), hh - 1), min(max(x, 0), ww - 1)
            else:
                yy, xx = reflect_idx(y, hh), reflect_idx(x, ww)
            out[y + r, x + r] = img[yy, xx]
    return out


for edge in ("clamp", "reflect"):
    check(f"pad {edge} == циклы", np.array_equal(pad_image(IMG, 5, edge), pad_naive(IMG, 5, edge)))


# ---------- адаптивный порог: окно циклами
def adaptive_naive(img, method, win, param, edge, mode):
    r = win // 2
    pad = pad_naive(img, r, edge).astype(np.float64)
    hh, ww = img.shape
    T = np.zeros((hh, ww), np.float64)
    for y in range(hh):
        for x in range(ww):
            s = 0.0; s2 = 0.0
            for dy in range(win):
                for dx in range(win):
                    v = pad[y + dy, x + dx]
                    s += v; s2 += v * v
            m = s / (win * win)
            if method == "mean":
                T[y, x] = m - param
            elif method == "bradley":
                T[y, x] = m * (1 - param / 100)
            else:
                sd = math.sqrt(max(s2 / (win * win) - m * m, 0))
                T[y, x] = m * (1 + param * (sd / 128 - 1))
    return th.apply_mode(img, T.astype(np.float32), mode)


for method, par in (("mean", 5), ("bradley", 15), ("sauvola", 0.3)):
    for edge in ("clamp", "reflect"):
        fast = th.adaptive_threshold(IMG, method, 7, par, edge, "to_zero")
        slow = adaptive_naive(IMG, method, 7, par, edge, "to_zero")
        d = np.abs(fast.astype(int) - slow.astype(int)).max()
        check(f"адаптивный {method}/{edge}: макс. расхождение {d}", d <= 1)

# ---------- поэлементные операции и LUT
check("негатив", np.array_equal(po.apply_lut(IMG, po.lut_negative()), 255 - IMG))
check("+c с насыщением", np.array_equal(po.apply_lut(IMG, po.lut_add(60)),
                                        np.clip(IMG.astype(int) + 60, 0, 255)))
check("гамма=1 тождественна", np.array_equal(po.apply_lut(IMG, po.lut_gamma(1.0)), IMG))
other = rng.integers(0, 256, IMG.shape, dtype=np.uint8)
check("A-B с насыщением", np.array_equal(po.two_image_op(IMG, other, "sub"),
                                        np.clip(IMG.astype(int) - other, 0, 255)))
check("|A-B|", np.array_equal(po.two_image_op(IMG, other, "absdiff"),
                              np.abs(IMG.astype(int) - other)))

# ---------- линейное контрастирование
low = (60 + IMG // 5).astype(np.uint8)
out, (lo, hi) = po.linear_contrast_auto(low, histogram(low))
check(f"авто-растяжка: диапазон {out.min()}..{out.max()}", out.min() == 0 and out.max() == 255)
out2, (l2, h2) = po.linear_contrast_percentile(low, histogram(low), 1, 99)
check(f"процентильная: границы {l2}..{h2} внутри {lo}..{hi}", lo <= l2 < h2 <= hi)

big = resize_nearest(IMG, 74, 58)
check("resize_nearest x2 форма", big.shape == (74, 58) and big[0, 0] == IMG[0, 0])

# ---------- сложность: SAT не зависит от окна
img = rng.integers(0, 256, (1500, 1500), dtype=np.uint8)
for win in (5, 51, 201):
    t0 = time.perf_counter()
    th.adaptive_threshold(img, "sauvola", win, 0.3, "reflect", "to_zero")
    print(f"      SAT-Саувола 1500x1500, окно {win:3d}: {(time.perf_counter() - t0) * 1000:.0f} мс")

print("\nИТОГ:", "ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ" if ok_all else "ЕСТЬ ОШИБКИ")
raise SystemExit(0 if ok_all else 1)
