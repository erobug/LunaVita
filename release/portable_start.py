"""Entry point for the unpacked Windows build. Run with its private interpreter."""
from pathlib import Path
import os
import subprocess
import sys
import vita_library as library

APP = Path(__file__).resolve().parent
BIN = APP/'local/bin'


def check_runtime():
    import sqlite3
    import tkinter
    import PIL
    import font_panel
    import translation_panel
    from qr_psv_patcher import load_builtin_profiles
    if not sys.flags.isolated or not Path(PIL.__file__).is_relative_to(APP/'python'):
        raise ValueError('请使用压缩包内的 python.exe。')
    if not load_builtin_profiles():
        raise ValueError('缺少 QR 配置文件。')
    font_panel.fonts.ui(12, True)
    font_panel.fonts.ui(12)
    for file in ('Vita3K-Universal.exe', 'LunaVita-OCR.exe', 'Vita3K-Luna.exe',
                 'Vita3K-MPK.exe', 'Vita3K-Subtitles.exe', 'Vita3K-QR-Subtitles.exe',
                 'Vita3K-Capture.exe', 'plugins/platforms/qwindows.dll'):
        if not (BIN/file).is_file():
            raise FileNotFoundError(BIN/file)
    print(f'Python {sys.version.split()[0]}  Tk {tkinter.TkVersion}  '
          f'Pillow {PIL.__version__}  SQLite {sqlite3.sqlite_version}  OK', flush=True)


class LibraryPicker:
    def __init__(self, win, initial=None):
        import tkinter as tk
        from tkinter import ttk
        self.win = win
        self.result = None
        self.root = None
        self.games = {}
        win.title('LunaVita  ·  选择 Vita3K 游戏库')
        win.resizable(False,False)
        win.configure(bg='#f2f5f8')
        win.option_add('*Font', ('Microsoft YaHei UI',10))
        bar=tk.Frame(win,bg='#141e34',padx=22,pady=14)
        bar.pack(fill='x')
        tk.Label(bar,text='LunaVita',font=('Microsoft YaHei UI',15,'bold'),
                 bg=bar['bg'],fg='white').pack(side='left')
        tk.Label(bar,text='连接已有游戏库',bg=bar['bg'],fg='#81e6d7').pack(side='right')
        body=tk.Frame(win,padx=22,pady=18,bg=win['bg'])
        body.pack(fill='both')
        def label(text, color='#162238'):
            obj=tk.Label(body, text=text, anchor='w',justify='left',bg=body['bg'],fg=color,
                         wraplength=round(win.winfo_fpixels('1i')*5.7))
            obj.pack(fill='x',pady=(0,8))
            return obj
        label('在原版 Vita3K 中装好固件、字体和游戏后，请先退出原版。')
        self.path=label('', '#087469')
        line=tk.Frame(body,bg=body['bg'])
        line.pack(fill='x',pady=(0,12))
        ttk.Button(line,text='选择目录…',command=self.browse).pack(side='left')
        ttk.Button(line,text='恢复默认路径',command=lambda:self.load(library.default_root())).pack(side='left',padx=8)
        self.user=ttk.Combobox(line,width=6,state='readonly')
        self.user.pack(side='right')
        self.user.bind('<<ComboboxSelected>>',self.refresh)
        tk.Label(line,text='存档用户  ',bg=line['bg']).pack(side='right')
        self.status=label('')
        label('游戏和 Hook 试跑都会使用原版存档，可能触发自动保存。\n请先备份以下目录，再启动游戏。','#a0430e')
        self.saves=label('')
        buttons=tk.Frame(body,bg=body['bg'])
        buttons.pack(fill='x',pady=(8,0))
        self.open=ttk.Button(buttons,text='打开存档目录',command=self.show_saves)
        self.open.pack(side='left')
        self.confirm=tk.Button(buttons,text='使用此游戏库',command=self.accept,relief='flat',
                               bg='#087469',fg='white',padx=14,pady=6,cursor='hand2')
        self.confirm.pack(side='right')
        ttk.Button(buttons,text='取消',command=win.destroy).pack(side='right',padx=12)
        self.load(initial.root if initial else library.default_root(),initial.user if initial else '')

    def browse(self):
        from tkinter import filedialog
        path=filedialog.askdirectory(parent=self.win,mustexist=True,
            title='选择 Vita3K 程序目录、数据目录或 ux0')
        if path:
            self.load(path)

    def load(self,folder,preferred=''):
        self.user.set('')
        self.user['values']=()
        self.root=None
        self.games={}
        self.refresh()
        self.path.configure(text=str(folder))
        try:
            root,uid=library.locate(folder)
            self.path.configure(text=str(root))
            users=library.users(root)
            if not users:
                raise ValueError('未找到 Vita3K 用户。请检查数据目录，或先用原版创建用户。')
            self.root=root
            self.games=library.installed(root)
            self.user['values']=users
            active=preferred or uid
            if active in users or (len(users)==1 and not preferred):
                self.user.set(active if active in users else users[0])
            self.refresh()
        except (ValueError,OSError) as exc:
            self.status.configure(text=str(exc),fg='#a0430e')

    def refresh(self,event=None):
        self.confirm.configure(state='disabled')
        self.open.configure(state='disabled')
        self.saves.configure(text='')
        self.status.configure(text='请选择存档用户。',fg='#a0430e')
        if self.root is None or not self.user.get():
            return
        selection=library.Library(self.root,self.user.get())
        try:
            selection.validate()
            if not self.games:
                raise ValueError('没有找到已安装的游戏，请先用原版 Vita3K 安装。')
        except (OSError,ValueError) as exc:
            self.status.configure(text=str(exc))
            return
        self.status.configure(text=f'已识别 {len(self.games)} 款游戏，直接使用原版固件和游戏文件。',fg='#087469')
        self.saves.configure(text=str(selection.saves))
        self.open.configure(state='normal')
        self.confirm.configure(state='normal')

    def show_saves(self):
        path=library.Library(self.root,self.user.get()).saves
        os.startfile(path if path.is_dir() else path.parent)

    def accept(self):
        from tkinter import messagebox
        selection=library.Library(self.root,self.user.get())
        try:
            with library.launch_lock(APP/'local'):
                selection.save(APP/'local')
        except (ValueError,OSError,RuntimeError) as exc:
            messagebox.showerror('无法选择游戏库',str(exc),parent=self.win)
            return
        self.result=selection
        self.win.destroy()


