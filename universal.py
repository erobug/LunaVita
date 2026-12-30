"""LunaVita Universal: direct text, GXM glyphs or screen OCR in an unmodified game."""
import argparse
from dataclasses import dataclass
import os
from pathlib import Path
import struct
import subprocess
import sys
from PIL import Image

import capture
import luna_hook
import hook_profiles
import live_translation
from launch_qr import ROOT, UX, portable_lock, check_app, check_portable
import subtitle_controls

EXE=ROOT/'bin/Vita3K-Universal.exe'
OCR=ROOT/'bin/LunaVita-OCR.exe'


@dataclass
class Draw:
    slot: int
    w: int
    h: int
    fmt: int
    count: int
    order: int
    vp: int
    fp: int
    block: int
    uniform: tuple
    vertices: tuple
    mask: bytes

    @property
    def pipeline(self):
        return self.w,self.h,self.fmt,self.count,self.vp,self.fp

    def image(self):
        return Image.frombytes('L',(self.w,self.h),self.mask)


def read_frame(data):
    if len(data)<8:
        raise ValueError('Missing frame header')
    seq,count=struct.unpack_from('<II',data)
    if count>256:
        raise ValueError('Invalid draw count')
    draws=[]
    pos=8
    desc=struct.Struct('<8I80f')
    for i in range(count):
        if len(data)-pos<desc.size:
            raise ValueError('Missing draw header')
        head=desc.unpack_from(data,pos)
        w,h=head[:2]
        if not (8<=w<=80 and 8<=h<=80):
            raise ValueError('Invalid glyph extent')
        pos+=desc.size
        draws.append(Draw(i,*head[:8],head[8:72],head[72:],data[pos:pos+w*h]))
        pos+=w*h
    if pos!=len(data):
        raise ValueError('Frame length mismatch')
    return seq,draws


