import tkinter as tk
from math import isfinite
import customtkinter as ctk
from PIL import ImageTk
from geometry import gear, letter, mul, rotate, scale, shift, unit, sub
from renderer import draw_view


class Studio(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("ЛР 6   •   Трёхмерная графика")
        self.geometry(f"{min(1380,self.winfo_screenwidth()-60)}x{min(870,self.winfo_screenheight()-100)}")
        self.minsize(940,600)
        self.configure(fg_color="#dce5ef")
        self.matrix = scale()
        self.camera = [0.62,0.87,1]
        self.light = (150,-180,320)
        self.axis = ((-40,0,0),(50,40,90))
        self.job = None
        self.mesh = gear(42)
        self.photos = [None]*4
        self.views = []
        side = ctk.CTkScrollableFrame(self,width=320,fg_color="#ffffff",corner_radius=0)
        side.pack(side="left",fill="y")
        self.side = side
        self.label("Модель",18)
        self.kind = self.switch(["Деталь","Буква С"],self.generate)
        self.seed = self.fields("Seed", (42,))
        self.layers = self.switch(["1 слой","2 слоя","4 слоя","8 слоёв"],self.generate)
        self.button("Сгенерировать",self.generate)
        self.parameters = self.label("")
        self.label("Преобразования",17)
        self.tabs = ctk.CTkTabview(side,height=205,fg_color="#edf2f8")
        self.tabs.pack(fill="x",padx=6)
        move,spin,free = [self.tabs.add(t) for t in ("Сдвиг и S","Поворот","Ось P1P2")]
        self.move = self.fields("Δ", (25,0,0),move)
        self.button("Перенести",lambda:self.change(shift(*self.values(self.move))),move)
        self.factors = self.fields("S", (1,1,1),move)
        self.button("Масштабировать",self.resize_model,move)
        self.coords = self.switch(["Ox","Oy","Oz"],None,spin)
        self.degrees = self.fields("Угол, °",(30,),spin)
        self.button("Повернуть",self.turn,spin)
        self.first = self.fields("P1",self.axis[0],free)
        self.second = self.fields("P2",self.axis[1],free)
        self.theta = self.fields("Угол, °",(20,),free)
        self.button("Показать ось",lambda:self.arbitrary(False),free)
        self.button("Повернуть вокруг P1P2",lambda:self.arbitrary(True),free)
        self.button("Сброс преобразований",lambda:self.change(scale(),True))
        self.label("Матрица модели   M",16)
        self.table = self.label("",13)
        self.table.configure(font=ctk.CTkFont(family="Menlo",size=12))
        self.label("Контроль сетки",16)
        self.info = self.label("")
        self.label("Источник света",16)
        self.source = self.fields("XYZ",self.light)
        self.button("Применить свет",self.illuminate)
        self.label("Тройки значений вводятся в порядке X, Y, Z.")
        body = ctk.CTkFrame(self,fg_color="transparent")
        body.pack(fill="both",expand=True,padx=10,pady=10)
        bar = ctk.CTkFrame(body,fg_color="transparent")
        bar.pack(fill="x",pady=(0,8))
        self.mode = ctk.CTkSegmentedButton(bar,values=["Тело","Каркас","Сетка"],command=self.refresh)
        self.mode.set("Тело")
        self.mode.pack(side="left")
        self.show_axis = ctk.CTkCheckBox(bar,text="Ось P1P2",command=self.refresh,width=102)
        self.show_axis.pack(side="left",padx=12)
        ctk.CTkButton(bar,text="Сброс камеры",command=self.reset_camera,width=115).pack(side="right")
        self.status = ctk.CTkLabel(body,text="",text_color="#ab3715")
        self.status.pack(side="bottom")
        panel = tk.Frame(body,bg="#dce5ef")
        panel.pack(fill="both",expand=True)
        for i in range(2):
            panel.rowconfigure(i,weight=1,uniform="r")
            panel.columnconfigure(i,weight=1,uniform="c")
        for i in range(4):
            canvas = tk.Canvas(panel,highlightthickness=0,width=1,height=1,bg="#f4f7fb")
            canvas.grid(row=i//2,column=i%2,sticky="nsew",padx=3,pady=3)
            canvas.bind("<Configure>",self.refresh)
            self.views.append(canvas)
        main = self.views[0]
        main.bind("<ButtonPress-1>",self.press)
        main.bind("<B1-Motion>",self.drag)
        main.bind("<MouseWheel>",self.wheel)
        main.bind("<Button-4>",self.wheel)
        main.bind("<Button-5>",self.wheel)
        self.generate()

    def label(self,text,size=13):
        label = ctk.CTkLabel(self.side,text=text,anchor="w",justify="left",
                             text_color="#1f3954",font=ctk.CTkFont(size=size,weight="bold" if size>14 else "normal"))
        label.pack(fill="x",padx=12,pady=(7,1) if size>14 else 2)
        return label

    def switch(self,items,command,parent=None):
        widget = ctk.CTkSegmentedButton(parent or self.side,values=items,command=command)
        widget.pack(fill="x",padx=8,pady=3)
        widget.set(items[0])
        return widget

    def button(self,text,action,parent=None):
        def run():
            try:
                action()
            except (ValueError,OverflowError) as error:
                self.status.configure(text=str(error))
        ctk.CTkButton(parent or self.side,text=text,command=run).pack(fill="x",padx=8,pady=3)

    def fields(self,title,defaults,parent=None):
        row = ctk.CTkFrame(parent or self.side,fg_color="transparent")
        row.pack(fill="x",padx=8,pady=3)
        ctk.CTkLabel(row,text=title,width=48).pack(side="left")
        entries = []
        for value in defaults:
            entry = ctk.CTkEntry(row,width=65)
            entry.pack(side="left",expand=True,fill="x",padx=2)
            entry.insert(0,str(value))
            entries.append(entry)
        return entries

    def values(self,fields):
        try:
            numbers = tuple(float(e.get().replace(",",".")) for e in fields)
            if all(isfinite(x) and abs(x)<=1e6 for x in numbers):
                return numbers
        except ValueError:
            pass
        raise ValueError("Введите числа от −1 000 000 до 1 000 000")

    def generate(self,*args):
        part = self.kind.get()=="Деталь"
        self.layers.configure(state="normal" if part else "disabled")
        self.seed[0].configure(state="normal" if part else "disabled")
        if part:
            try:
                seed = int(self.seed[0].get())
            except ValueError:
                self.status.configure(text="Seed должен быть целым числом")
                self.seed[0].configure(state="normal")
                if not self.mesh.genus:
                    self.seed[0].delete(0,"end")
                    self.seed[0].insert(0,"42")
                    self.kind.set("Буква С")
                    self.layers.configure(state="disabled")
                    self.seed[0].configure(state="disabled")
                else:
                    self.layers.set({1:"1 слой",2:"2 слоя",4:"4 слоя",8:"8 слоёв"}[self.mesh.params["layers"]])
                return
            self.mesh = gear(seed,int(self.layers.get()[0]))
            text = ("Seed {seed}    N = {N}    M = {M}    H = {H}\n"
                    "R = {R} / {r}    r отв. = {hole}    Δ = ({dx}, {dy})\n"
                    "Закрутка {twist}°    Сужение {k:.2f}").format(**self.mesh.params)
        else:
            self.mesh = letter()
            text = "Буква С   ·   Сложинский\nТолщина 42    Угол дуги 276°"
        self.parameters.configure(text=text)
        self.change(scale(),True)

    def resize_model(self):
        factors = self.values(self.factors)
        if not all(factors):
            raise ValueError("Коэффициент масштаба не может быть нулём")
        self.change(scale(*factors))

    def turn(self):
        i = "Ox Oy Oz".split().index(self.coords.get())
        self.change(rotate((0,0,0),scale()[i][:3],*self.values(self.degrees)))

    def arbitrary(self,turn):
        p,q = self.values(self.first),self.values(self.second)
        unit(sub(q,p))
        op = rotate(p,q,*self.values(self.theta)) if turn else scale()
        self.axis = p,q
        self.show_axis.select()
        self.change(op)

    def illuminate(self):
        self.light = self.values(self.source)
        self.change(scale())

    def change(self,op,reset=False):
        matrix = op if reset else mul(op,self.matrix)
        if max(abs(x) for row in matrix for x in row)>1e8:
            raise ValueError("Слишком большое преобразование")
        state = self.mesh.transform(matrix)
        self.matrix,self.state_data = matrix,state
        self.table.configure(text="\n".join(" ".join(f"{x:8.3f}" if abs(x)<1000 else f"{x:8.1e}" for x in row) for row in matrix))
        v,e,f = self.mesh.counts
        x,y,z = state[1]
        self.info.configure(text=f"V = {v}    E = {e}    F = {f}    χ = {self.mesh.euler}\n"
                            f"V − E + F = {self.mesh.euler}    ✓\nЦентр ({x:.2f}, {y:.2f}, {z:.2f})\nПлощадь {state[2]:.2f}")
        self.status.configure(text="ЛКМ в перспективе — поворот камеры     •     Колесо — масштаб")
        self.refresh()

    def reset_camera(self):
        self.camera = [0.62,0.87,1]
        self.refresh()

    def press(self,event):
        self.last = event.x,event.y

    def drag(self,event):
        x,y = self.last
        self.camera[0] += (x-event.x)*0.012
        self.camera[1] = max(-1.55,min(1.55,self.camera[1]+(event.y-y)*0.012))
        self.press(event)
        self.render(True)

    def wheel(self,event):
        direction = 1 if event.num==4 or event.delta>0 else -1
        self.camera[2] = max(0.45,min(4,self.camera[2]*1.09**direction))
        self.render(True)

    def refresh(self,*args):
        if self.job is None:
            self.job = self.after(16,self.redraw)

    def redraw(self):
        self.job = None
        self.render(False)

    def render(self,only_main):
        for i,canvas in enumerate(self.views[:1] if only_main else self.views):
            size = canvas.winfo_width(),canvas.winfo_height()
            if min(size)<100:
                continue
            image = draw_view(self.mesh,self.state_data,i,size,self.mode.get(),self.light,
                              self.axis if self.show_axis.get() else None,self.camera)
            self.photos[i] = ImageTk.PhotoImage(image)
            canvas.delete("all")
            canvas.create_image(0,0,anchor="nw",image=self.photos[i])


if __name__=="__main__":
    ctk.set_appearance_mode("light")
    Studio().mainloop()
