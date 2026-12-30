"""Find guest text sources and compare raw lines before playing."""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import queue
import re
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

import font_menu
import hook_profiles as profiles
import hook_search
import luna_hook
import luna_registry
from pretranslation import Library
from launch_qr import UX
from style_controls import ACCENT, BG, FONT, INK

DEFAULT='跟随入口'
MUTED='#55677c'
FILTERS={'plain':'不处理','kana':'半角假名转平假名','symbols':'去除特殊符号',
         'format':'清除格式控制码','brackets':'清除方括号控制码'}
ERRORS=(OSError,ValueError,KeyError,TypeError,IndexError,AttributeError)


@dataclass(frozen=True)
class Source:
    key: str
    label: str
    flags: tuple
    sites: tuple = ()
    sample: str = ''
    segment: tuple = ()
    catalog_site: luna_registry.Site | None = None

    def defaults(self):
        if len(self.sites)==1:
            return tuple(self.sites[0][k] for k in ('register','codec','filter'))
        return ('','','')

    def arguments(self,reg,codec,kind):
        if self.catalog_site and (reg or codec or kind):
            raise ValueError('Luna 登记入口使用固定参数')
        if reg not in ('',*profiles.REGISTERS) or (not reg and len(self.sites)==1):
            raise ValueError('请选择有效寄存器')
        if ((codec,kind)!=('','') and (len(self.sites)!=1 or
                (codec,kind) not in [(c,f) for c,f,_ in luna_hook.TRIAL])):
            raise ValueError('编码和过滤方式不匹配')
        if not codec and len(self.sites)==1:
            raise ValueError('请选择编码')
        args=list(self.flags)
        r,c,f=self.defaults()
        if reg!=r:
            args+=['--register',reg]
        if (codec,kind)!=(c,f):
            args+=['--codec',codec,'--filter',kind]
        return args

    def settings(self,values):
        self.arguments(*values)
        # Bind the preference to the actual rules, never just a ranking number.
        return dict(source=self.key,sites=[{k:s[k] for k in ('guest_pc','register','codec','filter')}
                                          for s in self.sites],values=list(values))


def installed(title):
    return profiles.version((UX/'app'/title/'sce_sys/param.sfo').read_bytes())


def sources(title,ver):
    result=[]
    errors=[]
    path=profiles.path(title,ver)
    if path.is_file():
        try:
            data=json.loads(path.read_text(encoding='utf8'))
            profiles.encode(data,title,ver)
            result.append(Source('saved','本机验证记录',('--saved-hook',),tuple(data['sites']),
                                 segment=(data['base'],data['size'])))
        except ERRORS:
            errors.append('验证记录无效，可改用内置规则。')
    if preset:=profiles.PRESETS.get((title,ver)):
        result.append(Source('builtin','Luna 推荐  ·  R3',('--builtin',),tuple(preset['sites']),
                             segment=(preset['base'],preset['size'])))
    elif title in luna_hook.SUPPORTED and ver=='01.00':
        result.append(Source('builtin','游戏专用内置规则',('--builtin',)))
        if title==luna_hook.KENKA:
            result.append(Source('alt','内置备用入口',('--hook-alt',)))
    for site in luna_registry.entries(title,ver):
        # The two Kenka sites already have explicit, tested selectors.
        if title==luna_hook.KENKA and ver=='01.00':
            continue
        result.append(Source(site.key,site.label,('--luna-site',site.key),catalog_site=site))
    if not result and any(s.title==title for s in luna_registry.SITES.values()):
        errors.append('Luna 有登记，当前版本或专用读取方式暂不可用。')
    return result,errors


def candidates(title,ver,run):
    base,size,rows=profiles.discovery(title,ver,run,True)
    def caption(name):
        return re.sub(r'^(part|page)(\d+)$',lambda m:('段 ' if m[1]=='part' else '标记 ')+m[2],name)
    return [Source(run+'#'+str(i),f"#{i}   {s['register']}   {s['codec']}   ·   {s['distinct']} 种文本   "
                   +' '.join(next(reversed(s['samples'].values())).split())[:15],
                   ('--from-run',run,'--candidate',str(i),'--blind'),(s,),
                   '\n'.join(f'{caption(k)}    {v}' for k,v in s['samples'].items()),(base,size))
            for i,s in enumerate(rows,1)]


def preference(folder,ver):
    return folder/f'hook-{ver}.json'


