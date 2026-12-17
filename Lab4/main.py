# -*- coding: utf-8 -*-
"""Точка входа: Лабораторная работа 4 — базовые растровые алгоритмы (CustomTkinter)."""
import sys


def main() -> None:
    if "--selftest" in sys.argv:           # консольная самопроверка без окна
        import selftest
        res = selftest.run_all()
        print(selftest.format_report(res))
        sys.exit(0 if all(ok for _, ok, _ in res) else 1)
    import customtkinter as ctk
    from app import App

    ctk.set_appearance_mode("light")
    ctk.set_default_color_theme("blue")
    App().mainloop()


if __name__ == "__main__":
    main()
