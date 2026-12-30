"""Estimate a bottom dialogue box from two or more original Pilot frames."""
import json
import re
from statistics import median

from PIL import Image, ImageChops, ImageStat

from launch_qr import ROOT
import luna_hook

# RGB and rectangle in guest coordinates. Used only without an earlier run.
PRESETS = {'PCSG00829': (0xe5aa61,184,432,682,110),
           'PCSG00648': (0x5d6471,169,430,747,102),
           'PCSG00459': (0x989898,168,398,752,98),
           'PCSG00696': (0xf6ebf0,224,415,494,100)}


def estimate(frames):
    """Find changing strokes near the lower route anchors, excluding page icons."""
    if len(frames)<2:
        return None
    tops = [round(box[1]*544) for _,box in frames]
    if min(tops)<315 or max(tops)-min(tops)>26:
        return None
    left = max(24,round(median(b[0] for _,b in frames)*960)-18)
    top = min(tops)-4
    if left>390:
        return None
    region = (left,top,870,min(544,top+150))
    images = [im.convert('RGB').resize((960,544)).crop(region) for im,_ in frames]
    mask = Image.new('L',images[0].size)
    for a,b in zip(images,images[1:]):
        diff = ImageChops.difference(a.convert('L'),b.convert('L'))
        mask = ImageChops.lighter(mask,diff.point(lambda x:255 if x>78 else 0))
    bounds = mask.getbbox()
    if not bounds or not .002<ImageStat.Stat(mask).mean[0]/255<.20:
        return None
    x,y,r,b = bounds
    if x>54 or y>32 or b-y<10 or r-x<32:
        return None
    # Preserve the left margin for portraits and the right margin for the cursor.
    x = left+x-7
    y = top+y-6
    right = round(max(box[2] for _,box in frames)*960)
    w = min(922,max(left+r+8,right+8,960-x+76))-x
    h = min(544-y,max(98,top+b+7-y))
    color = ImageStat.Stat(images[0]).median
    return (int.from_bytes(bytes(color),'big'),x,y,w,h)


def previous(title,version):
    # The opening bracket stays fixed between pages. Frame differences
    # miss it and would place the left edge inside the first glyph.
    if (title,version)==('PCSG00921','01.00'):
        return (0x090f20,209,388,598,106),'预设'
    for run in sorted((ROOT/'pilot/runs').glob(title+'-*'),reverse=True):
        if not (run/'route.json').is_file() or run.resolve()!=run:
            continue
        try:
            events = [json.loads(line) for line in (run/'events.jsonl').read_text(encoding='utf8').splitlines()]
            if (not events or events[0].get('version')!=version or events[0].get('title')!=title
                    or events[-1].get('code')!=0 or not any(e['event']=='done' for e in events)):
                continue
            route = json.loads((run/'route.json').read_text(encoding='utf8'))
            frames = []
            for i,step in enumerate(route):
                if not (step.get('dialogue') or step.get('text_sha256')):
                    continue
                box = step.get('box')
                if not box or box[1]<.58 or not re.fullmatch('[a-zA-Z0-9_-]+',step['name']):
                    continue
                with Image.open(run/f"{i:02d}-{step['name']}.png") as im:
                    frames.append((im.convert('RGB'),box))
                if len(frames)==4:
                    break
            layout = estimate(frames)
            if layout:
                return layout,run.name
        except (OSError,ValueError,KeyError,TypeError,IndexError):
            continue
    if version=='01.00' and title in PRESETS:
        return PRESETS[title],'预设'
    return None,None


def initialize(folder,title,version):
    if not luna_hook.needs_cover(folder):
        return
    layout,source = previous(title,version)
    if not layout:
        # The F8 menu can still be used to draw and sample a custom region.
        print('没有可确认的底部对白框，请按 F8 取色并框选正文。')
        return
    rgb,x,y,w,h = layout
    print('字幕范围',source,x,y,w,h,f'#{rgb:06x}')
    luna_hook.initial_cover(folder, layout)
