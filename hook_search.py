"""Opt-in, local dialogue discovery for the regular Universal build."""
from collections import deque
from datetime import datetime
import json
import os
import re
import subprocess

import hook_profiles
from launch_qr import ROOT, UX, check_app, check_portable, portable_lock


def boundary(path):
    """Ignore any partially flushed record at the end of a live capture."""
    try:
        with path.open('rb') as stream:
            end=stream.seek(0,2)
            start=stream.seek(max(0,end-850))
            tail=stream.read(end-start)
    except FileNotFoundError:
        return 0,False
    pos=tail.rfind(b'\n')+1
    return (start+pos if pos else 0),tail[:pos].endswith(b'\nLIMIT\n')


class Windows:
    """Track bounded time slices or the player's explicit page turns."""
    def __init__(self,folder):
        self.folder=folder
        self.path=folder/'work/samples.tsv'
        self.auto=deque(maxlen=33)
        self.manual=deque(maxlen=33)
        self.limited=False

    def tick(self,mark=False):
        end,self.limited=boundary(self.path)
        if end:
            if not self.auto or self.auto[-1]!=end:
                self.auto.append(end)
            if mark and (not self.manual or self.manual[-1]!=end):
                self.manual.append(end)

    def finish(self,title,ver,code):
        if code:
            raise RuntimeError(f'模拟器异常退出（{code}），本次结果不可用。')
        self.tick()
        if not self.auto:
            raise ValueError('未收到采样文件。请检查游戏能否启动，并使用包含搜索功能的完整预览包。')
        # Two or more explicit stops opt into manual segmentation. Otherwise
        # keep automatic sampling even if the player clicked just once.
        manual=len(self.manual)>=2
        ends=list(self.manual if manual else self.auto)
        route=[]
        events=[dict(event='launch',title=title,version=ver,player=True)]
        if len(ends)>32:
            events.append(dict(event='snapshot',name='before',sample_end=ends.pop(0)))
        for i,end in enumerate(ends,1):
            name=('page' if manual else 'part')+str(i)
            route.append(dict(name=name,dialogue=True))
            events.append(dict(event='snapshot',name=name,sample_end=end))
        events.extend([dict(event='done'),dict(event='exit',code=code)])
        (self.folder/'route.json').write_text(json.dumps(route),encoding='utf8')
        (self.folder/'events.jsonl').write_text(''.join(json.dumps(e)+'\n' for e in events),encoding='utf8')


def environment(work):
    env={k:v for k,v in os.environ.items()
         if not k.startswith('LUNAVITA_') and k!='VITA3K_QR_SESSION'}
    env['LUNAVITA_DISCOVER']=str(work)
    return env


def search(title,ver,mark,progress):
    if not re.fullmatch('[A-Z]{4}[0-9]{5}',title):
        raise ValueError('无效的游戏 ID')
    exe=ROOT/'bin/Vita3K-Universal.exe'
    with portable_lock():
        check_portable(title,exe)
        app=UX/'app'/title
        check_app(app,title)
        if hook_profiles.version((app/'sce_sys/param.sfo').read_bytes())!=ver:
            raise ValueError('游戏版本已变化，请重新打开启动器。')
        folder=ROOT/'pilot/runs'/f'{title}-{datetime.now():%Y%m%d-%H%M%S-%f}'
        if folder.resolve()!=folder:
            raise ValueError('采样目录被重定向，请检查本地设置。')
        work=folder/'work'
        work.mkdir(parents=True)
        windows=Windows(folder)
        with subprocess.Popen([exe,'--frontend','sdl','-r',title],cwd=exe.parent,
                              env=environment(work),stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                              creationflags=subprocess.CREATE_NO_WINDOW) as game:
            while game.poll() is None:
                clicked=mark.wait(.45)
                if clicked:
                    mark.clear()
                windows.tick(clicked)
                progress(min(32,len(windows.auto)),min(32,len(windows.manual)),windows.limited)
        windows.finish(title,ver,game.returncode)
    return folder.name,windows.limited
