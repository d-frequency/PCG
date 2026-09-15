import customtkinter as ctk
from tkinter import colorchooser

ctk.set_appearance_mode("light")
ctk.set_default_color_theme("blue")

ILLUMINANTS = {
    "D65": {
        "X": 95.047, "Y": 100.0, "Z": 108.883,
        "M": [
            [0.4124564, 0.3575761, 0.1804375],
            [0.2126729, 0.7151522, 0.0721750],
            [0.0193339, 0.1191920, 0.9503041]
        ],
        "M_inv": [
            [3.2404542, -1.5371385, -0.4985314],
            [-0.9692660, 1.8760108, 0.0415560],
            [0.0556434, -0.2040259, 1.0572252]
        ]
    },
    "D50": {
        "X": 96.422, "Y": 100.0, "Z": 82.521,
        "M": [
            [0.4360747, 0.3850649, 0.1430804],
            [0.2225045, 0.7168786, 0.0606169],
            [0.0139322, 0.0971045, 0.7141733]
        ],
        "M_inv": [
            [3.1338561, -1.6168667, -0.4906146],
            [-0.9787684, 1.9161415, 0.0334540],
            [0.0719453, -0.2289914, 1.4052427]
        ]
    },
    "E": {
        "X": 100.0, "Y": 100.0, "Z": 100.0,
        "M": [
            [0.4887180, 0.3106803, 0.2006017],
            [0.1762044, 0.8129847, 0.0108109],
            [0.0000000, 0.0102048, 0.9897952]
        ],
        "M_inv": [
            [2.3706743, -0.9000405, -0.4706338],
            [-0.5138850, 1.4253036, 0.0885814],
            [0.0052982, -0.0146949, 1.0093968]
        ]
    }
}

LAB_EPS = 0.008856
LAB_KAPPA = 7.787


