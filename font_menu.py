"""Render the in-game LunaVita font chooser using the same FreeType faces as GOF."""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import hashlib
import math
import os
import sys
from tempfile import NamedTemporaryFile
from PIL import Image, ImageDraw, ImageFont

LOCAL = Path(__file__).resolve().parent/'local'
WINDOWS = Path(os.getenv('WINDIR', 'C:/Windows'))/'Fonts'
BUILTINS = (
    ('msyh.ttc', '微软雅黑'), ('simkai.ttf', '楷体'), ('simsun.ttc', '宋体'),
    ('simfang.ttf', '仿宋'), ('simhei.ttf', '黑体'), ('SourceHanSansSC-Bold.otf', '思源黑体 · 粗'),
)
PAGE = 7
LIMIT = 28


def panel_env(title, mode):
    return dict(LUNAVITA_PANEL_PY=str(Path(sys.executable).with_name('pythonw.exe')),
                LUNAVITA_PANEL_APP=str(Path(__file__).with_name('font_panel.py').resolve()),
                LUNAVITA_PANEL_GAME=title, LUNAVITA_PANEL_MODE=mode)


@dataclass(frozen=True)
class Face:
    key: str
    label: str
    path: Path | None


CUSTOM = 'custom'
EXTENSIONS = ('.ttf', '.otf', '.ttc')


def validate_font(value):
    raw = str(value).strip().strip('"')
    if not raw:
        raise ValueError('请先选择字体文件。')
    path = Path(os.path.expandvars(raw)).expanduser()
    if not path.is_absolute() or path.suffix.lower() not in EXTENSIONS:
        raise ValueError('请填写 TTF、OTF 或 TTC 文件的完整路径。')
    if not path.is_file():
        raise ValueError('找不到字体文件，请重新选择。')
    try:
        # Passing a file handle prevents Pillow falling back to a system font
        # with the same basename if the requested file cannot be loaded.
        with path.open('rb') as stream:
            font = ImageFont.truetype(stream, 28)
        if len({bytes(font.getmask(ch)) for ch in '中文春风星空'}) < 5:
            raise ValueError('字体缺少常用中文字形，请换一款。')
    except OSError as exc:
        raise ValueError('无法读取字体，请检查文件格式和权限。') from exc
    return path.resolve()


def custom_path(folder):
    try:
        return (folder/'custom-font.txt').read_text(encoding='utf-8-sig').strip()
    except (OSError, UnicodeError):
        return ''


def write_setting(target, value):
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = NamedTemporaryFile(dir=target.parent, delete=False)
    path = Path(tmp.name)
    try:
        with tmp:
            tmp.write((value+'\n').encode('utf8'))
        path.replace(target)
    finally:
        path.unlink(missing_ok=True)


def save_choice(folder, key, path=''):
    if key == CUSTOM:
        write_setting(folder/'custom-font.txt', str(validate_font(path)))
    elif key not in {item.key for item in catalogue(folder)}:
        raise ValueError('此字体已不可用，请重新选择。')
    write_setting(folder/'choice', key)


def catalogue(folder=None):
    items = [Face('auto', '游戏默认', None)]
    candidates = [(WINDOWS/file, label) for file, label in BUILTINS]
    extra = LOCAL/'fonts'
    if extra.is_dir():
        candidates.extend((p, p.stem) for p in sorted(extra.iterdir())
                          if p.suffix.lower() in EXTENSIONS)
    for path, label in candidates:
        try:
            path = validate_font(path)
        except (OSError, ValueError):
            continue
        key = hashlib.sha256(path.name.casefold().encode('utf8')).hexdigest()[:24]
        if not any(x.key == key for x in items):
            items.append(Face(key, label, path))
        if len(items) == LIMIT:
            break
    if folder is not None and (raw := custom_path(folder)):
        try:
            path = validate_font(raw)
        except (OSError, ValueError):
            return items
        # Reserve a slot even if local/fonts filled the menu. Keep the F8
        # item identity distinct from a system font with the same filename.
        items.insert(1, Face(CUSTOM, '自选 · '+path.stem, path))
    return items[:LIMIT]