class JapaneseOCR:
    def __init__(self):
        self.process=None

    def recognize(self,image):
        if self.process is None:
            self.process=subprocess.Popen([OCR],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
        child=self.process
        child.stdin.write(struct.pack('<II',*image.size)+image.convert('L').tobytes())
        child.stdin.flush()
        reply=child.stdout.readline(16384)
        if not reply:
            raise RuntimeError('Windows 日语 OCR 不可用，请检查日语 OCR 语言包。')
        return reply.decode('utf8').strip()

    def close(self):
        if self.process:
            try:
                self.process.stdin.close()
            except BrokenPipeError:
                pass
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
            finally:
                self.process.stdout.close()


def database(title):
    conf=ROOT/(title+'.db.txt')
    if not conf.is_file() and title=='PCSG00614':
        conf=ROOT/'alice-db.txt'
    if conf.is_file():
        return Path(conf.read_text(encoding='utf-8-sig').strip())
    path=ROOT/'mpk'/title/'captured.sqlite'
    return path if path.is_file() else None


def prepare(title,exe,folder,args):
    """Initialize one locked portable session, using the specified working directory."""
    if getattr(args,'hook_alt',False) and (title!=luna_hook.KENKA or not args.hook):
        raise ValueError('--hook-alt 仅供 PCSG00829 --hook 测试第二入口')
    check_portable(title,exe)
    check_app(UX/'app'/title,title)
    if args.hook:
        sfo=(UX/'app'/title/'sce_sys/param.sfo').read_bytes()
        trial=hook_profiles.resolve(title,sfo,args)
        args.app_version=hook_profiles.version(sfo)
    if folder.resolve()!=folder:
        raise ValueError('Redirected Universal folder')
    faces=subtitle_controls.font_choices(folder,args.font,reserve=True)
    subtitle_controls.menu(folder,faces,args.font)
    subtitle_controls.cover_menu(folder,linked_only=args.hook_overlay)
    (folder/'fonts.txt').write_text(''.join(str(f.path)+'\n' for f in faces),encoding='utf8')
    for name in ('frame.bin','reply.txt'):
        (folder/name).unlink(missing_ok=True)
    env=dict(os.environ,LUNAVITA_UNIVERSAL=str(folder),LUNAVITA_MENU=str(folder),
             LUNAVITA_SUBTITLES=str(folder))
    panel_mode = 'hook-overlay' if args.hook_overlay else 'universal'
    env.update(subtitle_controls.fonts.panel_env(title,'auto-layout' if args.auto_layout else panel_mode))
    for key in ('VITA3K_QR_SESSION','LUNAVITA_MPK','LUNAVITA_OCR','LUNAVITA_TRACE'):
        env.pop(key,None)
    env.pop('LUNAVITA_SCREEN',None)
    env.pop('LUNAVITA_HOOK',None)
    env.pop('LUNAVITA_DISCOVER',None)
    env.pop('LUNAVITA_OBSERVE',None)
    env.pop('LUNAVITA_HOOK_ALT',None)
    env.pop('LUNAVITA_TRIAL',None)
    env.pop('LUNAVITA_SITE',None)
    env.pop('LUNAVITA_REGISTER',None)
    env.pop('LUNAVITA_HOOK_OVERLAY',None)
    env.pop('LUNAVITA_HIDE_GLYPHS',None)
    env.pop('LUNAVITA_PAIRED_PAGES',None)
    env.pop('LUNAVITA_AUTO_LAYOUT',None)
    if getattr(args,'hook_alt',False):
        env['LUNAVITA_HOOK_ALT']='1'
    if args.hook:
        env['LUNAVITA_HOOK']=title
        if getattr(args,'catalog_site',None):
            env['LUNAVITA_SITE']=str(args.catalog_site.channel)
        elif trial:
            env['LUNAVITA_TRIAL']=trial
        elif args.register:
            env['LUNAVITA_REGISTER']=args.register[1]
    if args.screen:
        env['LUNAVITA_SCREEN']='1'
    return env


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('title',nargs='?')
    mode=p.add_mutually_exclusive_group()
    mode.add_argument('--probe',action='store_true',help='仅采集最新一组绘制')
    mode.add_argument('--inspect',action='store_true',help='高亮候选区域，保留日文')
    source=p.add_mutually_exclusive_group()
    source.add_argument('--screen',action='store_true',help='用 F8 遮罩范围读取模拟器画面，可加 --exact-db 关闭辅助匹配')
    source.add_argument('--hook',action='store_true',help='按游戏规则直接读取整句，不使用 OCR')
    p.add_argument('--region',type=int,choices=range(1,10),default=1,help='按字数排序的候选区域编号')
    p.add_argument('--db',type=Path,help='本机预翻译 SQLite')
    p.add_argument('--hook-alt',action='store_true',help='PCSG00829 直接取词第二入口')
    p.add_argument('--font',type=Path,help='本机中文字体文件')
    p.add_argument('--blind',action='store_true',help='按盲排候选编号试跑')
    hook_profiles.options(p)
    live_translation.options(p)
    args=p.parse_args()
    hook_profiles.validate(args)
    live_translation.Config.from_args(args)
    if args.blind and not args.candidate:
        p.error("--blind 需要 --candidate")
    if (args.screen or args.hook) and args.region!=1:
        p.error('此模式只有一个区域，请在 F8 中调整范围')
    if args.hook and args.probe:
        p.error('直接取词请用 --inspect 观察原文')
    title=capture.select_title(args.title)
    with portable_lock():
        folder=ROOT/('auto-layout' if args.auto_layout else 'universal')/title
        env=prepare(title,EXE,folder,args)
        if args.probe:
            return subprocess.call([EXE,'--frontend','sdl','-r',title],cwd=EXE.parent,env=env)
        from universal_match import run
        return run(title,folder,env,args)


if __name__=='__main__':
    try:
        sys.exit(main())
    except (OSError,ValueError,RuntimeError) as error:
        sys.exit(str(error))
