"""Desktop controls shared by the native and transparent text modes."""
import ctypes
import tkinter as tk
from tkinter import colorchooser, messagebox
from dataclasses import asdict
from text_style import Style

BG,INK,ACCENT='#f2f5f8','#162238','#087469'
FONT='Microsoft YaHei UI'


def pick_pixel(parent, callback):
    # Intercept a single click, including on another monitor. No screenshot
    # or global keyboard hook. GetPixel runs after the glass window closes.
    from ctypes import wintypes as wt
    user=ctypes.WinDLL('user32',use_last_error=True)
    user.GetParent.argtypes=(wt.HWND,)
    user.GetParent.restype=wt.HWND
    user.SetWindowPos.argtypes=(wt.HWND,wt.HWND,wt.INT,wt.INT,wt.INT,wt.INT,wt.UINT)
    glass=tk.Toplevel(parent)
    glass.overrideredirect(True)
    glass.attributes('-topmost', True)
    glass.attributes('-alpha', .01)
    glass.configure(cursor='crosshair')
    x,y,w,h=[user.GetSystemMetrics(i) for i in (76,77,78,79)]
    glass.geometry(f'{w}x{h}+0+0')
    glass.update_idletasks()
    hwnd=user.GetParent(glass.winfo_id())
    if not hwnd or not user.SetWindowPos(hwnd,-1,x,y,w,h,0x0040):
        glass.destroy()
        messagebox.showerror('无法取色','无法创建屏幕取色窗口。',parent=parent)
        return
    def finish(event):
        glass.destroy()
        parent.after(80,lambda:sample(event.x_root,event.y_root))
    def sample(x,y):
        get=user.GetDC
        get.argtypes=(wt.HWND,)
        get.restype=wt.HDC
        read=ctypes.WinDLL('gdi32').GetPixel
        read.argtypes=(wt.HDC,ctypes.c_int,ctypes.c_int)
        read.restype=wt.DWORD
        user.ReleaseDC.argtypes=(wt.HWND,wt.HDC)
        dc=get(None)
        try:
            c=read(dc,x,y) if dc else 0xffffffff
        finally:
            if dc:user.ReleaseDC(None,dc)
        if c==0xffffffff:
            messagebox.showerror('无法取色','请从可见画面重新取色。',parent=parent)
        else:
            callback(((c&255)<<16)|(c&0xff00)|((c>>16)&255))
    glass.bind('<ButtonRelease-1>',finish)
    glass.bind('<Escape>',lambda e:glass.destroy())
    glass.bind('<Button-3>',lambda e:glass.destroy())
    glass.focus_force()
    return glass


class Controls(tk.Frame):
    def __init__(self, parent, px, edited):
        super().__init__(parent,bg=BG)
        self.edited=edited
        self.buttons={}
        self.vars={k:tk.IntVar(self,value=v) for k,v in asdict(Style()).items()}
        def button(parent,text,fn):
            return tk.Button(parent,text=text,command=fn,relief='flat',bd=0,cursor='hand2',
                             font=(FONT,9),bg='#e2edf1',fg=INK,padx=px(7),pady=px(3))
        def section(title,key,rows):
            card=tk.Frame(self,bg='white',padx=px(14),pady=px(10))
            card.pack(fill='x',pady=(0,px(9)))
            card.columnconfigure(1,weight=1)
            tk.Label(card,text=title,fg=INK,bg='white',font=(FONT,11,'bold')).grid(row=0,column=0,sticky='w')
            colors=tk.Frame(card,bg='white')
            colors.grid(row=0,column=1,columnspan=2,sticky='e')
            chip=button(colors,'',lambda:self.choose(key))
            chip.configure(width=9,font=('Consolas',10,'bold'))
            chip.pack(side='left',padx=px(6))
            self.buttons[key]=chip
            button(colors,'屏幕取色',lambda:pick_pixel(self.winfo_toplevel(),
                   lambda rgb:self.set_color(key,rgb))).pack(side='left')
            for n,(label,field,maximum,suffix) in enumerate(rows,1):
                value=self.vars[field]
                tk.Label(card,text=label,bg='white',fg='#43556a',font=(FONT,9)).grid(row=n,column=0,sticky='w',pady=px(4))
                control=tk.Scale(card,variable=value,orient='horizontal',from_=0,to=maximum,
                                 showvalue=False,length=px(176),resolution=1,sliderlength=px(15),
                                 width=px(10),background='white',activebackground=ACCENT,
                                 troughcolor='#cbdce5',highlightthickness=0,bd=1)
                control.grid(row=n,column=1,sticky='ew',padx=px(6))
                display=tk.Label(card,text='',width=7,bg='white',fg=ACCENT,font=('Consolas',10),anchor='e')
                display.grid(row=n,column=2,sticky='e')
                def update(*_,d=display,v=value,u=suffix):
                    d.configure(text=str(v.get())+u)
                    edited()
                value.trace_add('write',update)
        section('描边','ink',[('宽度','edge',6,' px'),('不透明度','edge_alpha',100,'%')])
        section('阴影','shade',[('距离','distance',12,' px'),('方向','angle',360,'°'),('不透明度','opacity',100,'%')])
        section('外发光','light',[('范围','radius',12,' px'),('强度','strength',200,'%')])
        tk.Label(self,text='点击色块选色，取色时按 Esc 取消。\n0° 向右，90° 向下。不透明度或强度为 0 时关闭。',
                 justify='left',font=(FONT,9),bg=BG,fg='#55677c').pack(anchor='w')

    def choose(self,key):
        _,color=colorchooser.askcolor(f'#{self.vars[key].get():06x}',parent=self.winfo_toplevel())
        if color:self.set_color(key,int(color[1:],16))

    def set_color(self,key,rgb):
        self.vars[key].set(rgb)
        lum=299*(rgb>>16)+587*((rgb>>8)&255)+114*(rgb&255)
        self.buttons[key].configure(bg=f'#{rgb:06x}',text=f'#{rgb:06X}',fg='white' if lum<140000 else '#102334')
        self.edited()

    def value(self):
        return Style(**{k:v.get() for k,v in self.vars.items()})

    def load(self,style):
        for k,v in asdict(style).items():
            if k in self.buttons:self.set_color(k,v)
            else:self.vars[k].set(v)
