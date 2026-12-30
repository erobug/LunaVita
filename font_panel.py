"""Standalone Windows font settings and launcher for LunaVita."""
import ctypes
import os
import re
from pathlib import Path
import subprocess
import sys
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from PIL import Image, ImageDraw, ImageFont, ImageTk
import font_menu as fonts
import subtitle_controls
import text_style
import vita_library
from style_controls import Controls

GAMES = {
    'PCSG00619': '源氏恋絵巻',
    'PCSG00614': 'Alice',
    'PCSG00481': 'Crimson Empire',
    'PCSG00526': 'Peter Pan',
    'PCSG00561': '十二点的钟与灰姑娘',
    'PCSG00580': '魔法使与主人',
}
BG, INK, MUTED, GREEN = '#f2f5f8', '#162238', '#55677c', '#087469'
NAVY, MINT = '#141e34', '#81e6d7'
FONT = 'Microsoft YaHei UI'
MODES = {'universal':'外挂 · Universal 手动 / OCR',
         'hook-overlay':'外挂 · Hook 纯色遮罩',
         'auto-layout':'外挂 · 自动定位',
         'subtitles':'外挂 · QR / MAGES 字幕',
         'menu':'内嵌 · QuinRose 字库'}
HOOK_MODES = ('auto-layout', 'hook-overlay')


def settings_mode(kind):
    return 'universal' if kind == 'hook-overlay' else kind


def qr_database_setting(title, kind):
    if title == 'PCSG00614':
        return fonts.LOCAL/'alice-db.txt'
    suffix = '.source.txt' if title == 'PCSG00619' and kind == 'menu' else '.db.txt'
    return fonts.LOCAL/(title+suffix)


def games(mode, library=None):
    if library is not None:
        allowed = GAMES if mode=='menu' else games('subtitles') if mode=='subtitles' else library
        return {k:v for k,v in library.items() if k in allowed}
    if mode=='menu':
        return GAMES
    if mode=='subtitles':
        return {**{k:GAMES[k] for k in ('PCSG00614','PCSG00619','PCSG00481','PCSG00561')},
                'PCSG01183':'Memories Off'}
    titles={p.name for root in (fonts.LOCAL/'bin/portable/fs/ux0/app',fonts.LOCAL/settings_mode(mode))
            if root.is_dir() for p in root.iterdir() if p.is_dir() and re.fullmatch('[A-Z]{4}[0-9]{5}',p.name)}
    return {k:GAMES.get(k,'Vita') for k in sorted(titles or GAMES.keys())}


def launch_args(title, kind='menu'):
    args = [str(Path(sys.executable).with_name('python.exe')), '-B', '-u', '-X', 'utf8']
    if kind == 'subtitles':
        if title == 'PCSG01183':
            return args + [str(Path(__file__).with_name('subtitle_mode.py'))]
        return args + [str(Path(__file__).with_name('qr_subtitles.py')), title]
    if kind in HOOK_MODES or kind == 'universal':
        flags = ['--hook', '--'+kind] if kind in HOOK_MODES else ['--screen']
        return args + [str(Path(__file__).with_name('universal.py')), title, *flags]
    args += [str(Path(__file__).with_name('launch_qr.py')), title]
    if title == 'PCSG00619':
        args += ['--auto', '--engine', 'Flamecho']
    return args


def sample(path, scale, style=None):
    if path is None:
        path = fonts.first_font(('SourceHanSerifSC-Medium.otf', 'SourceHanSerifSC-Regular.otf',
                                 'simsun.ttc', 'msyh.ttc'))
    # Reopen by path so replacing a file can be previewed without restarting.
    font = ImageFont.truetype(str(path), round(19*scale))
    image = Image.new('RGB', (round(388*scale), round(100*scale)), NAVY)
    d = ImageDraw.Draw(image)
    d.text((round(18*scale), round(19*scale)), '对白预览', font=fonts.ui(round(12*scale), True),
           fill=MINT, anchor='lm')
    mask=Image.new('L',image.size)
    d=ImageDraw.Draw(mask)
    for i, line in enumerate(('「今晚的月色真美。', '　要不要一起去湖边走走？」')):
        d.text((round(14*scale), round((46+28*i)*scale)), line, fill=255, font=font, anchor='lm')
    image=Image.alpha_composite(image.convert('RGBA'),text_style.compose(mask,style or text_style.Style(),scale))
    return image


