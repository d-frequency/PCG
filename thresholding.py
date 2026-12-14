"""Пороговая обработка БЕЗ бинаризации (Processing Layer).

Глобальная:  метод Оцу, итеративный метод (Ридлер-Калвард / ISODATA).
Адаптивная:  локальный порог в скользящем окне через интегральное
             изображение (SAT): среднее-C, Брэдли-Рот, Саувола.

Бинаризация (результат только из двух значений 0/255) НЕ выполняется:
порог T лишь делит пиксели на два класса, а режим вывода (apply_mode)
сохраняет внутри классов исходные градации яркости.
"""
import numpy as np

from parallel import run_bands
from pixelbuffer import pad_image

# ----------------------------------------------------- режимы вывода ------
MODES = {
    "to_zero": "Оставить светлее порога (тёмное -> 0)",
    "to_zero_inv": "Оставить темнее порога (светлое -> 0)",
    "trunc": "Усечение: min(I, T)",
    "stretch": "Растяжка классов (тёмный 0..127, светлый 128..255)",
}
ADAPTIVE_EXTRA_MODES = {
    "diff": "Разность с локальным порогом: 128 + g*(I - T)",
    "map": "Карта локального порога T(x, y)",
}


def apply_mode(img, T, mode, gain=2.0):
    """Применяет порог T (число или массив той же формы) к изображению.

    Ни в одном режиме результат не сводится к двум уровням.
    """
    i = img.astype(np.float32)
    if mode == "to_zero":
        out = np.where(i > T, i, 0.0)
    elif mode == "to_zero_inv":
        out = np.where(i <= T, i, 0.0)
    elif mode == "trunc":
        out = np.minimum(i, T)
    elif mode == "stretch":
        t_lo = np.maximum(T, 1.0)
        t_hi = np.maximum(255.0 - T, 1.0)
        below = 127.0 * i / t_lo
        above = 128.0 + 127.0 * (i - T) / t_hi
        out = np.where(i <= T, below, above)
    elif mode == "diff":
        out = 128.0 + gain * (i - T)
    elif mode == "map":
        out = np.broadcast_to(np.asarray(T, dtype=np.float32), i.shape)
    else:
        raise ValueError(mode)
    return np.clip(np.rint(out), 0, 255).astype(np.uint8)


# ------------------------------------------------------- глобальные -------
def otsu(hist):
    """Метод Оцу: порог максимизирует межклассовую дисперсию.

        sigma_b^2(t) = (mu_T * omega(t) - mu(t))^2 / (omega(t) * (1 - omega(t)))

    Возвращает (t, массив sigma_b^2 по уровням). Класс 0: I <= t.
    """
    p = hist.astype(np.float64) / hist.sum()
    levels = np.arange(256, dtype=np.float64)
    omega = np.cumsum(p)
    mu = np.cumsum(levels * p)
    mu_t = mu[-1]
    denom = omega * (1.0 - omega)
    with np.errstate(divide="ignore", invalid="ignore"):
        sb = np.where(denom > 1e-12, (mu_t * omega - mu) ** 2 / denom, 0.0)
    best = np.flatnonzero(sb >= sb.max() - 1e-9 * max(sb.max(), 1.0))
    return int(best[len(best) // 2]), sb  # середина плато при равных значениях


def iterative(hist, eps=0.5, max_iter=200):
    """Итеративный метод: T = (m_тёмных + m_светлых) / 2 до сходимости.

    Возвращает (t, число итераций).
    """
    levels = np.arange(256, dtype=np.float64)
    h = hist.astype(np.float64)
    t = float((levels * h).sum() / h.sum())  # старт: средняя яркость
    for it in range(1, max_iter + 1):
        ti = int(t)
        n0, n1 = h[: ti + 1].sum(), h[ti + 1:].sum()
        if n0 == 0 or n1 == 0:
            break
        m0 = (levels[: ti + 1] * h[: ti + 1]).sum() / n0
        m1 = (levels[ti + 1:] * h[ti + 1:]).sum() / n1
        t_new = 0.5 * (m0 + m1)
        done = abs(t_new - t) < eps
        t = t_new
        if done:
            return int(t), it
    return int(t), max_iter


def global_threshold(img, hist, method, mode, gain=2.0):
    """method: "otsu" | "iterative". Возвращает (результат, T, инфо-словарь)."""
    if method == "otsu":
        t, sb = otsu(hist)
        info = {"sigma_b": sb}
    elif method == "iterative":
        t, it = iterative(hist)
        info = {"iterations": it}
    else:
        raise ValueError(method)
    out = np.empty_like(img)

    def job(r0, r1):
        out[r0:r1] = apply_mode(img[r0:r1], float(t), mode, gain)

    run_bands(job, img.shape[0])
    return out, t, info


# ------------------------------------------------------- адаптивная -------
def integral_image(a):
    """Интегральное изображение S (H+1 x W+1):
    S[y, x] = сумма a[0:y, 0:x]; первая строка и столбец - нули."""
    h, w = a.shape
    s = np.zeros((h + 1, w + 1), dtype=np.int64)
    np.cumsum(a, axis=0, out=s[1:, 1:])
    np.cumsum(s[1:, 1:], axis=1, out=s[1:, 1:])
    return s


def _window_sum(s, win, h, w, r0, r1):
    """Суммы по окнам win x win для строк r0..r1 исходного изображения:
    четыре обращения к SAT на пиксель, то есть O(1) независимо от размера окна."""
    return (s[win + r0:win + r1, win:win + w]
            - s[r0:r1, win:win + w]
            - s[win + r0:win + r1, 0:w]
            + s[r0:r1, 0:w])


ADAPTIVE_METHODS = {
    "mean": "Среднее в окне минус C",
    "bradley": "Брэдли-Рот: T = m * (1 - p)",
    "sauvola": "Саувола: T = m * (1 + k * (s / 128 - 1))",
}


def adaptive_threshold(img, method, window, param, edge, mode, gain=2.0):
    """Адаптивная обработка с порогом T(x, y), вычисляемым в окне window x window.

    method: "mean" (param = C), "bradley" (param = p, %), "sauvola" (param = k)
    edge:   "clamp" | "reflect" - как достраивается окно у границы
    Возвращает массив uint8 той же формы.
    """
    h, w = img.shape
    r = window // 2
    win = 2 * r + 1
    pad = pad_image(img, r, edge).astype(np.int64)
    s1 = integral_image(pad)
    s2 = integral_image(pad * pad) if method == "sauvola" else None
    del pad
    area = float(win * win)
    out = np.empty_like(img)

    def job(r0, r1):
        m = _window_sum(s1, win, h, w, r0, r1) / area
        if method == "mean":
            t = m - param
        elif method == "bradley":
            t = m * (1.0 - param / 100.0)
        elif method == "sauvola":
            var = _window_sum(s2, win, h, w, r0, r1) / area - m * m
            sd = np.sqrt(np.maximum(var, 0.0))
            t = m * (1.0 + param * (sd / 128.0 - 1.0))
        else:
            raise ValueError(method)
        out[r0:r1] = apply_mode(img[r0:r1], t.astype(np.float32), mode, gain)

    run_bands(job, h)
    return out