def main(mode):
    for key in ('TCL_LIBRARY','TK_LIBRARY','QT_PLUGIN_PATH','QT_QPA_PLATFORM_PLUGIN_PATH','LUNAVITA_LIBRARY'):
        os.environ.pop(key, None)
    check_runtime()
    if mode == '--check':
        import hook_panel, universal_match, qr_subtitles, subtitle_mode, launch_mpk
        selection=library.selected()
        if selection:
            selection.check(APP/'local')
        root=selection.root if selection else library.default_root()
        print('游戏库',root,'已安装',len(library.installed(root)),'款')
        return
    if mode not in ('setup','play'):
        raise ValueError('Use setup, play or --check')
    selection=None
    try:
        selection=library.selected()
        if selection:
            selection.check(APP/'local')
            if not library.installed(selection.root):
                mode='setup'
    except (OSError,ValueError):
        mode='setup'
    if mode == 'setup' or not selection:
        import ctypes
        import tkinter as tk
        ctypes.windll.user32.SetProcessDPIAware()
        win=tk.Tk()
        picker=LibraryPicker(win,selection)
        win.mainloop()
        selection=picker.result
        if not selection:
            return
    selection.check(APP/'local')
    games=library.installed(selection.root)
    if not games:
        raise ValueError('请先用原版 Vita3K 安装游戏。')
    subprocess.Popen([APP/'python/pythonw.exe','-B','-X','utf8',APP/'font_panel.py',
                      '--library',next(iter(games))],cwd=APP,
                     env=dict(os.environ,LUNAVITA_LIBRARY=selection.token))


if __name__ == '__main__':
    try:
        main(sys.argv[1])
    except Exception as exc:
        sys.exit(f'LunaVita  {exc}')