class FontPanel:
    def __init__(self, window, title=None, target='universal', editor=False):
        self.win = window
        self.editor=editor
        self.session_dir=None
        if editor:
            if not re.fullmatch('[A-Z]{4}[0-9]{5}',title or ''):
                raise ValueError('无效的游戏 ID')
            if path := os.environ.get('LUNAVITA_MENU'):
                self.session_dir=Path(path)
        self.loading=True
        window.title('LunaVita  ·  字体设置')
        window.configure(bg=BG)
        window.resizable(False, False)
        self.scale = window.winfo_fpixels('1i') / 96
        px = lambda n: round(n*self.scale)
        self.px = px
        window.option_add('*TCombobox*Listbox.font', (FONT, 10))
        style = ttk.Style()
        style.configure('TCombobox', padding=px(5))
        self.child = None
        self.compared={}
        self.timer = None
        self.status = tk.StringVar()
        self.mode = tk.StringVar(value='preset')
        self.path = tk.StringVar()
        self.path.trace_add('write', self.edited)

        def label(parent, text, size=10, color=INK, bold=False, **kw):
            return tk.Label(parent, text=text, bg=parent['bg'], fg=color,
                            font=(FONT, size, 'bold' if bold else 'normal'), anchor='w', **kw)

        def button(parent, text, command, primary=False):
            return tk.Button(parent, text=text, command=command, bg=GREEN if primary else '#dfe8ed',
                             fg='white' if primary else INK, activebackground='#a9e4db',
                             activeforeground=INK, font=(FONT, 10, 'bold'), padx=px(12),
                             pady=px(5), bd=0, cursor='hand2', relief='flat')

        header = tk.Frame(window, bg=NAVY, padx=px(20), pady=px(12))
        header.pack(fill='x')
        moon = tk.Canvas(header, width=px(32), height=px(32), highlightthickness=0, bg=NAVY)
        moon.pack(side='left')
        moon.create_oval(px(1), px(4), px(26), px(29), fill=MINT, outline='')
        moon.create_oval(px(9), 0, px(31), px(23), fill=NAVY, outline='')
        moon.create_text(px(23), px(10), text='✦', fill='white', font=('Segoe UI Symbol', 10))
        label(header, 'LunaVita', 15, 'white', True).pack(side='left', padx=px(6))
        label(header, '字体与效果', 10, MINT).pack(side='right')
        columns=tk.Frame(window,bg=BG)
        columns.pack(padx=px(20),pady=px(14))
        body = tk.Frame(columns, bg=BG)
        body.pack(side='left',anchor='n')
        right=tk.Frame(columns,bg=BG)
        right.pack(side='left',anchor='n',padx=(px(18),0))
        self.effects=Controls(right,px,self.restyle)
        self.effects.pack(fill='x')
        button(right,'恢复默认效果',self.reset_style).pack(anchor='e',pady=(px(8),0))
        body.columnconfigure(0, minsize=px(388))

        def row(widget, n, top=0):
            widget.grid(row=n, column=0, sticky='ew', pady=(px(top), 0))
            return widget

        self.library = None
        if vita_library.PACKAGED and not editor:
            from launch_qr import LIBRARY, check_storage
            check_storage()
            self.library = vita_library.installed(LIBRARY.root)
            if not self.library:
                raise ValueError('请先在原版 Vita3K 安装游戏。')
            window.title(f'LunaVita  ·  用户 {LIBRARY.user}  ·  {LIBRARY.root}')
        self.modes=[k for k in MODES if self.library is None or games(k,self.library)]
        self.target=row(ttk.Combobox(body,state='readonly',font=(FONT,10),values=[MODES[k] for k in self.modes]),0)
        self.target.current(self.modes.index(target) if target in self.modes else 0)
        self.target.bind('<<ComboboxSelected>>',lambda e:self.list_games(self.title))
        self.game = row(ttk.Combobox(body, state='readonly', width=26, font=(FONT, 10)), 1, 6)
        if editor:
            self.target.configure(state='disabled')
            self.game.configure(state='disabled')
        self.game.bind('<<ComboboxSelected>>', self.load)
        for n, (key, text) in enumerate((('preset', '本机预设'), ('custom', '自选字体'))):
            row(tk.Radiobutton(body, text=text, value=key, variable=self.mode, anchor='w',
                               command=self.preview, font=(FONT, 10, 'bold'), fg=INK, bg=BG,
                               activebackground=BG, cursor='hand2'), 2+n*2, 12)
        self.preset = row(ttk.Combobox(body, state='readonly', font=(FONT, 10), width=26), 3, 3)
        self.preset.bind('<<ComboboxSelected>>', self.select_preset)
        files = row(tk.Frame(body, bg=BG), 5, 3)
        button(files, '浏览…', self.browse).pack(side='right', padx=(px(7), 0))
        self.entry = tk.Entry(files, textvariable=self.path, width=20, font=(FONT, 10),
                              relief='flat', highlightthickness=1, highlightbackground='#c6d1db',
                              highlightcolor=GREEN, fg=INK)
        self.entry.pack(side='left', expand=True, fill='both')
        row(label(body, '可粘贴 TTF / OTF / TTC 路径。仅引用原文件。', 9, MUTED), 6, 4)
        self.image = row(tk.Label(body, bg=NAVY, bd=0, padx=0, pady=0), 7, 13)
        self.note = row(label(body, '', 9, GREEN, textvariable=self.status, wraplength=px(380),
                              height=2, justify='left'), 8, 4)
        actions = row(tk.Frame(body, bg=BG), 9, 6)
        button(actions, '保存设置', self.save).pack(side='left')
        self.hooks=button(actions,'Hook 试跑',self.try_hook)
        self.start = button(actions, '保存并启动游戏', self.launch, True)
        if not editor:self.start.pack(side='right')
        else:button(actions,'保存并关闭',lambda:self.save() and self.win.destroy(),True).pack(side='right')
        window.bind('<Control-s>', lambda e: self.save())
        self.list_games(title)
        window.after(1200, self.sync)

    def list_games(self,title):
        self.kind=self.modes[self.target.current()]
        choices={title:GAMES.get(title,'Memories Off' if title=='PCSG01183' else 'Vita')} if self.editor else games(self.kind,self.library)
        self.games=list(choices)
        self.game['values']=[f'{key}    ·    {name}' if self.library else f'{name}    ·    {key}' for key,name in choices.items()]
        self.game.current(self.games.index(title) if title in choices else 0)
        self.load()

    def restyle(self):
        if self.loading:return
        if self.timer:self.win.after_cancel(self.timer)
        self.timer=self.win.after(75,self.preview)

    def reset_style(self):
        self.effects.load(text_style.Style(edge=0) if self.kind=='menu' else text_style.Style())

    def state(self):
        return self.mode.get(), self.preset.current(), self.path.get(),self.effects.value()

    def stored(self):
        try:
            file=self.folder/('choice' if self.kind=='menu' else 'settings.txt')
            key=file.read_text(encoding='utf8').split()[0]
        except (OSError,IndexError,UnicodeError):
            key=''
        return key,fonts.custom_path(self.folder),text_style.Style.read(self.folder,self.kind=='menu')

    def sync(self):
        # Follow F8 changes without discarding a path currently being edited.
        if self.stored() != self.previous and self.state() == self.clean:
            self.load()
        self.win.after(1200, self.sync)

    def load(self, event=None):
        self.loading=True
        self.title=self.games[self.game.current()]
        self.folder=self.session_dir or fonts.LOCAL/settings_mode(self.kind)/self.title
        if (self.kind in HOOK_MODES or self.kind=='universal') and not self.editor:
            self.hooks.pack(side='left',padx=self.px(8))
        else:
            self.hooks.pack_forget()
        key,path,style=self.stored()
        self.effects.load(style)
        # The runtime reserves a placeholder even before a path is set.
        # The editor must distinguish that placeholder from a valid font.
        items=(fonts.catalogue(self.folder) if self.kind=='menu' else
               subtitle_controls.font_choices(self.folder))
        if self.kind!='menu' and not (self.kind=='subtitles' and self.title=='PCSG01183'):
            if not any(f.key == fonts.CUSTOM for f in items):
                items=items[:7]
        active=next((i for i in items if i.key==key),items[0])
        self.presets = [item for item in items if item.key != fonts.CUSTOM]
        self.preset['values'] = [item.label for item in self.presets]
        self.preset.current(0 if active.key == fonts.CUSTOM else self.presets.index(active))
        self.path.set(path)
        self.entry.xview_moveto(1)
        self.mode.set('custom' if active.key == fonts.CUSTOM else 'preset')
        self.loading=False
        self.preview()
        self.previous, self.clean = self.stored(), self.state()
        if (self.path.get() or key==fonts.CUSTOM) and not any(f.key == fonts.CUSTOM for f in items):
            self.message('自选字体不可用，请重新指定路径。当前使用本机预设。', True)

    def edited(self, *_):
        if self.loading:return
        self.mode.set('custom')
        if self.timer:
            self.win.after_cancel(self.timer)
        self.timer = self.win.after(300, self.preview)

    def select_preset(self, event):
        self.mode.set('preset')
        self.preview()

    def browse(self):
        path = filedialog.askopenfilename(parent=self.win, title='选择本机字体文件',
            filetypes=[('字体文件', '*.ttf *.otf *.ttc'), ('所有文件', '*.*')])
        if path:
            self.path.set(path)
            self.entry.xview_moveto(1)

    def message(self, text, error=False):
        self.note.configure(fg='#a13938' if error else GREEN)
        self.status.set(text)

    def preview(self):
        if self.timer:
            self.win.after_cancel(self.timer)
            self.timer = None
        try:
            path = (fonts.validate_font(self.path.get()) if self.mode.get() == 'custom'
                    else self.presets[self.preset.current()].path)
            image = sample(path, self.scale,self.effects.value())
            self.message(self.tip())
        except (OSError, ValueError) as exc:
            image = Image.new('RGB', (self.px(388), self.px(100)), NAVY)
            ImageDraw.Draw(image).text((image.width//2, image.height//2), '请选择可用的中文字体',
                                      font=fonts.ui(self.px(15)), anchor='mm', fill=MINT)
            self.message(str(exc), True)
        self.picture = ImageTk.PhotoImage(image)
        self.image.configure(image=self.picture)

    def tip(self):
        if self.kind=='universal' and not self.editor:return '当前使用画面识别。可点「Hook 试跑」搜索原文，保存入口后转到 Hook 纯色遮罩。'
        if self.kind=='menu':return '保存后字效即时更新，内嵌字体下次启动生效。预览以白色模拟游戏字色。'
        if self.kind=='subtitles' and self.title=='PCSG01183':return '此模式预先生成字幕图，保存后下次启动生效。'
        return '保存后字体与效果即时更新。自选位只引用本机文件。'

    def save(self):
        key = fonts.CUSTOM if self.mode.get() == 'custom' else self.presets[self.preset.current()].key
        if self.timer:
            self.preview()
        try:
            if self.kind=='menu':
                fonts.save_choice(self.folder, key, self.path.get())
                self.effects.value().save(self.folder)
            else:
                text_style.save_subtitle(self.folder,key,self.path.get(),self.effects.value())
        except (ValueError, OSError) as exc:
            self.message(str(exc), True)
            return False
        if key != fonts.CUSTOM and self.path.get() != fonts.custom_path(self.folder):
            self.load()
        self.previous, self.clean = self.stored(), self.state()
        self.message('已保存。'+self.tip())
        return True

    def try_hook(self):
        if self.child:
            self.message('请先关闭正在运行的游戏，再切换 Hook。',True)
            return
        from hook_panel import HookPanel
        try:
            panel=HookPanel(self.win,fonts.LOCAL/'auto-layout'/self.title,self.title)
            if panel.ask():
                if panel.saved and panel.db:
                    self.compared[self.title]=panel.db
                else:
                    self.compared.pop(self.title,None)
                if self.kind=='universal' and panel.saved:
                    # These modes share the font and style folder. Keep pending edits.
                    self.kind='hook-overlay'
                    self.target.current(self.modes.index(self.kind))
                    self.message('已切换到 Hook 纯色遮罩。也可选自动定位，两者共用刚保存的入口。')
                else:
                    self.message('已更新当前版本的 Hook 偏好，下次使用 Hook 时生效。')
        except (OSError,ValueError) as exc:
            self.message(str(exc),True)

    def launch(self):
        if self.child or not self.save():
            return
        # The child owns the game and portable lock even if the panel closes.
        args=launch_args(self.title,self.kind)
        if self.kind in HOOK_MODES or self.kind=='universal':
            from translation_panel import TranslationPanel
            manual=None
            if self.kind in HOOK_MODES:
                from hook_panel import installed,saved_launch,sources
                try:
                    ver=installed(self.title)
                    flags,manual=saved_launch(fonts.LOCAL/'auto-layout'/self.title,self.title,ver)
                    if not flags and not any(not src.catalog_site for src in sources(self.title,ver)[0]):
                        self.message('请先试跑并保存 Luna 登记入口或搜索候选，也可切换到手动 / OCR。')
                        self.try_hook()
                        return
                except (OSError,ValueError) as exc:
                    self.message(str(exc),True)
                    return
                args+=flags
            options=TranslationPanel(self.win,self.folder,self.title,manual=manual,
                                     compared=self.compared.get(self.title)).ask()
            if not options:return
            self.compared.pop(self.title,None)
            args+=options
        elif self.title in GAMES:
            setting=qr_database_setting(self.title,self.kind)
            try:
                db=Path(setting.read_text(encoding='utf-8-sig').strip()) if setting.is_file() else None
                if not db or not db.is_file():
                    selected=filedialog.askopenfilename(parent=self.win,title='选择本作的 SQLite 预翻译库',
                        filetypes=[('SQLite','*.sqlite *.sqlite3 *.db'),('所有文件','*.*')])
                    if not selected:return
                    fonts.write_setting(setting,selected)
            except (OSError,ValueError) as exc:
                self.message(str(exc),True)
                return
        self.log = self.folder/f'launch-{os.getpid()}.log'
        try:
            with self.log.open('wb') as output:
                self.child = subprocess.Popen(args, cwd=Path(__file__).parent,
                    stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
                    creationflags=subprocess.CREATE_NO_WINDOW)
        except OSError as exc:
            self.message(str(exc), True)
            return
        self.start.configure(state='disabled', text='启动中…')
        self.running_title = self.title
        self.message('正在检查游戏，请稍候。')
        self.win.after(500, self.poll)

    def poll(self):
        rc = self.child.poll()
        if rc is None:
            if self.start['text'] == '启动中…' and 'F8' in self.log.read_text(encoding='utf8', errors='replace'):
                self.start.configure(text='游戏运行中')
                if self.title == self.running_title and self.state() == self.clean:
                    self.message('游戏已启动，可单独关闭此窗口。')
            self.win.after(800, self.poll)
            return
        self.child = None
        self.start.configure(state='normal', text='保存并启动游戏')
        if rc:
            lines = self.log.read_text(encoding='utf8', errors='replace').strip().splitlines()
            reason = lines[-1] if lines else f'退出码 {rc}'
            messagebox.showerror('游戏启动或运行异常', f'{reason}\n\n日志文件\n{self.log}', parent=self.win)
        else:
            self.log.unlink(missing_ok=True)
            self.message('游戏已关闭。')


if __name__ == '__main__':
    ctypes.windll.user32.SetProcessDPIAware()
    window = tk.Tk()
    try:
        fonts.ui(12,True)
        fonts.ui(12)
    except OSError as exc:
        messagebox.showerror('缺少菜单字体',str(exc),parent=window)
        window.destroy()
        sys.exit(1)
    try:
        if len(sys.argv)==4 and sys.argv[1]=='--editor' and sys.argv[3] in MODES:
            panel=FontPanel(window,sys.argv[2],sys.argv[3],True)
        elif len(sys.argv)==3 and sys.argv[1]=='--library':
            panel=FontPanel(window,sys.argv[2])
        else:
            panel=FontPanel(window)
    except (OSError, ValueError, RuntimeError) as exc:
        messagebox.showerror('无法打开启动器',str(exc),parent=window)
        window.destroy()
        sys.exit(1)
    window.mainloop()
