"""Transparent overlay test for PCSG01183, independent of native Chinese repacking."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont
import capture
import font_menu
import text_style
import launch_mpk as mpk
import mages
import subtitle_controls
from launch_qr import ROOT, portable_lock

EXE = ROOT/'bin/Vita3K-Subtitles.exe'
SESSION = ROOT/'subtitles'/mpk.TITLE
SIGNATURE = bytes([1,0,1,1,0,1,0,0,1,1,1,0,0,1,0,1])
FONT_FILES = ('font.gxt','font2.gxt','font1_2.gxt','font2_2.gxt')
# Virtual 960x544 coordinates, measured from the Japanese dialogue box.
BODY_X, BODY_Y = 260, 432
BODY_WIDTH, BODY_PITCH = 552, 36
COLS, CELL = 25, 24
PAD = 4


def empty_cells(system, script):
    """Find unused blank cells in the final row in both full and split atlases."""
    fonts = [system[name].unpack() for name in FONT_FILES]
    for code in range(0x9cc0, 0x9d00):
        if code.to_bytes(2,'big') in script:
            continue
        col = (code % 64)*24
        if all(not any(buf[j:j+24]) for buf in fonts
               for j in (len(buf)-1536*i+col for i in range(1,25))):
            yield code


def marker_masks(assets, codes):
    # The game binds each glyph as a 24x24 texture. Only the first row of
    # each vacant cell carries a tag. No translated glyph is in the game.
    masks = {}
    for name in FONT_FILES:
        buf = bytearray(assets[name].unpack())
        for tag,code in enumerate(codes,1):
            pos = len(buf)-1536*24+24*(code%64)
            if not 0x9cc0 <= code < 0x9d00 or any(buf[pos:pos+24]):
                raise ValueError('Occupied cell')
            buf[pos:pos+24] = SIGNATURE+bytes((tag>>i)&1 for i in range(8))
        masks[name] = buf
    return masks


def caption_lines(text, font, width):
    lines = []
    line = ''
    for ch in text:
        if font.getlength(line+ch) > width:
            if not line:
                raise ValueError('Caption font is too large')
            # Avoid starting a line with closing punctuation.
            split = len(line)
            if ch in '，。？！、：；」』）”' or line[-1] in '「『（“':
                split = max(1, split-1)
            lines.append(line[:split])
            line = line[split:]
        line += ch
    lines.append(line)
    if len(lines)>3 or any(not s or font.getlength(s)>width for s in lines):
        raise ValueError('Subtitle exceeds available space')
    return lines


def render_caption(text, font_path, size, limit, dialogue=False, style=None):
    # Supersampling keeps stems readable at non-integer window scales.
    scale = 2
    font = ImageFont.truetype(str(font_path), size*scale)
    lines = caption_lines(text, font, (limit-2*PAD)*scale)
    pitch = BODY_PITCH if dialogue else size+6
    w = min(limit, 2*PAD+math.ceil(max(font.getlength(s) for s in lines)/scale))
    image = Image.new('RGBA',(w*scale, pitch*len(lines)*scale))
    draw = ImageDraw.Draw(image)
    for i, line in enumerate(lines):
        draw.text((PAD*scale, (pitch*i+pitch//2)*scale),line,anchor='lm',font=font,
                  fill='#ffffff',stroke_width=0 if style else 3,stroke_fill=(11,16,26,230))
    if style:
        image=text_style.compose(image.getchannel('A'),style,scale)
    # The native end-of-line icon follows the number of marker glyphs, not
    # the overlay. Leave a full cell beyond the ink on the last row.
    image.info['cells'] = COLS*(len(lines)-1)+math.ceil(font.getlength(lines[-1])/scale/CELL)+1
    return image


def positions(images, records):
    coords = {}
    page = []
    for i,raw in enumerate(records[:16]):
        if i in images:
            page.append(i)
        if not raw.endswith(b'\x08\xff') and i != 15:
            continue
        # Reserve the complete page up front. Earlier rows stay still as the
        # game reveals the rest of the page.
        total = sum(images[k].height//2+6 for k in page)
        y = (544-total)//2
        for k in page:
            coords[k] = ((960-images[k].width//2)//2, y+BODY_PITCH//2)
            y += images[k].height//2+6
        page = []
    for i in images:
        if i >= 16:
            coords[i] = (BODY_X-PAD, BODY_Y)
    return coords


def prepare(game, folder, db, font_path=None, size=None):
    script = (game/'script.mpk').read_bytes()
    system = (game/'system.mpk').read_bytes()
    if hashlib.sha256(script).hexdigest()!=mages.SCRIPT or hashlib.sha256(system).hexdigest()!=mages.SYSTEM:
        raise ValueError('This subtitle prototype needs the tested PCSG01183 version')
    lookup = capture.translations(db)
    files = mages.archive(script)
    member = files[mages.OPENING]
    _, records = mages.messages(member.unpack())
    assets = mages.archive(system)
    codes = iter(empty_cells(assets, script))
    replacements, captions, encode, images = {}, {}, {}, {}
    folder.mkdir(parents=True, exist_ok=True)
    faces = subtitle_controls.font_choices(folder, font_path)
    current, layout = subtitle_controls.menu(folder, faces, font_path, size)
    label = next(f.label for f in faces if f.key==current)
    def summary(count):
        print('透明字幕',count,'句 ·',label,'·',layout[0],'px · F8 实时调整',flush=True)

    # Position, size and the active face do not affect the master strips.
    signature = hashlib.sha256()
    style=text_style.Style.read(folder) if (folder/'effects.txt').is_file() else None
    signature.update(repr(style).encode())
    for source in (__file__, mages.__file__, subtitle_controls.__file__, text_style.__file__):
        signature.update(Path(source).read_bytes())
    signature.update(json.dumps(lookup,sort_keys=True).encode())
    for f in faces:
        signature.update(str((f.path,f.path.stat().st_size,f.path.stat().st_mtime_ns)).encode())
    stamp = folder/'cache.json'
    if stamp.exists():
        try:
            meta = json.loads(stamp.read_text(encoding='ascii'))
            if meta['key']==signature.hexdigest() and all(
                    (folder/name).resolve().is_relative_to(folder.resolve()) and
                    hashlib.sha256((folder/name).read_bytes()).hexdigest()==digest
                    for name,digest in meta['files'].items()):
                summary(len(meta['captions']))
                return {int(k):v for k,v in meta['captions'].items()}
        except (ValueError, KeyError, TypeError, OSError):
            pass
    if stamp.exists():
        stamp.unlink()
    for j in range(len(faces)):
        (folder/f'face{j}').mkdir(exist_ok=True)
    for i,raw in enumerate(records):
        line = mages.parse(raw)
        if not line or line.source not in lookup:
            continue
        text = lookup[line.source].strip()
        if not text or not text.isprintable():
            continue
        code = next(codes, None)
        if code is None:
            break
        token = chr(code)
        encode[token] = code
        dialogue = i >= 16
        limit = BODY_WIDTH + 2*PAD if dialogue else 782
        # Each face has its own transparent strip. The renderer selects it
        # instantly and scales from the 30px master, without rebuilding MPK.
        variants = [render_caption(text, f.path, 30, limit, dialogue,style) for f in faces]
        images[i] = max(variants, key=lambda im: im.height)
        cells = max(im.info['cells'] for im in variants)
        replacements[i] = token * (cells if dialogue else len(line.source))
        for j, image in enumerate(variants):
            image.save(folder/f'face{j}'/f'{len(captions)+1}.png',compress_level=1)
        captions[code] = i
    if not captions:
        raise ValueError('No translated opening lines. Check the local MPK database.')
    msg = mages.rewrite(member.unpack(), replacements, encode)
    archive = mages.repack(script, files, {mages.OPENING:msg})
    masks = marker_masks(assets, captions)
    (folder/'system.mpk').write_bytes(mages.repack(system, assets, masks))
    (folder/'script.mpk').write_bytes(archive)
    coords = positions(images, records)
    (folder/'subtitles.txt').write_text(''.join(f'{tag} {i} {coords[i][0]} {coords[i][1]}\n'
                                             for tag,i in enumerate(captions.values(),1)),encoding='ascii')
    outputs = ['script.mpk','system.mpk','subtitles.txt'] + [
        f'face{j}/{k+1}.png' for j in range(len(faces)) for k in range(len(captions))]
    stamp.write_text(json.dumps(dict(key=signature.hexdigest(),captions=captions,
                     files={name:hashlib.sha256((folder/name).read_bytes()).hexdigest()
                            for name in outputs})),encoding='ascii')
    summary(len(captions))
    return captions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare',action='store_true')
    parser.add_argument('dropped_font',type=Path,nargs='?',help='Drag a font file onto the launcher')
    parser.add_argument('--font',type=Path)
    parser.add_argument('--size',type=int,choices=range(18,31))
    args = parser.parse_args()
    selected = args.font or args.dropped_font
    font = font_menu.validate_font(selected) if selected else None
    with portable_lock():
        mpk.provision(EXE)
        prepare(mpk.GAME, SESSION, mpk.DB, font, args.size)
        if args.prepare:
            return 0
        env = dict(os.environ,LUNAVITA_MPK=str(SESSION), LUNAVITA_SUBTITLES=str(SESSION), LUNAVITA_MENU=str(SESSION))
        env.update(font_menu.panel_env(mpk.TITLE,'subtitles'))
        for key in ('VITA3K_QR_SESSION','LUNAVITA_TRACE','LUNAVITA_OCR'):
            env.pop(key,None)
        return subprocess.call([EXE,'--frontend','sdl','-r',mpk.TITLE],cwd=EXE.parent,env=env)


if __name__=='__main__':
    try:
        sys.exit(main())
    except (ValueError,OSError,RuntimeError) as error:
        sys.exit(f'Subtitles: {error}')
