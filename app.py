import customtkinter as ctk

from tab_bench import BenchTab
from tab_bigdata import BigDataTab
from tab_polygons import PolygonsTab
from tab_segments import SegmentsTab
from tab_tests import TestsTab


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("ЛР5 — Алгоритмы отсечения отрезков и многоугольников")
        self.geometry("1360x820")
        self.minsize(1100, 700)
        self.theme = "light"
        self.f_head = ctk.CTkFont(size=14, weight="bold")
        self.f_small = ctk.CTkFont(size=12)
        self.f_mono = ctk.CTkFont(family="Consolas", size=12)
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=10, pady=(8, 0))
        ctk.CTkLabel(top, text="Отсечение отрезков и многоугольников", font=ctk.CTkFont(size=18, weight="bold")).pack(side="left")
        self.sw_theme = ctk.CTkSwitch(top, text="Тёмная тема", command=self.toggle_theme)
        self.sw_theme.pack(side="right")
        self.tabs = ctk.CTkTabview(self)
        self.tabs.pack(fill="both", expand=True, padx=8, pady=8)
        self.tab_seg = SegmentsTab(self.tabs.add("Отрезки"), self)
        self.tab_poly = PolygonsTab(self.tabs.add("Многоугольники"), self)
        self.tab_big = BigDataTab(self.tabs.add("500 000 отрезков"), self)
        self.tab_bench = BenchTab(self.tabs.add("Замеры"), self)
        self.tab_tests = TestsTab(self.tabs.add("Тесты"), self)

    def toggle_theme(self):
        dark = bool(self.sw_theme.get())
        self.theme = "dark" if dark else "light"
        ctk.set_appearance_mode("dark" if dark else "light")
        for t in (self.tab_seg, self.tab_poly, self.tab_big, self.tab_bench, self.tab_tests):
            t.set_theme(self.theme)
