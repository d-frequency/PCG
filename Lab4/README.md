# Лабораторная работа 4 — Базовые растровые алгоритмы

Приложение (Python + CustomTkinter): пошаговый алгоритм, ЦДА, Брезенхем (отрезок и окружность),
Ву (сглаживание), Кастл–Питвей (эллипсы, гиперболы, параболы, кривые общего вида).

## Запуск

    pip install -r requirements.txt
    python main.py

Самопроверка без окна: `python main.py --selftest` (то же — кнопка на вкладке «Самопроверка»).

## Сборка .exe

На Windows выполнить `build_exe.bat` (или вручную):

    python -m PyInstaller --noconfirm --clean --onefile --noconsole --name RasterLab4 --collect-all customtkinter main.py

Результат: `dist\RasterLab4.exe`. Python на целевом компьютере не нужен.
Windows XP: CustomTkinter требует Python 3.7+, а он на XP не работает, поэтому exe рассчитан на Windows 7 и новее.

## Модули

| Файл | Назначение |
|---|---|
| raster_engine.py | RasterEngine: чистые алгоритмы, пишут только через `target.set_pixel(x, y, intensity)` |
| virtual_grid.py | VirtualGrid: двумерный массив интенсивностей, сброс и накопление счётчиков |
| grid_painter.py | GridPainter: рисует увеличенные квадраты, сетку, оси и подписи по данным VirtualGrid |
| explain.py | таблицы «сопроводительных вычислений» по шагам каждого алгоритма |
| benchmark.py | стресс-тест: 100 000 отрезков (все 8 октантов) и 50 000 окружностей, `time.perf_counter()` |
| charts.py | графики бенчмарка на Canvas (без matplotlib) |
| app.py, main.py | интерфейс и точка входа |
| selftest.py | проверка алгоритмов по определениям (все октанты, симметрия, замкнутость кривых) |

## Отчёт

[Отчёт по лабораторной работе № 4](Отчет_ЛР4_Сложинский.docx)
