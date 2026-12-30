"""LunaVita Universal: recognize small GXM glyph draws in an unmodified game."""
import argparse
from dataclasses import dataclass
import os
from pathlib import Path
import struct
import subprocess
import sys
from PIL import Image

import capture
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


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('title',nargs='?')
    mode=p.add_mutually_exclusive_group()
    mode.add_argument('--probe',action='store_true',help='仅采集最新一组绘制')
    mode.add_argument('--inspect',action='store_true',help='高亮候选区域，保留日文')
    p.add_argument('--screen',action='store_true',help='用 F8 遮罩范围读取模拟器画面，仅精确查库')
    p.add_argument('--region',type=int,choices=range(1,10),default=1,help='按字数排序的候选区域编号')
    p.add_argument('--db',type=Path,help='本机预翻译 SQLite')
    p.add_argument('--font',type=Path,help='本机中文字体文件')
    args=p.parse_args()
    if args.screen and args.region!=1:
        p.error('画面模式只有一个区域，请在 F8 中调整范围')
    title=capture.select_title(args.title)
    with portable_lock():
        check_portable(title,EXE)
        check_app(UX/'app'/title,title)
        folder=ROOT/'universal'/title
        if folder.resolve()!=folder:
            raise ValueError('Redirected Universal folder')
        faces=subtitle_controls.font_choices(folder,args.font)
        subtitle_controls.menu(folder,faces,args.font)
        subtitle_controls.cover_menu(folder)
        (folder/'fonts.txt').write_text(''.join(str(f.path)+'\n' for f in faces),encoding='utf8')
        for name in ('frame.bin','reply.txt'):
            (folder/name).unlink(missing_ok=True)
        env=dict(os.environ,LUNAVITA_UNIVERSAL=str(folder),LUNAVITA_MENU=str(folder),
                 LUNAVITA_SUBTITLES=str(folder))
        for key in ('VITA3K_QR_SESSION','LUNAVITA_MPK','LUNAVITA_OCR','LUNAVITA_TRACE'):
            env.pop(key,None)
        env.pop('LUNAVITA_SCREEN',None)
        if args.screen:
            env['LUNAVITA_SCREEN']='1'
        if args.probe:
            return subprocess.call([EXE,'--frontend','sdl','-r',title],cwd=EXE.parent,env=env)
        from universal_match import run
        return run(title,folder,env,args)


if __name__=='__main__':
    sys.exit(main())