def preference(folder, items):
    choice = folder/'choice'
    if choice.is_file():
        key = choice.read_text(encoding='utf8', errors='replace').strip()
        for face in items:
            if face.key == key:
                return face
        if sys.stdout is not None:
            print('已选字体不可用，本次使用默认字库。', flush=True)
    return items[0]


@lru_cache(maxsize=24)
def face(path, size):
    return ImageFont.truetype(str(path), size)


def first_font(names):
    for name in names:
        if (WINDOWS/name).is_file():
            return WINDOWS/name
    raise OSError('请先安装 Windows 简体中文补充字体。需要以下字体之一：'+'、'.join(names))


def ui(size, bold=False):
    return face(first_font(('msyhbd.ttc', 'msyh.ttc', 'simhei.ttf') if bold
                           else ('msyh.ttc', 'simhei.ttf', 'simsun.ttc')), size)


def ellipsis(font, text, width):
    if font.getlength(text) <= width:
        return text
    while text and font.getlength(text + '…') > width:
        text = text[:-1]
    return text + '…'


WHITE = '#f5f7ff'
SOFT = '#a9b5ce'
TEAL = '#81e6d7'
NAVY = '#141e34'


def background():
    # Static drawn lake and stars behind the sample, independent of game assets.
    w, h = 474, 190
    sky = Image.new('RGB', (w, h))
    d = ImageDraw.Draw(sky)
    for y in range(h):
        r = min(1, y / 118)
        d.line((0, y, w, y), fill=(int(35+70*r), int(48+61*r), int(91+67*r)))
    for x, y, radius in [(30,19,1),(62,38,1),(199,23,2),(234,53,1),(272,28,1),(325,52,1),
                         (372,25,1),(416,54,1),(447,16,1),(152,43,1),(122,11,1)]:
        d.ellipse((x-radius,y-radius,x+radius,y+radius),fill='#d7e5f6')
    d.ellipse((350,35,405,90),fill='#fff1cd')
    for j, color in enumerate(('#5b6693','#3c517b','#293958')):
        d.polygon([(0,h)] + [(x, int(87+17*j+14*math.sin((x+80*j)/53)+5*math.sin(x/23+j*3)))
                             for x in range(w+1)] + [(w,h)], fill=color)
    for y in range(136, h):
        d.line((0,y,w,y),fill=(36, 48+(h-y)//3, 79+(h-y)//2))
    for i in range(13):
        x = 378 + 10*math.sin(i*2.5)
        dx = 4 + (13-i)*.9
        d.line((x-dx,140+i*3,x+dx,140+i*3),fill='#7887ac')
    mask = Image.new('L', sky.size)
    ImageDraw.Draw(mask).rounded_rectangle((0,0,w-1,h-1), 16, fill=255)
    sky.putalpha(mask)
    return sky


def menu_image(title, items, active, index, sky):
    panel = Image.new('RGBA', (960,544), (6,10,23,147))
    d = ImageDraw.Draw(panel)
    def label(pos, text, size=18, color=WHITE, bold=False, anchor='lm'):
        d.text(pos, text, font=ui(size,bold), fill=color, anchor=anchor)
    def box(rect, color, r=10, outline=None):
        d.rounded_rectangle(rect, r, fill=color, outline=outline)

    box((76,30,884,514),NAVY,24,'#43506a')
    d.ellipse((107,54,137,84),fill=TEAL)
    d.ellipse((117,49,143,75),fill=NAVY)
    d.polygon([(138,54),(140,61),(146,63),(140,65),(138,71),(136,65),(130,63),(136,61)],fill=WHITE)
    label((158,68),'LunaVita',24,WHITE,True)
    d.line((283,57,283,81),fill='#40506b',width=2)
    label((305,69),'正文与选项字体',19,WHITE,True)
    box((480,48,660,90),'#254655',9,'#529c9e')
    label((570,69),'字体效果与自选',17,TEAL,True,'mm')
    label((794,69),title,16,SOFT,False,'rm')
    for a,b in ((-8,8),(8,-8)):
        d.line((839+a,61,839+b,77), fill=SOFT,width=2)
    d.line((101,103,858,103),fill='#313e57')
    start = index//PAGE*PAGE
    label((111,122),'选择字体',16,SOFT)
    if len(items)>PAGE:
        label((251,122),f'{index//PAGE+1} / {(len(items)+PAGE-1)//PAGE}',14,SOFT,False,'rm')
        for x,delta in ((287,5),(332,-5)):
            d.line([(x+delta,115),(x-delta,122),(x+delta,129)], fill=WHITE,width=2)
    for j, item in enumerate(items[start:start+PAGE]):
        y = 140+j*41
        chosen = index == start+j
        if chosen:
            box((102,y,355,y+38),'#254655',9,'#529c9e')
        d.ellipse((118,y+12,132,y+26),outline=TEAL if chosen else '#7786a5',width=2)
        if chosen:
            d.ellipse((122,y+16,128,y+22),fill=TEAL)
        label((145,y+18),ellipsis(ui(18),item.label,142),18,TEAL if chosen else WHITE)
        if active.key==item.key:
            label((342,y+19),'使用中',14,TEAL,False,'rm')
    d.line((369,122,369,422),fill='#314058')
    item=items[index]
    label((388,122),'对白预览',16,SOFT)
    label((855,122),ellipsis(ui(15),item.label,265),15,TEAL,False,'rm')
    panel.alpha_composite(sky,(384,142))
    box((384,266,857,380),'#0b1428',14,'#445375')
    label((406,286),'千影',16,TEAL,True)
    sample = item.path or first_font(('SourceHanSerifSC-Medium.otf','SourceHanSerifSC-Regular.otf','simsun.ttc','msyh.ttc'))
    for i, string in enumerate(('「今晚的月色真美。','　要不要一起去湖边走走？」')):
        d.text((403,318+34*i), string, font=face(sample,26), fill=WHITE, anchor='lm')
    label((389,405),'保存后，下次启动此游戏时生效。',16,SOFT)
    d.line((101,436,858,436),fill='#314058')
    label((108,470),'↑ ↓  选择     Enter  保存     F8  返回',16,SOFT)
    box((584,448,709,492),'#223049',11,'#43516b')
    label((647,470),'返回游戏',17,WHITE,False,'mm')
    box((721,448,858,492),TEAL,11)
    label((790,470),'保存字体',18,'#0a2a32',True,'mm')
    return panel


def render(folder, title, items, active):
    folder.mkdir(parents=True, exist_ok=True)
    stamps = [(item.key, str(item.path), item.path.stat().st_mtime_ns if item.path else 0) for item in items]
    signature = hashlib.sha256(Path(__file__).read_bytes()+repr((title, active.key, stamps)).encode()).hexdigest()
    stamp = folder/'version'
    outputs = [folder/(str(i)+'.png') for i in range(len(items))]
    if (stamp.exists() and stamp.read_text() == signature and
        all(p.is_file() for p in [*outputs,folder/'items.txt',folder/'saved.png',folder/'failed.png'])):
        return
    sky = background()
    for i, path in enumerate(outputs):
        menu_image(title, items, active, i, sky).save(path, compress_level=2)
    for name, text, color in [('saved','已保存，重启游戏后生效',TEAL),('failed','保存失败，请检查目录权限','#ffada9')]:
        badge = Image.new('RGBA',(461,45),NAVY)
        ImageDraw.Draw(badge).text((10,22),text,font=ui(18,True),fill=color,anchor='lm')
        badge.save(folder/(name+'.png'))
    (folder/'items.txt').write_text(active.key+'\n'+''.join(f.key+'\n' for f in items), encoding='ascii')
    stamp.write_text(signature, encoding='ascii')
