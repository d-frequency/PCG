# -*- coding: utf-8 -*-
"""
VirtualGrid — виртуальный растр: двумерная матрица пикселей.

Алгоритмы RasterEngine только заполняют эту матрицу через set_pixel;
интерфейс рисует её содержимое уже после работы алгоритма (GridPainter).

Логические координаты: x ∈ [x_min, x_min + width − 1], y ∈ [y_min, y_min + height − 1].
По умолчанию начало координат лежит в центре растра. Внутри данные хранятся
в плоском списке (строка за строкой), индекс = (y − y_min)·width + (x − x_min).

Два режима работы:
  * режим рисования  — пиксель хранит максимум интенсивности (0…1) и запоминается
                       список закрашенных ячеек, чтобы быстро отдавать их painter'у;
  * режим накопления — пиксель суммирует обращения; используется бенчмарком, где
                       важна только скорость записи (без учёта интерфейса).
"""
from typing import Iterator, List, Optional, Tuple


class VirtualGrid:
    def __init__(
        self,
        width: int,
        height: int,
        x_min: Optional[int] = None,
        y_min: Optional[int] = None,
        accumulate: bool = False,
    ) -> None:
        if width < 1 or height < 1:
            raise ValueError("Размер растра должен быть положительным")
        self.width = int(width)
        self.height = int(height)
        self.x_min = -(self.width // 2) if x_min is None else int(x_min)
        self.y_min = -(self.height // 2) if y_min is None else int(y_min)
        self.x_max = self.x_min + self.width - 1
        self.y_max = self.y_min + self.height - 1
        self.accumulate = accumulate
        self.data: List[float] = [0.0] * (self.width * self.height)
        self.touched: List[int] = []
        # Привязка метода к экземпляру: вызов grid.set_pixel(x, y, v) идёт без
        # лишней проверки режима.
        self.set_pixel = self._set_add if accumulate else self._set_max

    # ----- запись --------------------------------------------------------
    def _set_max(self, x: int, y: int, intensity: float = 1.0) -> None:
        """Режим рисования: пиксель хранит максимум интенсивности; вне растра — игнор."""
        if self.x_min <= x <= self.x_max and self.y_min <= y <= self.y_max:
            i = (y - self.y_min) * self.width + (x - self.x_min)
            old = self.data[i]
            if old == 0.0:
                if intensity <= 0.0:
                    return
                self.touched.append(i)
            if intensity > old:
                self.data[i] = intensity

    def _set_add(self, x: int, y: int, intensity: float = 1.0) -> None:
        """Режим накопления (бенчмарк): суммируется число/вес обращений к пикселю."""
        if self.x_min <= x <= self.x_max and self.y_min <= y <= self.y_max:
            self.data[(y - self.y_min) * self.width + (x - self.x_min)] += intensity

    # ----- чтение --------------------------------------------------------
    def in_bounds(self, x: int, y: int) -> bool:
        return self.x_min <= x <= self.x_max and self.y_min <= y <= self.y_max

    def get(self, x: int, y: int) -> float:
        if not self.in_bounds(x, y):
            return 0.0
        return self.data[(y - self.y_min) * self.width + (x - self.x_min)]

    def pixels(self) -> Iterator[Tuple[int, int, float]]:
        """Закрашенные пиксели (x, y, интенсивность). В режиме накопления — полный перебор."""
        w = self.width
        if self.accumulate:
            for i, v in enumerate(self.data):
                if v:
                    yield i % w + self.x_min, i // w + self.y_min, v
        else:
            for i in self.touched:
                yield i % w + self.x_min, i // w + self.y_min, self.data[i]

    def filled_set(self, threshold: float = 0.0) -> set:
        """Множество координат пикселей, интенсивность которых строго больше порога."""
        return {(x, y) for x, y, v in self.pixels() if v > threshold}

    def count_filled(self) -> int:
        if self.accumulate:
            return sum(1 for v in self.data if v)
        return len(self.touched)

    def total_hits(self) -> float:
        """Сумма всех значений матрицы (для режима накопления — число обращений)."""
        return sum(self.data)

    # ----- сброс ---------------------------------------------------------
    def clear(self) -> None:
        """Сброс матрицы. В режиме рисования обнуляются только затронутые ячейки."""
        if self.accumulate or len(self.touched) * 8 > len(self.data):
            self.data = [0.0] * (self.width * self.height)
        else:
            d = self.data
            for i in self.touched:
                d[i] = 0.0
        self.touched = []

    def resize(self, width: int, height: int) -> None:
        """Новая матрица другого размера (старое содержимое теряется)."""
        self.__init__(width, height, accumulate=self.accumulate)

    # ----- служебное -----------------------------------------------------
    def extent(self) -> Tuple[int, int, int, int]:
        return self.x_min, self.y_min, self.x_max, self.y_max

    def memory_bytes(self) -> int:
        return len(self.data) * 8

    def to_text(self, x0: int, y0: int, x1: int, y1: int, on: str = "#", off: str = ".") -> str:
        """Текстовая «картинка» окна растра (для отладки и тестов); y растёт вверх."""
        rows = []
        for y in range(y1, y0 - 1, -1):
            rows.append("".join(on if self.get(x, y) > 0 else off for x in range(x0, x1 + 1)))
        return "\n".join(rows)
