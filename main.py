import os
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from scanner import scan_folder


COLUMNS = [
    ("filename", "Имя файла", 220),
    ("format", "Формат", 70),
    ("width", "Ширина", 70),
    ("height", "Высота", 70),
    ("dpi_x", "DPI X", 70),
    ("dpi_y", "DPI Y", 70),
    ("bit_depth", "Бит/канал", 80),
    ("color_type", "Тип цвета", 120),
    ("compression", "Сжатие", 150),
    ("colors", "Цветов", 70),
    ("status", "Статус", 110),
]


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Просмотр метаданных изображений")
        self.geometry("1300x700")
        self.results = []
        self._build_ui()

    def _build_ui(self):
        top = ttk.Frame(self, padding=8)
        top.pack(fill=tk.X)

        ttk.Label(top, text="Папка:").pack(side=tk.LEFT)
        self.path_var = tk.StringVar()
        ttk.Entry(top, textvariable=self.path_var, width=70).pack(side=tk.LEFT, padx=5)
        ttk.Button(top, text="Обзор...", command=self.choose_folder).pack(side=tk.LEFT)
        ttk.Button(top, text="Сканировать", command=self.start_scan).pack(side=tk.LEFT, padx=5)

        self.progress = ttk.Progressbar(top, mode="determinate", length=250)
        self.progress.pack(side=tk.LEFT, padx=10)
        self.status_var = tk.StringVar(value="Готов")
        ttk.Label(top, textvariable=self.status_var).pack(side=tk.LEFT)

        mid = ttk.Frame(self, padding=(8, 0))
        mid.pack(fill=tk.X)
        self.only_bad = tk.BooleanVar(value=False)
        ttk.Checkbutton(mid, text="Только повреждённые",
                        variable=self.only_bad,
                        command=self.refresh_table).pack(side=tk.LEFT)

        frame = ttk.Frame(self)
        frame.pack(fill=tk.BOTH, expand=True, padx=8, pady=8)

        self.tree = ttk.Treeview(frame, columns=[c[0] for c in COLUMNS], show="headings")
        for key, title, width in COLUMNS:
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, anchor=tk.W)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        vsb = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.configure(yscrollcommand=vsb.set)

        self.tree.bind("<<TreeviewSelect>>", self.on_select)

        bottom = ttk.Frame(self, padding=8)
        bottom.pack(fill=tk.X)
        self.details = tk.Text(bottom, height=8, wrap=tk.WORD)
        self.details.pack(fill=tk.X)

    def choose_folder(self):
        p = filedialog.askdirectory()
        if p:
            self.path_var.set(p)

    def start_scan(self):
        folder = self.path_var.get()
        if not folder or not os.path.isdir(folder):
            messagebox.showerror("Ошибка", "Укажите существующую папку")
            return
        self.tree.delete(*self.tree.get_children())
        self.results = []
        self.progress["value"] = 0
        self.status_var.set("Сканирование...")
        threading.Thread(target=self._scan_worker, args=(folder,), daemon=True).start()

    def _scan_worker(self, folder):
        def progress_cb(done, total, elapsed):
            self.after(0, self._update_progress, done, total, elapsed)

        def done_cb(results, elapsed):
            self.after(0, self._on_scan_done, results, elapsed)

        scan_folder(folder, progress_cb=progress_cb, done_cb=done_cb)

    def _update_progress(self, done, total, elapsed):
        self.progress["maximum"] = total
        self.progress["value"] = done
        self.status_var.set(f"{done}/{total}  ({elapsed:.1f} с)")

    def _on_scan_done(self, results, elapsed):
        self.results = results
        self.refresh_table()
        self.status_var.set(f"Готово: {len(results)} файлов за {elapsed:.1f} с")

    def refresh_table(self):
        self.tree.delete(*self.tree.get_children())
        only_bad = self.only_bad.get()
        for i, info in enumerate(self.results):
            if only_bad and info.status == "OK":
                continue
            values = (
                info.filename,
                info.format,
                info.width,
                info.height,
                f"{info.dpi_x:.1f}" if info.dpi_x else "-",
                f"{info.dpi_y:.1f}" if info.dpi_y else "-",
                info.bit_depth,
                info.color_type,
                info.compression,
                info.colors if info.colors is not None else "-",
                info.status,
            )
            tag = "bad" if info.status != "OK" else "ok"
            self.tree.insert("", tk.END, iid=str(i), values=values, tags=(tag,))
        self.tree.tag_configure("bad", background="#ffd6d6")
        self.tree.tag_configure("ok", background="#ffffff")

    def on_select(self, _event):
        sel = self.tree.selection()
        if not sel:
            return
        idx = int(sel[0])
        info = self.results[idx]
        lines = [
            f"Файл: {info.filename}",
            f"Формат: {info.format}",
            f"Размер: {info.width} x {info.height}",
            f"Разрешение: {info.dpi_x:.2f} x {info.dpi_y:.2f} dpi",
            f"Глубина цвета: {info.bit_depth} бит/канал",
            f"Тип цвета: {info.color_type}",
            f"Сжатие: {info.compression}",
        ]
        if info.colors is not None:
            lines.append(f"Цветов в палитре: {info.colors}")
        if info.extra:
            lines.append("Дополнительные данные:")
            for k, v in info.extra.items():
                lines.append(f"  {k}: {v}")
        if info.error:
            lines.append(f"Причина: {info.error}")
        self.details.delete("1.0", tk.END)
        self.details.insert("1.0", "\n".join(lines))


if __name__ == "__main__":
    App().mainloop()