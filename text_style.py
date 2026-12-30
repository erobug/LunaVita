"""Per-mode font effects. Runtime format mirrored by lunavita_effects.h."""
from dataclasses import dataclass, astuple
import math
from PIL import Image, ImageFilter
import font_menu as fonts


@dataclass(frozen=True)
class Style:
    edge: int = 2
    ink: int = 0x0b101a
    edge_alpha: int = 90
    distance: int = 2
    angle: int = 45
    shade: int = 0
    opacity: int = 0
    radius: int = 5
    light: int = 0x75cbff
    strength: int = 0

    def __post_init__(self):
        limits = (6, 0xffffff, 100, 12, 360, 0xffffff, 100, 12, 0xffffff, 200)
        if any(type(n) is not int or not 0 <= n <= m for n,m in zip(astuple(self), limits)):
            raise ValueError('字体效果参数超出范围')

    @classmethod
    def read(cls, folder, native=False):
        try:
            tag, *values = (folder/'effects.txt').read_text(encoding='ascii').split()
            if tag == 'effects-v1' and len(values) == 10:
                return cls(*map(int, values))
        except (ValueError, OSError):
            pass
        return cls(edge=0) if native else cls()

    def save(self, folder):
        fonts.write_setting(folder/'effects.txt','effects-v1 '+' '.join(map(str,astuple(self))))


def compose(mask, style, scale=1):
    """Composite the glyph coverage in the same order as the live renderer."""
    s = style
    out = Image.new('RGBA', mask.size)
    def layer(rgb, coverage, percent):
        if not percent:
            return
        item = Image.new('RGBA',mask.size, f'#{rgb:06x}')
        item.putalpha(coverage.point(lambda v:min(255, v*percent/100)))
        out.alpha_composite(item)
    stroke = round(s.edge*scale)
    edge = mask.filter(ImageFilter.MaxFilter(2*stroke+1)) if stroke and s.edge_alpha else mask
    if s.distance and s.opacity:
        a = math.radians(s.angle)
        shadow = Image.new('L',mask.size)
        shadow.paste(edge,(round(s.distance*scale*math.cos(a)),round(s.distance*scale*math.sin(a))))
        layer(s.shade,shadow,s.opacity)
    if s.radius and s.strength:
        layer(s.light,edge.filter(ImageFilter.GaussianBlur(s.radius*scale*.55)),s.strength)
    if stroke:
        layer(s.ink,edge,s.edge_alpha)
    layer(0xffffff,mask,100)
    return out


def save_subtitle(folder, key, path, style):
    # Preserve the rest of F8 settings, including the mask and delay lines.
    if key == fonts.CUSTOM:
        fonts.write_setting(folder/'custom-font.txt',str(fonts.validate_font(path)))
    settings = folder/'settings.txt'
    try:
        first, sep, rest = settings.read_text(encoding='ascii').partition('\n')
    except FileNotFoundError:
        first = sep = rest = ''
    numbers = first.split()[1:]
    if len(numbers)!=5:
        numbers = ['24','0','0','0','0']
    fonts.write_setting(settings, ' '.join([key,*numbers])+(sep+rest).rstrip('\n'))
    style.save(folder)
