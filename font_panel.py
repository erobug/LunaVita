"""Standalone Windows font settings and launcher for LunaVita."""
import ctypes
import os
from pathlib import Path
import subprocess
import sys
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from PIL import Image, ImageDraw, ImageFont, ImageTk
import font_menu as fonts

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


def launch_args(title):
    args = [str(Path(sys.executable).with_name('python.exe')), '-B', '-u', '-X', 'utf8',
            str(Path(__file__).with_name('launch_qr.py')), title]
    if title == 'PCSG00619':
        args += ['--auto', '--engine', 'Flamecho']
    return args


def sample(path, scale):
    if path is None:
        path = fonts.first_font(('SourceHanSerifSC-Medium.otf', 'SourceHanSerifSC-Regular.otf',
                                 'simsun.ttc', 'msyh.ttc'))
    # Reopen by path so replacing a file can be previewed without restarting.
    font = ImageFont.truetype(str(path), round(19*scale))
    image = Image.new('RGB', (round(388*scale), round(100*scale)), NAVY)
    d = ImageDraw.Draw(image)
    d.text((round(18*scale), round(19*scale)), '对白预览', font=fonts.ui(round(12*scale), True),
           fill=MINT, anchor='lm')
    for i, line in enumerate(('「今晚的月色真美。', '　要不要一起去湖边走走？」')):
        d.text((round(14*scale), round((46+28*i)*scale)), line, fill='white', font=font, anchor='lm')
    return image


class FontPanel:
    def __init__(self, window):
        self.win = window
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
        label(header, '正文与选项字体', 10, MINT).pack(side='right')
        body = tk.Frame(window, bg=BG)
        body.pack(padx=px(22), pady=px(16))
        body.columnconfigure(0, minsize=px(388))

        def row(widget, n, top=0):
            widget.grid(row=n, column=0, sticky='ew', pady=(px(top), 0))
            return widget

        row(label(body, '选择游戏', bold=True), 0)
        self.game = row(ttk.Combobox(body, state='readonly', width=26, font=(FONT, 10),
                                     values=[f'{name}    ·    {key}' for key, name in GAMES.items()]), 1, 4)
        self.game.bind('<<ComboboxSelected>>', self.load)
        self.game.current(0)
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
        self.start = button(actions, '保存并启动游戏', self.launch, True)
        self.start.pack(side='right')
        window.bind('<Control-s>', lambda e: self.save())
        self.load()
        window.after(1200, self.sync)

    def state(self):
        return self.mode.get(), self.preset.current(), self.path.get()

    def stored(self):
        try:
            key = (self.folder/'choice').read_bytes()
        except OSError:
            key = b''
        return key, fonts.custom_path(self.folder)

    def sync(self):
        # Follow F8 changes without discarding a path currently being edited.
        if self.stored() != self.previous and self.state() == self.clean:
            self.load()
        self.win.after(1200, self.sync)

    def load(self, event=None):
        self.title = list(GAMES)[self.game.current()]
        self.folder = fonts.LOCAL/'menu'/self.title
        items = fonts.catalogue(self.folder)
        active = fonts.preference(self.folder, items)
        self.presets = [item for item in items if item.key != fonts.CUSTOM]
        self.preset['values'] = [item.label for item in self.presets]
        self.preset.current(0 if active.key == fonts.CUSTOM else self.presets.index(active))
        self.path.set(fonts.custom_path(self.folder))
        self.entry.xview_moveto(1)
        self.mode.set('custom' if active.key == fonts.CUSTOM else 'preset')
        self.preview()
        self.previous, self.clean = self.stored(), self.state()
        if self.path.get() and not any(f.key == fonts.CUSTOM for f in items):
            self.message('自选字体不可用，请重新指定路径。当前使用本机预设。', True)

    def edited(self, *_):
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
            image = sample(path, self.scale)
            self.message('设置按游戏保存，下次启动时生效。')
        except (OSError, ValueError) as exc:
            image = Image.new('RGB', (self.px(388), self.px(100)), NAVY)
            ImageDraw.Draw(image).text((image.width//2, image.height//2), '请选择可用的中文字体',
                                      font=fonts.ui(self.px(15)), anchor='mm', fill=MINT)
            self.message(str(exc), True)
        self.picture = ImageTk.PhotoImage(image)
        self.image.configure(image=self.picture)

    def save(self):
        key = fonts.CUSTOM if self.mode.get() == 'custom' else self.presets[self.preset.current()].key
        if self.timer:
            self.preview()
        try:
            fonts.save_choice(self.folder, key, self.path.get())
        except (ValueError, OSError) as exc:
            self.message(str(exc), True)
            return False
        if key != fonts.CUSTOM and self.path.get() != fonts.custom_path(self.folder):
            self.load()
        self.previous, self.clean = self.stored(), self.state()
        self.message('已保存。下次启动这款游戏时生效。')
        return True

    def launch(self):
        if self.child or not self.save():
            return
        # The child owns the game and portable lock even if the panel closes.
        self.log = self.folder/f'launch-{os.getpid()}.log'
        try:
            with self.log.open('wb') as output:
                self.child = subprocess.Popen(launch_args(self.title), cwd=Path(__file__).parent,
                    stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT,
                    creationflags=subprocess.CREATE_NO_WINDOW)
        except OSError as exc:
            self.message(str(exc), True)
            return
        self.start.configure(state='disabled', text='启动中…')
        self.running_title = self.title
        self.message('正在检查游戏。首次生成字库约需 1–2 分钟。')
        self.win.after(500, self.poll)

    def poll(self):
        rc = self.child.poll()
        if rc is None:
            if self.start['text'] == '启动中…' and '按 F8' in self.log.read_text(encoding='utf8', errors='replace'):
                self.start.configure(text='游戏运行中')
                if self.title == self.running_title and self.state() == self.clean:
                    self.message('游戏已启动，可单独关闭此窗口。更改字体后下次启动生效。')
            self.win.after(800, self.poll)
            return
        self.child = None
        self.start.configure(state='normal', text='保存并启动游戏')
        if rc:
            lines = self.log.read_text(encoding='utf8', errors='replace').strip().splitlines()
            reason = lines[-1] if lines else f'退出码 {rc}'
            if 'Close the other QR' in reason:
                reason = '请先关闭正在运行的 QR 游戏。'
            messagebox.showerror('游戏启动或运行异常', f'{reason}\n\n日志文件\n{self.log}', parent=self.win)
        else:
            self.log.unlink(missing_ok=True)
            self.message('游戏已关闭。')


if __name__ == '__main__':
    ctypes.windll.user32.SetProcessDPIAware()
    window = tk.Tk()
    panel = FontPanel(window)
    window.mainloop()