class ColorMath:
    @staticmethod
    def rgb_to_cmyk(r, g, b, algorithm="UCR"):
        r_, g_, b_ = r / 255.0, g / 255.0, b / 255.0
        c0 = 1.0 - r_
        m0 = 1.0 - g_
        y0 = 1.0 - b_

        if algorithm == "GCR":
            gray = min(c0, m0, y0)
            c = c0 - gray
            m = m0 - gray
            y = y0 - gray
            k = (1.0 - max(r_, g_, b_)) + gray
            if k > 1.0:
                k = 1.0
        else:
            k = min(c0, m0, y0)
            if k >= 1.0:
                return 0.0, 0.0, 0.0, 100.0
            c = (c0 - k) / (1.0 - k)
            m = (m0 - k) / (1.0 - k)
            y = (y0 - k) / (1.0 - k)

        return c * 100.0, m * 100.0, y * 100.0, k * 100.0

    @staticmethod
    def cmyk_to_rgb(c, m, y, k):
        c_, m_, y_, k_ = c / 100.0, m / 100.0, y / 100.0, k / 100.0
        r = 255 * (1.0 - c_) * (1.0 - k_)
        g = 255 * (1.0 - m_) * (1.0 - k_)
        b = 255 * (1.0 - y_) * (1.0 - k_)
        return r, g, b

    @staticmethod
    def rgb_to_hls(r, g, b):
        r_, g_, b_ = r / 255.0, g / 255.0, b / 255.0
        max_c, min_c = max(r_, g_, b_), min(r_, g_, b_)
        l = (max_c + min_c) / 2.0
        if max_c == min_c:
            return 0.0, l * 100.0, 0.0
        d = max_c - min_c
        s = d / (2.0 - max_c - min_c) if l > 0.5 else d / (max_c + min_c)
        if max_c == r_:
            h = (g_ - b_) / d + (6.0 if g_ < b_ else 0.0)
        elif max_c == g_:
            h = (b_ - r_) / d + 2.0
        else:
            h = (r_ - g_) / d + 4.0
        return h * 60.0, l * 100.0, s * 100.0

    @staticmethod
    def hls_to_rgb(h, l, s):
        h_, l_, s_ = h / 360.0, l / 100.0, s / 100.0
        if s_ == 0:
            v = l_ * 255.0
            return v, v, v
        q = l_ * (1.0 + s_) if l_ < 0.5 else l_ + s_ - l_ * s_
        p = 2.0 * l_ - q

        def hue2rgb(p, q, t):
            if t < 0.0: t += 1.0
            if t > 1.0: t -= 1.0
            if t < 1.0 / 6.0: return p + (q - p) * 6.0 * t
            if t < 1.0 / 2.0: return q
            if t < 2.0 / 3.0: return p + (q - p) * (2.0 / 3.0 - t) * 6.0
            return p

        r = hue2rgb(p, q, h_ + 1.0 / 3.0)
        g = hue2rgb(p, q, h_)
        b = hue2rgb(p, q, h_ - 1.0 / 3.0)
        return r * 255.0, g * 255.0, b * 255.0

    @staticmethod
    def rgb_to_xyz(r, g, b, illuminant="D65"):
        r_, g_, b_ = r / 255.0, g / 255.0, b / 255.0

        def gamma(c):
            return ((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92

        r_, g_, b_ = gamma(r_), gamma(g_), gamma(b_)
        m = ILLUMINANTS[illuminant]["M"]
        x = m[0][0] * r_ + m[0][1] * g_ + m[0][2] * b_
        y = m[1][0] * r_ + m[1][1] * g_ + m[1][2] * b_
        z = m[2][0] * r_ + m[2][1] * g_ + m[2][2] * b_
        return x * 100.0, y * 100.0, z * 100.0

    @staticmethod
    def xyz_to_rgb(x, y, z, illuminant="D65"):
        x_, y_, z_ = x / 100.0, y / 100.0, z / 100.0
        m = ILLUMINANTS[illuminant]["M_inv"]
        r_ = m[0][0] * x_ + m[0][1] * y_ + m[0][2] * z_
        g_ = m[1][0] * x_ + m[1][1] * y_ + m[1][2] * z_
        b_ = m[2][0] * x_ + m[2][1] * y_ + m[2][2] * z_

        def gamma_inv(c):
            return 1.055 * (c ** (1.0 / 2.4)) - 0.055 if c > 0.0031308 else 12.92 * c

        r_, g_, b_ = gamma_inv(r_), gamma_inv(g_), gamma_inv(b_)
        return r_ * 255.0, g_ * 255.0, b_ * 255.0

    @staticmethod
    def xyz_to_lab(x, y, z, illuminant="D65"):
        ref = ILLUMINANTS[illuminant]
        xr, yr, zr = x / ref["X"], y / ref["Y"], z / ref["Z"]

        def f(t):
            return t ** (1.0 / 3.0) if t > LAB_EPS else (LAB_KAPPA * t + 16.0 / 116.0)

        fx, fy, fz = f(xr), f(yr), f(zr)
        l = 116.0 * fy - 16.0
        a = 500.0 * (fx - fy)
        b = 200.0 * (fy - fz)
        return l, a, b

    @staticmethod
    def lab_to_xyz(l, a, b, illuminant="D65"):
        ref = ILLUMINANTS[illuminant]
        fy = (l + 16.0) / 116.0
        fx = a / 500.0 + fy
        fz = fy - b / 200.0

        def f_inv(t):
            return t ** 3 if t ** 3 > LAB_EPS else (t - 16.0 / 116.0) / LAB_KAPPA

        x = ref["X"] * f_inv(fx)
        y = ref["Y"] * f_inv(fy)
        z = ref["Z"] * f_inv(fz)
        return x, y, z


def apply_strategy(values, lo, hi, strategy="Clipping"):
    if strategy == "Scaling":
        mn, mx = min(values), max(values)
        if mn >= lo and mx <= hi:
            return list(values), False
        span = mx - mn
        if span == 0:
            return [max(lo, min(hi, v)) for v in values], True
        scaled = [lo + (v - mn) / span * (hi - lo) for v in values]
        return scaled, True
    out = [max(lo, min(hi, v)) for v in values]
    return out, out != list(values)


class ColorApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Лабораторная работа №1: Цветовые модели (Вариант 6)")
        self.geometry("1100x640")
        self.resizable(False, False)

        self.r, self.g, self.b = 255, 255, 255
        self.is_updating = False
        self.illuminant = "D65"
        self.cmyk_algorithm = "UCR"
        self.strategy = "Clipping"

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        main_frame = ctk.CTkFrame(self, fg_color="transparent")
        main_frame.grid(row=0, column=0, padx=20, pady=20, sticky="nsew")

        self.preview_box = ctk.CTkLabel(main_frame, text="", height=60, fg_color="#ffffff", corner_radius=6)
        self.preview_box.pack(fill="x", pady=(0, 10))

        self.picker_btn = ctk.CTkButton(main_frame, text="Выбрать из палитры", command=self.open_color_picker)
        self.picker_btn.pack(pady=(0, 10))

        self.warning_label = ctk.CTkLabel(main_frame, text="", font=("Arial", 12), text_color="#E74C3C")
        self.warning_label.pack(pady=(0, 10))

        options_frame = ctk.CTkFrame(main_frame, fg_color="transparent")
        options_frame.pack(fill="x", pady=(0, 10))

        ctk.CTkLabel(options_frame, text="Освещение:", font=("Arial", 12)).pack(side="left", padx=(0, 5))
        self.illum_menu = ctk.CTkOptionMenu(options_frame, values=["D65", "D50", "E"],
                                            command=self.on_illuminant_change, width=80)
        self.illum_menu.pack(side="left", padx=(0, 20))
        self.illum_menu.set("D65")

        ctk.CTkLabel(options_frame, text="CMYK:", font=("Arial", 12)).pack(side="left", padx=(0, 5))
        self.cmyk_menu = ctk.CTkOptionMenu(options_frame, values=["UCR", "GCR"],
                                           command=self.on_cmyk_algorithm_change, width=80)
        self.cmyk_menu.pack(side="left", padx=(0, 20))
        self.cmyk_menu.set("UCR")

        ctk.CTkLabel(options_frame, text="Стратегия:", font=("Arial", 12)).pack(side="left", padx=(0, 5))
        self.strategy_menu = ctk.CTkOptionMenu(options_frame, values=["Clipping", "Scaling"],
                                               command=self.on_strategy_change, width=100)
        self.strategy_menu.pack(side="left")
        self.strategy_menu.set("Clipping")

        models_frame = ctk.CTkFrame(main_frame, fg_color="transparent")
        models_frame.pack(fill="both", expand=True)
        models_frame.grid_columnconfigure((0, 1, 2, 3, 4), weight=1)

        self.rgb_sliders = {}
        self.rgb_entries = {}
        self.rgb_canvases = {}
        self.cmyk_sliders = {}
        self.cmyk_entries = {}
        self.cmyk_canvases = {}
        self.hls_sliders = {}
        self.hls_entries = {}
        self.hls_canvases = {}
        self.xyz_entries = {}
        self.lab_entries = {}

        self.build_rgb_panel(models_frame, 0)
        self.build_cmyk_panel(models_frame, 1)
        self.build_hls_panel(models_frame, 2)
        self.build_xyz_panel(models_frame, 3)
        self.build_lab_panel(models_frame, 4)

        self.sync_interfaces()

    def build_rgb_panel(self, parent, col):
        frame = ctk.CTkFrame(parent)
        frame.grid(row=0, column=col, padx=6, sticky="nsew")
        ctk.CTkLabel(frame, text="RGB", font=("Arial", 16, "bold")).pack(pady=10)
        for c in ['R', 'G', 'B']:
            f = ctk.CTkFrame(frame, fg_color="transparent")
            f.pack(fill="x", padx=10, pady=2)
            ctk.CTkLabel(f, text=c, font=("Arial", 12)).pack(side="left")
            e = ctk.CTkEntry(f, width=55)
            e.pack(side="right")
            e.insert(0, "255")
            e.bind("<Return>", lambda event, ch=c: self.on_entry_change('rgb', ch))
            self.rgb_entries[c] = e

            canvas = ctk.CTkCanvas(frame, height=8, highlightthickness=0)
            canvas.pack(fill="x", padx=10, pady=(0, 2))
            self.rgb_canvases[c] = canvas

            s = ctk.CTkSlider(frame, from_=0, to=255, number_of_steps=255,
                              command=lambda v, ch=c: self.on_slider_move('rgb', ch, v))
            s.pack(fill="x", padx=10, pady=(0, 10))
            s.set(255)
            self.rgb_sliders[c] = s

    def build_cmyk_panel(self, parent, col):
        frame = ctk.CTkFrame(parent)
        frame.grid(row=0, column=col, padx=6, sticky="nsew")
        ctk.CTkLabel(frame, text="CMYK", font=("Arial", 16, "bold")).pack(pady=10)
        for c in ['C', 'M', 'Y', 'K']:
            f = ctk.CTkFrame(frame, fg_color="transparent")
            f.pack(fill="x", padx=10, pady=2)
            ctk.CTkLabel(f, text=c, font=("Arial", 12)).pack(side="left")
            e = ctk.CTkEntry(f, width=55)
            e.pack(side="right")
            e.insert(0, "0.0")
            e.bind("<Return>", lambda event, ch=c: self.on_entry_change('cmyk', ch))
            self.cmyk_entries[c] = e

            canvas = ctk.CTkCanvas(frame, height=8, highlightthickness=0)
            canvas.pack(fill="x", padx=10, pady=(0, 2))
            self.cmyk_canvases[c] = canvas

            s = ctk.CTkSlider(frame, from_=0.0, to=100.0,
                              command=lambda v, ch=c: self.on_slider_move('cmyk', ch, v))
            s.pack(fill="x", padx=10, pady=(0, 10))
            s.set(0.0)
            self.cmyk_sliders[c] = s

    def build_hls_panel(self, parent, col):
        frame = ctk.CTkFrame(parent)
        frame.grid(row=0, column=col, padx=6, sticky="nsew")
        ctk.CTkLabel(frame, text="HLS", font=("Arial", 16, "bold")).pack(pady=10)
        for c, max_v in [('H', 360.0), ('L', 100.0), ('S', 100.0)]:
            f = ctk.CTkFrame(frame, fg_color="transparent")
            f.pack(fill="x", padx=10, pady=2)
            ctk.CTkLabel(f, text=c, font=("Arial", 12)).pack(side="left")
            e = ctk.CTkEntry(f, width=55)
            e.pack(side="right")
            e.insert(0, "100.0" if c == 'L' else "0.0")
            e.bind("<Return>", lambda event, ch=c: self.on_entry_change('hls', ch))
            self.hls_entries[c] = e

            canvas = ctk.CTkCanvas(frame, height=8, highlightthickness=0)
            canvas.pack(fill="x", padx=10, pady=(0, 2))
            self.hls_canvases[c] = canvas

            s = ctk.CTkSlider(frame, from_=0.0, to=max_v,
                              command=lambda v, ch=c: self.on_slider_move('hls', ch, v))
            s.pack(fill="x", padx=10, pady=(0, 10))
            s.set(100.0 if c == 'L' else 0.0)
            self.hls_sliders[c] = s

    def build_xyz_panel(self, parent, col):
        frame = ctk.CTkFrame(parent)
        frame.grid(row=0, column=col, padx=6, sticky="nsew")
        ctk.CTkLabel(frame, text="XYZ", font=("Arial", 16, "bold")).pack(pady=10)
        for c in ['X', 'Y', 'Z']:
            f = ctk.CTkFrame(frame, fg_color="transparent")
            f.pack(fill="x", padx=10, pady=4)
            ctk.CTkLabel(f, text=c, font=("Arial", 12)).pack(side="left")
            e = ctk.CTkEntry(f, width=70)
            e.pack(side="right")
            e.insert(0, "0.0")
            e.bind("<Return>", lambda event, ch=c: self.on_entry_change('xyz', ch))
            self.xyz_entries[c] = e

    def build_lab_panel(self, parent, col):
        frame = ctk.CTkFrame(parent)
        frame.grid(row=0, column=col, padx=6, sticky="nsew")
        ctk.CTkLabel(frame, text="LAB", font=("Arial", 16, "bold")).pack(pady=10)
        for c in ['L', 'a', 'b']:
            f = ctk.CTkFrame(frame, fg_color="transparent")
            f.pack(fill="x", padx=10, pady=4)
            ctk.CTkLabel(f, text=c, font=("Arial", 12)).pack(side="left")
            e = ctk.CTkEntry(f, width=70)
            e.pack(side="right")
            e.insert(0, "0.0")
            e.bind("<Return>", lambda event, ch=c: self.on_entry_change('lab', ch))
            self.lab_entries[c] = e

    def open_color_picker(self):
        current_hex = f"#{self.r:02x}{self.g:02x}{self.b:02x}"
        color = colorchooser.askcolor(initialcolor=current_hex)
        if color and color[0]:
            if self.is_updating: return
            self.is_updating = True
            self.r = int(color[0][0])
            self.g = int(color[0][1])
            self.b = int(color[0][2])
            self.sync_interfaces()
            self.is_updating = False

    def show_warning(self, message):
        self.warning_label.configure(text=message)
        self.after(3000, lambda: self.warning_label.configure(text=""))

    def on_illuminant_change(self, value):
        self.illuminant = value
        self.sync_interfaces()

    def on_cmyk_algorithm_change(self, value):
        self.cmyk_algorithm = value
        self.sync_interfaces()

    def on_strategy_change(self, value):
        self.strategy = value
        self.sync_interfaces()

    def resolve_rgb(self, r, g, b):
        vals, changed = apply_strategy([r, g, b], 0, 255, self.strategy)
        if changed:
            self.show_warning(f"Выход за границы RGB, применена стратегия {self.strategy}")
        return int(round(vals[0])), int(round(vals[1])), int(round(vals[2]))

    def on_slider_move(self, model, channel, value):
        if self.is_updating: return
        self.is_updating = True
        self.warning_label.configure(text="")

        if model == 'rgb':
            if channel == 'R': self.r = int(value)
            elif channel == 'G': self.g = int(value)
            elif channel == 'B': self.b = int(value)
        elif model == 'cmyk':
            c = value if channel == 'C' else self.cmyk_sliders['C'].get()
            m = value if channel == 'M' else self.cmyk_sliders['M'].get()
            y = value if channel == 'Y' else self.cmyk_sliders['Y'].get()
            k = value if channel == 'K' else self.cmyk_sliders['K'].get()
            r, g, b = ColorMath.cmyk_to_rgb(c, m, y, k)
            self.r, self.g, self.b = self.resolve_rgb(r, g, b)
        elif model == 'hls':
            h = value if channel == 'H' else self.hls_sliders['H'].get()
            l = value if channel == 'L' else self.hls_sliders['L'].get()
            s = value if channel == 'S' else self.hls_sliders['S'].get()
            r, g, b = ColorMath.hls_to_rgb(h, l, s)
            self.r, self.g, self.b = self.resolve_rgb(r, g, b)

        self.sync_interfaces()
        self.is_updating = False

    def on_entry_change(self, model, channel):
        if self.is_updating: return
        self.is_updating = True
        self.warning_label.configure(text="")

        try:
            if model == 'rgb':
                r = int(self.rgb_entries['R'].get())
                g = int(self.rgb_entries['G'].get())
                b = int(self.rgb_entries['B'].get())
                original = (r, g, b)
                self.r, self.g, self.b = max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b))
                if original != (self.r, self.g, self.b):
                    self.show_warning("Недопустимое значение, скорректировано до диапазона 0-255")

            elif model == 'cmyk':
                c = float(self.cmyk_entries['C'].get())
                m = float(self.cmyk_entries['M'].get())
                y = float(self.cmyk_entries['Y'].get())
                k = float(self.cmyk_entries['K'].get())
                original = (c, m, y, k)
                c = max(0.0, min(100.0, c))
                m = max(0.0, min(100.0, m))
                y = max(0.0, min(100.0, y))
                k = max(0.0, min(100.0, k))
                if original != (c, m, y, k):
                    self.show_warning("Недопустимое значение, скорректировано до диапазона 0-100")
                r, g, b = ColorMath.cmyk_to_rgb(c, m, y, k)
                self.r, self.g, self.b = self.resolve_rgb(r, g, b)

            elif model == 'hls':
                h = float(self.hls_entries['H'].get())
                l = float(self.hls_entries['L'].get())
                s = float(self.hls_entries['S'].get())
                original = (h, l, s)
                h = max(0.0, min(360.0, h))
                l = max(0.0, min(100.0, l))
                s = max(0.0, min(100.0, s))
                if original != (h, l, s):
                    self.show_warning("Недопустимое значение, скорректировано до допустимого диапазона")
                r, g, b = ColorMath.hls_to_rgb(h, l, s)
                self.r, self.g, self.b = self.resolve_rgb(r, g, b)

            elif model == 'xyz':
                x = float(self.xyz_entries['X'].get())
                y = float(self.xyz_entries['Y'].get())
                z = float(self.xyz_entries['Z'].get())
                if x < 0 or y < 0 or z < 0:
                    self.show_warning("XYZ не может быть отрицательным")
                    x, y, z = max(0.0, x), max(0.0, y), max(0.0, z)
                r, g, b = ColorMath.xyz_to_rgb(x, y, z, self.illuminant)
                self.r, self.g, self.b = self.resolve_rgb(r, g, b)

            elif model == 'lab':
                l = float(self.lab_entries['L'].get())
                a = float(self.lab_entries['a'].get())
                b_ = float(self.lab_entries['b'].get())
                l = max(0.0, min(100.0, l))
                x, y, z = ColorMath.lab_to_xyz(l, a, b_, self.illuminant)
                r, g, b = ColorMath.xyz_to_rgb(x, y, z, self.illuminant)
                self.r, self.g, self.b = self.resolve_rgb(r, g, b)

        except ValueError:
            self.show_warning("Введено некорректное значение")

        self.sync_interfaces()
        self.is_updating = False

    def draw_gradient(self, canvas, colors, width=140, height=8):
        canvas.delete("all")
        n = len(colors)
        step = max(1, width // n)
        for i, col in enumerate(colors):
            canvas.create_rectangle(i * step, 0, (i + 1) * step + 1, height, fill=col, outline=col)

    def update_rgb_gradients(self):
        for ch in ['R', 'G', 'B']:
            colors = []
            for v in range(0, 256, 16):
                rr, gg, bb = self.r, self.g, self.b
                if ch == 'R': rr = v
                elif ch == 'G': gg = v
                else: bb = v
                colors.append(f"#{rr:02x}{gg:02x}{bb:02x}")
            self.draw_gradient(self.rgb_canvases[ch], colors)

    def update_cmyk_gradients(self):
        base = {'C': self.cmyk_sliders['C'].get(),
                'M': self.cmyk_sliders['M'].get(),
                'Y': self.cmyk_sliders['Y'].get(),
                'K': self.cmyk_sliders['K'].get()}
        for ch in ['C', 'M', 'Y', 'K']:
            colors = []
            for v in range(0, 101, 5):
                vals = dict(base)
                vals[ch] = float(v)
                r, g, b = ColorMath.cmyk_to_rgb(vals['C'], vals['M'], vals['Y'], vals['K'])
                r = max(0, min(255, int(round(r))))
                g = max(0, min(255, int(round(g))))
                b = max(0, min(255, int(round(b))))
                colors.append(f"#{r:02x}{g:02x}{b:02x}")
            self.draw_gradient(self.cmyk_canvases[ch], colors)

    def update_hls_gradients(self):
        base = {'H': self.hls_sliders['H'].get(),
                'L': self.hls_sliders['L'].get(),
                'S': self.hls_sliders['S'].get()}
        ranges = {'H': range(0, 361, 15), 'L': range(0, 101, 5), 'S': range(0, 101, 5)}
        for ch in ['H', 'L', 'S']:
            colors = []
            for v in ranges[ch]:
                vals = dict(base)
                vals[ch] = float(v)
                r, g, b = ColorMath.hls_to_rgb(vals['H'], vals['L'], vals['S'])
                r = max(0, min(255, int(round(r))))
                g = max(0, min(255, int(round(g))))
                b = max(0, min(255, int(round(b))))
                colors.append(f"#{r:02x}{g:02x}{b:02x}")
            self.draw_gradient(self.hls_canvases[ch], colors)

    def sync_interfaces(self):
        hex_color = f"#{self.r:02x}{self.g:02x}{self.b:02x}"
        self.preview_box.configure(fg_color=hex_color)

        self.rgb_sliders['R'].set(self.r)
        self.rgb_sliders['G'].set(self.g)
        self.rgb_sliders['B'].set(self.b)
        for ch in ['R', 'G', 'B']:
            self.rgb_entries[ch].delete(0, 'end')
            self.rgb_entries[ch].insert(0, str(getattr(self, ch.lower())))

        c, m, y, k = ColorMath.rgb_to_cmyk(self.r, self.g, self.b, self.cmyk_algorithm)
        cmyk_vals = {'C': c, 'M': m, 'Y': y, 'K': k}
        for ch in ['C', 'M', 'Y', 'K']:
            self.cmyk_sliders[ch].set(cmyk_vals[ch])
            self.cmyk_entries[ch].delete(0, 'end')
            self.cmyk_entries[ch].insert(0, f"{cmyk_vals[ch]:.1f}")

        h, l, s = ColorMath.rgb_to_hls(self.r, self.g, self.b)
        hls_vals = {'H': h, 'L': l, 'S': s}
        for ch in ['H', 'L', 'S']:
            self.hls_sliders[ch].set(hls_vals[ch])
            self.hls_entries[ch].delete(0, 'end')
            self.hls_entries[ch].insert(0, f"{hls_vals[ch]:.1f}")

        x, y_, z = ColorMath.rgb_to_xyz(self.r, self.g, self.b, self.illuminant)
        xyz_vals = {'X': x, 'Y': y_, 'Z': z}
        for ch in ['X', 'Y', 'Z']:
            self.xyz_entries[ch].delete(0, 'end')
            self.xyz_entries[ch].insert(0, f"{xyz_vals[ch]:.2f}")

        lab_l, lab_a, lab_b = ColorMath.xyz_to_lab(x, y_, z, self.illuminant)
        lab_vals = {'L': lab_l, 'a': lab_a, 'b': lab_b}
        for ch in ['L', 'a', 'b']:
            self.lab_entries[ch].delete(0, 'end')
            self.lab_entries[ch].insert(0, f"{lab_vals[ch]:.2f}")

        self.update_rgb_gradients()
        self.update_cmyk_gradients()
        self.update_hls_gradients()


if __name__ == "__main__":
    app = ColorApp()
    app.mainloop()