def restore(folder,title,ver):
    file=preference(folder,ver)
    if not file.is_file():
        return None
    try:
        data=json.loads(file.read_text(encoding='utf8'))
        if data=={}:
            return None
        key=data['source']
        choices=candidates(title,ver,key.split('#')[0]) if '#' in key else sources(title,ver)[0]
        for src in choices:
            if src.key==key and src.settings(data['values'])==data:
                return src,tuple(data['values'])
    except ERRORS:
        pass
    raise ValueError('Hook 来源或设置已变化，请在「Hook 试跑」重新选择或恢复自动。')


@dataclass(frozen=True)
class ManualHook:
    key: str
    description: str
    confirmation: Path
    wire: str | None
    register: str
    alternate: bool
    catalog_site: luna_registry.Site | None = None

    def confirmed(self):
        try:
            return self.confirmation.read_text(encoding='ascii').strip()==self.key
        except (OSError,UnicodeError):
            return False

    def confirm(self):
        font_menu.write_setting(self.confirmation,self.key)


def saved_launch(folder,title,ver):
    selection=restore(folder,title,ver)
    if selection is None:
        return [],None
    src,values=selection
    flags=src.arguments(*values)
    if not any(k in flags for k in ('--candidate','--register','--codec','--luna-site')):
        return flags,None
    reg,codec,kind=values
    wire=None
    if src.sites:
        # Use the freshly validated source, never a PC from the preference.
        rows=[dict(row,register=reg or row['register'],codec=codec or row['codec'],
                   filter=kind or row['filter']) for row in src.sites]
        base,size=src.segment
        wire=profiles.encode(dict(schema=1,title=title,version=ver,base=base,size=size,sites=rows),title,ver)
        detail='\n'.join(f"{s['guest_pc']}   {s['register']}   {s['codec']}   {s['filter']}" for s in rows)
    else:
        detail=src.label+'   '+reg
    # A different run/rank with identical effective parameters can reuse the
    # same cache. Never hash samples or store dialogue in the confirmation.
    identity=[title,ver,wire or [src.key,reg]]
    key=hashlib.sha256(json.dumps(identity).encode()).hexdigest()[:24]
    manual=ManualHook(key,f'{title}   {ver}\n{detail}',folder/f'hook-confirmed-{ver}.txt',
                      wire,reg,src.key=='alt',src.catalog_site)
    return ['--manual-hook',key],manual


def preview_args(title,flags):
    return [str(Path(sys.executable).with_name('python.exe')),'-B','-u','-X','utf8',
            str(Path(__file__).with_name('universal.py')),title,'--hook','--inspect',*flags]


def rank_sources(rows,library):
    if not library:
        return list(rows),{}
    scores={s.key:library.score(s.sites[0]['samples']) for s in rows if '#' in s.key}
    def rank(source):
        if source.key not in scores:
            return ()
        (streak,ordered,count,exact),hits=scores[source.key]
        rate=len(hits)/max(1,len(source.sites[0]['samples'])) if count else 0
        return streak,ordered,rate,count,exact
    return sorted(rows,key=rank,reverse=True),scores


