"""Per-game Universal launch options. No service access from this dialog."""
import json
import http.client
import queue
import threading
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import font_menu as fonts
from live_translation import Config, valid_engine
from translator.runtime.luna_api import translators
from style_controls import ACCENT, BG, FONT, INK

MODES={'offline':'离线','hybrid':'混合翻译','live':'纯实时翻译'}
HELP={
    'offline':'只读本地译文库和缓存。缺译时保留原文。',
    'hybrid':'优先使用本地译文，缺译时通过 Luna 补译并缓存。',
    'live':'无需预翻译库。先查本机缓存，再向 Luna 请求新译文。',
}


def arguments(mode,db,endpoint,engine,timeout,exact='0'):
    config=Config(mode,endpoint.strip() if mode!='offline' else '',engine.strip(),float(timeout) if mode!='offline' else 8)
    args=['--mode',mode]
    if mode!='live' and db.strip():
        path=Path(db.strip().strip('"')).expanduser()
        if not path.is_file():
            raise ValueError('请重新选择译文库或清空路径。')
        args+=['--db',str(path.resolve())]
    if config.endpoint:
        args+=['--endpoint',config.endpoint,'--timeout-luna',str(config.timeout)]
    if config.engine:
        args+=['--engine',config.engine]
    if mode!='live' and exact=='1':
        args+=['--exact-db']
    return args


