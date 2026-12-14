import customtkinter as ctk

import cases
import poly_clip
import seg_clip
import selftest
from geometry import Ops, window_polygon


def _fmt(r):
    if r is None:
        return "—"
    return f"({r[1]:.3g}; {r[2]:.3g})–({r[3]:.3g}; {r[4]:.3g})"


class TestsTab:
    def __init__(self, parent, app):
        self.app = app
        self.parent = parent
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(1, weight=1)
        bar = ctk.CTkFrame(parent, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        ctk.CTkButton(bar, text="Угловые случаи: отрезки", width=200, command=self.show_segments).pack(side="left", padx=(0, 6))
        ctk.CTkButton(bar, text="Угловые случаи: многоугольники", width=230, command=self.show_polygons).pack(side="left", padx=(0, 6))
        ctk.CTkButton(bar, text="Полный самотест", width=160, command=self.run_selftest).pack(side="left")
        self.lbl = ctk.CTkLabel(bar, text="", anchor="w")
        self.lbl.pack(side="left", padx=12)
        self.txt = ctk.CTkTextbox(parent, font=app.f_mono, wrap="none")
        self.txt.grid(row=1, column=0, sticky="nsew")
        self.show_segments()

    def set_theme(self, theme):
        pass

    def put(self, text):
        self.txt.configure(state="normal")
        self.txt.delete("1.0", "end")
        self.txt.insert("1.0", text)
        self.txt.configure(state="disabled")

    def show_segments(self):
        algs = selftest._algs(cases.WINDOW)
        names = list(algs.keys())
        head = f"{'Случай':<46}{'Ожидается':<26}" + "".join(f"{n[:12]:<14}" for n in names)
        L = [f"Окно {cases.WINDOW}, ε = 1e-7", head, "-" * len(head)]
        bad = 0
        for name, marker, seg, exp in cases.SEGMENT_CASES:
            row = f"{name[:44]:<46}{_fmt(None if exp is None else (True,) + tuple(exp)):<26}"
            for n in names:
                r = algs[n](seg[0], seg[1], seg[2], seg[3], cases.WINDOW, Ops())
                ok = selftest._same(r, exp)
                bad += 0 if ok else 1
                row += f"{'OK' if ok else 'ОШИБКА':<14}"
            L.append(row)
        L.append("")
        L.append(f"Расхождений с ожидаемым: {bad}")
        self.lbl.configure(text="отрезки: расхождений нет" if bad == 0 else f"расхождений: {bad}")
        self.put("\n".join(L))

    def show_polygons(self):
        head = f"{'Случай':<52}{'частей':>8}{'дыр':>6}{'площадь':>12}{'ожид.':>12}{'итог':>8}"
        L = [head, "-" * len(head)]
        bad = 0
        for c in cases.POLYGON_CASES:
            res, used = poly_clip.weiler_atherton_checked(c["rings"], window_polygon(c["win"]))
            holes = sum(len(i["holes"]) for i in res)
            area = poly_clip.result_area(res)
            ok = len(res) == c["parts"] and holes == c["holes"] and (c["area"] is None or abs(area - c["area"]) < 1e-6)
            bad += 0 if ok else 1
            exp = "—" if c["area"] is None else f"{c['area']:.4g}"
            L.append(f"{c['name'][:50]:<52}{len(res):>8}{holes:>6}{area:>12.4g}{exp:>12}{'OK' if ok else 'ОШИБКА':>8}")
        L.append("")
        L.append(f"Расхождений с ожидаемым: {bad}")
        self.lbl.configure(text="многоугольники: расхождений нет" if bad == 0 else f"расхождений: {bad}")
        self.put("\n".join(L))

    def run_selftest(self):
        self.lbl.configure(text="выполняется…")
        self.parent.update_idletasks()
        res = selftest.run_all()
        ok = all(r[1] for r in res)
        self.lbl.configure(text="самотест пройден" if ok else "есть ошибки")
        self.put(selftest.format_report(res))