class HookPanel:
    def __init__(self,parent,folder,title):
        self.folder,self.title=folder,title
        self.ver=installed(title)
        self.running=False
        self.changed=False
        self.saved=False
        self.library=self.db=None
        self.scores={}
        self.fixed,errors=sources(title,self.ver)
        self.runs=[p.name for p in sorted((profiles.ROOT/'pilot/runs').glob(title+'-*'),reverse=True)
                   if (p/'work/samples.tsv').is_file() and (p/'events.jsonl').is_file()]
        selected=None
        try:
            selected=restore(folder,title,self.ver)
        except ValueError as exc:
            errors.append(str(exc))
        win=self.win=tk.Toplevel(parent)
        win.title('LunaVita  ·  Hook 试跑')
        win.transient(parent)
        win.resizable(False,False)
        win.configure(bg=BG)
        px=lambda n:round(n*win.winfo_fpixels('1i')/96)
        def label(parent,text,fg=INK,size=10):
            return tk.Label(parent,text=text,font=(FONT,size),fg=fg,bg=parent['bg'],anchor='w',justify='left')
        def button(text,fn,primary=False):
            return tk.Button(actions,text=text,command=fn,relief='flat',cursor='hand2',bd=0,
                padx=px(13),pady=px(6),font=(FONT,10,'bold'),bg=ACCENT if primary else '#dfe8ed',
                fg='white' if primary else INK)
        bar=tk.Frame(win,bg='#141e34',padx=px(18),pady=px(12))
        bar.pack(fill='x')
        label(bar,'Hook  /  取词试跑','white',12).pack(side='left')
        label(bar,title+'   ·   '+self.ver,'#81e6d7').pack(side='right')
        body=tk.Frame(win,bg=BG,padx=px(18),pady=px(14))
        body.pack(fill='both')
        tools=tk.Frame(body,bg=BG)
        tools.pack(fill='x',pady=(0,px(6)))
        def action(text,fn):
            b=tk.Button(tools,text=text,command=fn,font=(FONT,9,'bold'),relief='flat',
                        bg='#dfe8ed',fg=INK,cursor='hand2',bd=0,padx=px(8),pady=px(4))
            b.pack(side='left',padx=(0,px(6)))
            return b
        self.browse=action('选预翻译库…',self.choose_db)
        self.remove=action('取消对照',self.clear_db)
        self.db_label=label(tools,'可选  ·  按连续命中排序，保留原编号',MUTED,9)
        self.db_label.pack(side='left')
        def combo(parent,width):
            return ttk.Combobox(parent,state='readonly',font=(FONT,10),width=width)
        for name,attr,fn in [('来源','group',self.load),('入口','site',self.reset)]:
            row=tk.Frame(body,bg=BG)
            row.pack(fill='x',pady=(0,px(6)))
            label(row,name).pack(side='left',padx=(0,px(12)))
            box=combo(row,48)
            box.pack(side='left',fill='x',expand=True)
            box.bind('<<ComboboxSelected>>',fn)
            setattr(self,attr,box)
        self.groups()
        row=tk.Frame(body,bg=BG)
        row.pack(fill='x')
        label(row,'筛选').pack(side='left',padx=(0,px(12)))
        self.query=tk.StringVar()
        self.find=ttk.Entry(row,textvariable=self.query,font=(FONT,10),width=20)
        self.find.pack(side='left',fill='x',expand=True)
        self.count=label(row,'',MUTED,9)
        self.count.pack(side='left',padx=(px(8),0))
        fields=tk.Frame(body,bg=BG)
        fields.pack(fill='x',pady=px(6))
        for i,(name,attr,width) in enumerate([('参数寄存器','reg',11),('文本编码','codec',12),('过滤方式','kind',21)]):
            label(fields,name).grid(row=0,column=i,sticky='w')
            box=combo(fields,width)
            box.grid(row=1,column=i,sticky='ew',padx=(0,px(9) if i<2 else 0),pady=px(4))
            fields.columnconfigure(i,weight=1)
            setattr(self,attr,box)
        self.codec.bind('<<ComboboxSelected>>',self.filters)
        for field in (self.reg,self.codec,self.kind):
            field.bind('<<ComboboxSelected>>',self.edited,add='+')
        self.hint=label(body,'',ACCENT,9)
        self.hint.pack(fill='x')
        self.output=ScrolledText(body,width=54,height=6,font=(FONT,10),wrap='char',relief='flat',
                                 padx=px(10),pady=px(8),bg='#141e34',fg='#daeeef',state='disabled')
        self.output.pack(fill='both',pady=px(8))
        label(body,'搜索和试跑均离线，不隐藏原文。关闭游戏后可换入口。\n保存后可选离线、混合或纯实时翻译。首次在线使用需确认取词。',MUTED,9).pack(fill='x')
        self.status=label(body,'',ACCENT,9)
        self.status.configure(wraplength=px(490))
        self.status.pack(fill='x',pady=px(6))
        actions=tk.Frame(body,bg=BG)
        actions.pack(fill='x')
        self.scan=button('自动搜索 Hook',self.search,True)
        self.scan.pack(side='left')
        self.auto=button('恢复自动',self.clear)
        self.auto.pack(side='left',padx=px(6))
        self.save=button('保存用于启动',self.apply,True)
        self.save.pack(side='right')
        self.start=button('只看原文试跑',self.preview)
        self.start.pack(side='right',padx=px(8))
        group=selected[0].key.split('#')[0] if selected else ''
        self.group.current(self.runs.index(group)+1 if group in self.runs else int(not self.fixed and bool(self.runs)))
        self.load()
        self.query.trace_add('write',self.filter_rows)
        if selected and selected[0] in self.options:
            self.site.current(self.options.index(selected[0]))
            self.reset(values=selected[1])
            self.status.configure(text='已载入此版本的启动偏好。')
        if errors:
            self.status.configure(text=' '.join(errors),fg='#993e27')
        win.protocol('WM_DELETE_WINDOW',self.close)
        win.bind('<Escape>',lambda _:self.close())
        win.update_idletasks()
        win.geometry(f'+{max(0,parent.winfo_rootx()+(parent.winfo_width()-win.winfo_width())//2)}+{max(0,parent.winfo_rooty()+(parent.winfo_height()-win.winfo_height())//2)}')

    def output_text(self,text,clear=False):
        area=self.output
        area.configure(state='normal')
        if clear:
            area.delete('1.0','end')
        area.insert('end',text)
        area.delete('1.0','end-120lines')
        area.see('end')
        area.configure(state='disabled')

    def groups(self):
        self.group['values']=['内置与本机验证记录',*['搜索记录  ·  '+run for run in self.runs]]

    def choose_db(self):
        path=filedialog.askopenfilename(parent=self.win,title='选择本作的预翻译库进行离线对照',
                filetypes=[('SQLite','*.sqlite *.db *.sqlite3'),('所有文件','*.*')])
        if path:
            self.load_db(Path(path))

    def load_db(self,path):
        self.running=True
        self.enable()
        self.status.configure(text='正在只读加载预翻译库…',fg=ACCENT)
        result=queue.SimpleQueue()
        def worker():
            try:
                result.put(Library.open(path))
            except Exception as exc:
                result.put(str(exc))
        def done():
            if result.empty():
                self.win.after(80,done)
                return
            self.running=False
            library=result.get()
            if isinstance(library,str):
                self.enable()
                self.status.configure(text='加载失败，未切换库。'+library,fg='#993e27')
                return
            self.db,self.library=path,library
            self.db_label.configure(text=f'{path.name[:20]}  ·  {len(library.locations):,} 条')
            self.refresh_comparison()
            self.status.configure(text='已按本库对照。保存入口后，翻译设置会带入此库。',fg=ACCENT)
        threading.Thread(target=worker,daemon=True).start()
        done()

    def clear_db(self):
        self.db=self.library=None
        self.db_label.configure(text='可选  ·  按连续命中排序，保留原编号')
        self.status.configure(text='已恢复原排序。')
        self.refresh_comparison()

    def refresh_comparison(self):
        if self.group.current():
            self.filter_reset()
        elif self.options:
            self.reset(values=self.values())
        else:
            self.enable()

    def load(self,event=None):
        group=self.group.current()
        self.rows=[]
        self.status.configure(text='',fg=ACCENT)
        try:
            self.rows=candidates(self.title,self.ver,self.runs[group-1]) if group else self.fixed
        except ERRORS:
            self.status.configure(text='该次采样不完整或版本不符，请改选其他来源。',fg='#993e27')
        self.filter_reset()

    def filter_reset(self):
        self.ranked,self.scores=rank_sources(self.rows,self.library)
        if self.query.get():
            self.query.set('')
        else:
            self.filter_rows()

    def filter_rows(self,*_):
        needle=self.query.get().strip()
        self.options=self.ranked
        if needle and self.group.current():
            self.options=[s for s in self.ranked if
                          any(needle in value for value in s.sites[0]['samples'].values())]
        self.count.configure(text=f'日文片段  ·  {len(self.options)} / {len(self.rows)}' if self.group.current() else '仅筛选搜索记录')
        def label(s):
            if s.key not in self.scores:
                return s.label
            score,hits=self.scores[s.key]
            return f'命中 {len(hits)}/{len(s.sites[0]["samples"])} · 连续 {score[0]}   '+s.label
        self.site['values']=[label(s) for s in self.options]
        self.site.set('')
        if self.options:
            self.site.current(0)
        self.reset()

    def enable(self):
        for field in (self.site,self.reg,self.codec,self.kind):
            enabled=self.options and (field is self.site or
                    (not self.current().catalog_site and (field is self.reg or len(self.current().sites)==1)))
            field.configure(state='readonly' if enabled and not self.running else 'disabled')
        self.group.configure(state='disabled' if self.running else 'readonly')
        self.find.configure(state='normal' if self.group.current() and self.rows and not self.running else 'disabled')
        self.scan.configure(state='disabled' if self.running else 'normal')
        self.browse.configure(state='disabled' if self.running else 'normal')
        self.remove.configure(state='normal' if self.library and not self.running else 'disabled')
        self.start.configure(text='对照试跑' if self.library else '只看原文试跑')
        self.auto.configure(state='disabled' if self.running else 'normal')
        for b in (self.start,self.save):
            b.configure(state='normal' if self.options and not self.running else 'disabled')

    def current(self):
        return self.options[self.site.current()]

    def reset(self,event=None,values=None):
        self.enable()
        if not self.options:
            for box in (self.reg,self.codec,self.kind):
                box.set('')
            self.hint.configure(text='没有可用入口')
            self.output_text('没有匹配的样本。试试更短的日文，或清空筛选。' if self.rows else
                             '点「自动搜索 Hook」启动游戏，推进几句对白后关闭游戏。\n搜索会列出候选和原文。找不到正文时可用手动 / OCR。',True)
            return
        src=self.current()
        reg,codec,kind=values or src.defaults()
        self.reg['values']=profiles.REGISTERS if codec else (DEFAULT,*profiles.REGISTERS)
        self.reg.set(reg or DEFAULT)
        self.codec['values']=list(luna_hook.PROFILES)
        self.codec.set(codec or DEFAULT)
        self.kind.set(DEFAULT)
        if codec:
            self.filters()
            self.kind.current(self.labels.index(kind))
        self.hint.configure(text=('入口默认    '+'  /  '.join(f"{s['guest_pc']}   {s['register']}   {s['codec']}   {s['filter']}"
                              for s in src.sites) if src.sites else '专用规则保留合句和解码。切换寄存器会影响所有启用的入口。'))
        if site:=src.catalog_site:
            self.reg.set(f'R{1 if site.reader=="PCSG00912" else site.register}')
            self.codec.set(site.codec)
            self.kind.set(site.cleaner if site.cleaner!='0' else '不处理')
            self.hint.configure(text=f'读取  {site.reader if site.reader!="0" else "直接字符串"}   ·   过滤  {site.cleaner if site.cleaner!="0" else "无"}')
            self.output_text('Luna 源码登记，尚需实机核对。固定参数仅用于此入口。\n'
                '建议先选库对照连续三句，排除姓名、菜单和提前出现的对白。\n'
                '没有正文时请换另一条登记或自动搜索 Hook。',True)
            return
        if src.key in self.scores:
            score,hits=self.scores[src.key]
            lines=[f'原参数样本   ·   连续 {score[0]} 句   ·   库内相邻 {score[1]} 次']
            for k,v in src.sites[0]['samples'].items():
                hit=hits.get(k)
                lines.append(v+('\n  →  '+hit.kind+'  '+hit.text if hit else '  ·  未命中'))
            self.output_text('\n'.join(lines),True)
            return
        self.output_text(('探测时的样本（原参数）\n'+src.sample) if src.sample else
                         '进入游戏对白后，这里会显示取到的原文。\n建议连续比对三句，留意漏句、乱码和上一句残留。',True)

    def edited(self,event):
        self.output_text('参数已更改。请重新试跑，核对游戏中显示的原文。',True)
        self.status.configure(text='',fg=ACCENT)

    def filters(self,event=None):
        self.labels=[k for k,_ in luna_hook.PROFILES[self.codec.get()]]
        self.kind['values']=[FILTERS[k] for k in self.labels]
        self.kind.current(0)

    def values(self):
        if self.current().catalog_site:
            return ('','','')
        if len(self.current().sites)==1:
            return self.reg.get(),self.codec.get(),self.labels[self.kind.current()]
        return ('' if self.reg.get()==DEFAULT else self.reg.get()),'',''

    def clear(self):
        self.persist({})

    def apply(self):
        self.persist(self.current().settings(self.values()))

    def persist(self,data):
        try:
            font_menu.write_setting(preference(self.folder,self.ver),json.dumps(data,indent=2))
        except OSError as exc:
            self.status.configure(text=str(exc),fg='#993e27')
            return
        self.changed=True
        self.saved=bool(data)
        self.close()

    def search(self):
        if self.running or not messagebox.askokcancel('自动搜索 Hook',
                '请先备份存档并退出原版。游戏可能自动保存。\n\n'
                '正常进入剧情，推进 3–6 句，每句停留约 2 秒，再关闭游戏。\n'
                '搜索可能让游戏变慢。原文样本仅保存在本机，请勿上传。\n\n'
                '现在启动游戏？',parent=self.win):
            return
        self.running=True
        self.enable()
        updates=queue.SimpleQueue()
        mark=threading.Event()
        self.scan.configure(text='标记本句',state='normal',command=mark.set)
        self.status.configure(text='等待游戏启动…',fg=ACCENT)
        self.output_text('推进 3–6 句对白，每句停留约 2 秒，然后关闭游戏。\n\n'
                         '默认自动分段。也可以在每句显示完整时点「标记本句」。\n'
                         '有至少两次不同的标记时，只按标记分析。\n'
                         '分析完成后，可输入画面中的日文片段筛选入口。',True)
        def work():
            try:
                run,limited=hook_search.search(self.title,self.ver,mark,
                    lambda *data:updates.put(('progress',data)))
                updates.put(('analyzing',None))
                rows=candidates(self.title,self.ver,run)
                updates.put(('done',(run,limited,rows)))
            except Exception as exc:
                updates.put(('error',str(exc)))
        def poll():
            while True:
                try:
                    event,data=updates.get_nowait()
                except queue.Empty:
                    self.win.after(120,poll)
                    return
                if event=='progress':
                    n,m,limit=data
                    self.status.configure(text='已达到采样上限，请关闭游戏查看结果。' if limit else
                        f'搜索中   ·   自动分段 {n}   ·   已标记 {m}   ·   关闭游戏后分析')
                    if limit:
                        self.scan.configure(state='disabled')
                elif event=='analyzing':
                    self.status.configure(text='正在分析本机样本…')
                    self.scan.configure(state='disabled')
                else:
                    break
            self.running=False
            self.scan.configure(text='自动搜索 Hook',command=self.search)
            if event=='error':
                self.reset()
                self.status.configure(text='搜索失败，原选择未变。'+data,fg='#993e27')
                return
            run,limited,self.rows=data
            self.runs.insert(0,run)
            self.groups()
            self.group.current(1)
            self.filter_reset()
            if self.rows:
                from discover import dialogue_score
                message=('候选未经验证，请用日文片段筛选，再试跑核对连续对白。'
                         if dialogue_score(self.rows[0].sites[0])[0]>=2 else
                         '未识别到连续对白，可能只有菜单或乱码。请核对原文，或在剧情中再搜。')
            else:
                message='未找到候选。请更换场景重搜，或使用手动 / OCR。'
            if self.scores:
                n=self.scores[self.ranked[0].key][0][0]
                message=(f'首位连续命中 {n} 句。请点「对照试跑」核对是否同步。' if n else
                         '本轮未匹配到有效长句，请检查版本、译文库或换场景。')
            self.status.configure(text=('已到采样上限。' if limited else '')+message,fg=ACCENT)
        threading.Thread(target=work,daemon=True).start()
        poll()

    def preview(self):
        flags=self.current().arguments(*self.values())
        if self.db:
            flags+=['--db',str(self.db)]
        try:
            child=subprocess.Popen(preview_args(self.title,flags),cwd=Path(__file__).parent,
                stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                text=True,encoding='utf8',errors='replace',creationflags=subprocess.CREATE_NO_WINDOW)
        except OSError as exc:
            self.status.configure(text=str(exc),fg='#993e27')
            return
        self.running=True
        self.enable()
        self.status.configure(text='试跑中，关闭游戏后可继续调参。',fg=ACCENT)
        self.output_text('等待正文…\n',True)
        lines=queue.Queue(maxsize=256)
        def read():
            last=''
            with child.stdout:
                for line in child.stdout:
                    if line.strip():
                        last=line
                    if line.startswith('#'):
                        lines.put(line if self.db else line.rsplit('  →  ',1)[0].rstrip()+'\n')
                    elif line.startswith('识别停止'):
                        lines.put(line)
            code=child.wait()
            if code and last:
                lines.put(last)
            lines.put(code)
        def poll():
            batch=[]
            for _ in range(128):
                try:
                    line=lines.get_nowait()
                except queue.Empty:
                    break
                if isinstance(line,int):
                    self.running=False
                    self.enable()
                    self.status.configure(text='试跑已结束，可修改参数或保存。' if not line else '启动失败，请检查便携环境。',
                                          fg=ACCENT if not line else '#993e27')
                    break
                batch.append(line)
            if batch:
                self.output_text(''.join(batch))
            if self.running:
                self.win.after(100,poll)
        threading.Thread(target=read,daemon=True).start()
        poll()

    def close(self):
        if self.running:
            self.status.configure(text='请先关闭游戏窗口并等待本轮结束。')
        else:
            self.win.destroy()

    def ask(self):
        self.win.grab_set()
        self.win.wait_window()
        return self.changed