class TranslationPanel:
    def __init__(self,parent,folder,title,manual=None,compared=None):
        self.manual=manual
        self.file=folder/'translation.json'
        self.result=None
        try:
            saved=json.loads(self.file.read_text(encoding='utf8'))
            if not isinstance(saved,dict) or not all(isinstance(v,str) for v in saved.values()):
                saved={}
        except (ValueError,OSError):
            saved={}
        if compared:
            saved.update(db=str(compared),engine='',exact='0')
        win=self.win=tk.Toplevel(parent)
        win.title('翻译设置  ·  '+title)
        win.transient(parent)
        win.resizable(False,False)
        win.configure(bg=BG)
        px=lambda v:round(v*win.winfo_fpixels('1i')/96)
        pad=px(18)
        def label(widget,text,size=10,bold=False,fg=INK):
            return tk.Label(widget,text=text,fg=fg,bg=widget['bg'],anchor='w',justify='left',
                            font=(FONT,size,'bold' if bold else 'normal'))
        def button(widget,text,fn,primary=False):
            return tk.Button(widget,text=text,command=fn,relief='flat',cursor='hand2',bd=0,
                             padx=px(12),pady=px(6),bg=ACCENT if primary else '#dfe8ed',
                             fg='white' if primary else INK,font=(FONT,10,'bold'))
        bar=tk.Frame(win,bg='#141e34',padx=pad,pady=px(12))
        bar.pack(fill='x')
        label(bar,'Universal   /   翻译设置',12,True,'white').pack(side='left')
        label(bar,title,10,False,'#81e6d7').pack(side='right')
        body=tk.Frame(win,bg=BG,padx=pad,pady=pad)
        body.pack(fill='both')
        self.mode=tk.StringVar(win,value='offline')
        modes=tk.Frame(body,bg=BG)
        modes.pack(fill='x')
        for key,name in MODES.items():
            tk.Radiobutton(modes,text=name,value=key,variable=self.mode,command=self.refresh,
                font=(FONT,10,'bold'),fg=INK,bg=BG,activebackground=BG,cursor='hand2').pack(side='left',padx=(0,px(16)))
        self.tip=label(body,'',10,False,ACCENT)
        self.tip.pack(fill='x',pady=(px(6),px(14)))
        card=tk.Frame(body,bg='white',padx=px(12),pady=px(8))
        card.pack(fill='x')
        card.columnconfigure(1,weight=1)
        self.fields={}
        self.vars={}
        for row,(key,name,default) in enumerate([
            ('db','预翻译库',''),('engine','翻译器 ID',''),
            ('endpoint','本机接口','http://127.0.0.1:12345/api/translate'),('timeout','超时（秒）','8')]):
            label(card,name,9).grid(row=row,column=0,sticky='w',padx=(0,px(12)),pady=px(9))
            var=self.vars[key]=tk.StringVar(win,value=saved.get(key,default))
            widget=ttk.Combobox if key=='engine' else ttk.Entry
            field=self.fields[key]=widget(card,textvariable=var,width=36,font=(FONT,10))
            field.grid(row=row,column=1,columnspan=1 if row<=1 else 2,sticky='ew')
        self.browse=button(card,'浏览…',self.choose)
        self.browse.grid(row=0,column=2,padx=(px(6),0),pady=px(3),sticky='ew')
        self.fetching=False
        self.fetch=button(card,'读取列表',self.load_engines)
        self.fetch.grid(row=1,column=2,padx=(px(6),0),pady=px(3),sticky='ew')
        self.names={}
        self.fields['engine'].bind('<<ComboboxSelected>>',self.show_engine)
        self.vars['exact']=tk.StringVar(win,value=saved.get('exact','0'))
        self.strict=tk.Checkbutton(body,text='关闭辅助匹配（姓名、控制码、分合句和画面纠错）',
            variable=self.vars['exact'],onvalue='1',offvalue='0',font=(FONT,9),fg=INK,bg=BG,activebackground=BG)
        self.strict.pack(anchor='w',pady=(px(6),0))
        label(body,'库路径留空时自动查找。ID 留空可读人工和单一 Flamecho 译文。',9,False,'#55677c').pack(fill='x',pady=(px(6),0))
        self.note=label(body,'',9)
        self.note.configure(height=2)
        self.note.pack(fill='x',pady=px(8))
        buttons=tk.Frame(body,bg=BG)
        buttons.pack(fill='x')
        button(buttons,'取消',win.destroy).pack(side='left')
        self.start=button(buttons,'',self.submit,True)
        self.start.pack(side='right')
        win.bind('<Escape>',lambda _:win.destroy())
        self.refresh()
        win.update_idletasks()
        x=parent.winfo_rootx()+(parent.winfo_width()-win.winfo_width())//2
        y=parent.winfo_rooty()+(parent.winfo_height()-win.winfo_height())//2
        win.geometry(f'+{max(0,x)}+{max(0,y)}')

    def choose(self):
        path=filedialog.askopenfilename(parent=self.win,title='选择译文库',
            filetypes=[('SQLite','*.sqlite *.db *.sqlite3'),('所有文件','*.*')])
        if path:
            self.vars['db'].set(path)
            self.fields['db'].xview_moveto(1)

    def show_engine(self,event):
        key=self.vars['engine'].get()
        if key in self.names:
            self.tip.configure(text='已选择 '+self.names[key][:34])

    def load_engines(self):
        if self.fetching or self.mode.get()=='offline':
            return
        endpoint=self.vars['endpoint'].get().strip()
        self.fetching=True
        self.fetch.configure(state='disabled')
        self.tip.configure(text='正在读取本机 Luna 翻译器…')
        result=queue.SimpleQueue()
        def worker():
            try:
                result.put({k:name for k,name in translators(endpoint) if valid_engine(k)})
            except (OSError,ValueError,http.client.HTTPException,RecursionError):
                result.put(None)
        def done():
            if result.empty():
                self.win.after(60,done)
                return
            self.fetching=False
            self.refresh()
            if self.mode.get()=='offline' or self.vars['endpoint'].get().strip()!=endpoint:
                return
            data=result.get()
            self.names=data or {}
            self.fields['engine'].configure(values=list(self.names))
            self.tip.configure(text=('无法读取，请检查本机接口及 Luna 服务。' if data is None else
                f'已读取 {len(data)} 个翻译器，请在下拉框选择 ID。'))
        threading.Thread(target=worker,daemon=True).start()
        self.win.after(60,done)

    def refresh(self):
        mode=self.mode.get()
        online=mode!='offline'
        self.fetch.configure(state='normal' if online and not self.fetching else 'disabled')
        self.tip.configure(text=HELP[mode])
        for field in (self.fields['db'],self.browse,self.strict):
            field.configure(state='disabled' if mode=='live' else 'normal')
        for key in ('endpoint','timeout'):
            self.fields[key].configure(state='normal' if online else 'disabled')
        self.note.configure(text=('请开启 LunaTranslator 的本地服务，并检查端口和日译中设置。\n所选翻译器可能将游戏原文发送给外部服务。' if online else
                                  '自动保存的机翻按游戏和翻译器分开。\n沿用相同的翻译器 ID 可以离线复用。'),
                            fg='#995025' if online else '#55677c')
        self.start.configure(text=MODES[mode]+'启动')
        if self.manual:
            self.note.configure(text='手调 Hook 使用独立缓存，按游戏版本、入口参数和翻译器区分。\n'+
                                ('所选翻译器可能将游戏原文发送给外部服务。' if online else
                                 '沿用相同的取词参数和翻译器 ID 可以离线复用。'))

    def submit(self):
        settings={k:v.get().strip() for k,v in self.vars.items()}
        try:
            args=arguments(self.mode.get(),**settings)
            if self.manual and self.mode.get()!='offline' and not self.manual.confirmed():
                if not messagebox.askyesno('确认手调 Hook 原文',
                        self.manual.description+'\n\n请先核对连续几句对白，确认没有乱码、文件名或上一句残留。'
                        '\n所选翻译器可能把原文发送到外部服务并产生费用。'
                        '\n\n已确认取词正确，允许使用这组参数在线翻译吗？',
                        default='no',parent=self.win):
                    return
                self.manual.confirm()
            # Remember the local paths, never silently enable HTTP on next launch.
            fonts.write_setting(self.file,json.dumps(settings,ensure_ascii=False,indent=2))
        except (ValueError,OSError) as exc:
            messagebox.showerror('请检查翻译设置',str(exc),parent=self.win)
            return
        self.result=args
        self.win.destroy()

    def ask(self):
        self.win.grab_set()
        self.win.wait_window()
        return self.result
