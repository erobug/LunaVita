"""Private font list, saved layout and compact F8 controls for subtitle mode."""
from pathlib import Path
from PIL import Image, ImageDraw
import font_menu as fonts

WHITE = '#f4f8ff'
MUTED = '#aebdd3'
MINT = '#8af0d9'
BG = '#111d31'
BUTTON = '#253a54'


def settings(folder, faces, custom=None, size=None):
    keys = [f.key for f in faces]
    saved = (folder/'settings.txt')
    active, values = keys[0], [24,0,0,0,0]
    try:
        # Universal stores the optional cover on a second line.
        fields = saved.read_text(encoding='ascii').partition('\n')[0].split()
        if len(fields)==6:
            values = [int(x) for x in fields[1:]]
            active = fields[0] if fields[0] in keys else keys[0]
    except (OSError, ValueError):
        pass
    if custom:
        active = fonts.CUSTOM
    if active == fonts.CUSTOM:
        try:
            fonts.validate_font(fonts.custom_path(folder))
        except (ValueError, OSError):
            active = keys[0]
    if size is not None:
        values[0] = size
    limits = [(18,30),(-100,60),(-180,30),(-72,72),(-90,140)]
    values = [max(lo,min(hi,v)) for v,(lo,hi) in zip(values,limits)]
    (folder/'items.txt').write_text('\n'.join([active,*keys])+'\n',encoding='ascii')
    (folder/'live.txt').write_text(' '.join(map(str,[len(keys),keys.index(active),*values]))+'\n',encoding='ascii')
    return active,values


def font_choices(folder, custom=None, reserve=False):
    folder.mkdir(exist_ok=True,parents=True)
    if custom:
        fonts.write_setting(folder/'custom-font.txt',str(fonts.validate_font(custom)))
    default = fonts.first_font(('msyhbd.ttc','msyh.ttc','simhei.ttf'))
    faces = [fonts.Face('default','默认 · 微软雅黑粗体' if default.name=='msyhbd.ttc' else '默认',default)]
    for item in fonts.catalogue(folder):
        if item.path and (item.path!=default or item.key==fonts.CUSTOM):
            faces.append(item)
    if reserve:
        if len(faces)>1 and faces[1].key==fonts.CUSTOM:
            faces[1]=fonts.Face(fonts.CUSTOM,'自选字体',faces[1].path)
        else:
            faces.insert(1,fonts.Face(fonts.CUSTOM,'自选字体',default))
    return faces[:8]


def menu_image(face):
    image = Image.new('RGBA',(800,146))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0,0,799,145),18,fill=BG,outline='#50657e')
    def label(x,y,text,size=16,color=WHITE,bold=False,anchor='mm'):
        draw.text((x-80,y-10),text,font=fonts.ui(size,bold),fill=color,anchor=anchor)
    def button(x0,x1,y,text,active=False):
        draw.rounded_rectangle((x0-80,y-27,x1-80,y+7),8,fill=MINT if active else BUTTON)
        label((x0+x1)//2,y,text,16,BG if active else WHITE,True)
    label(102,35,'LunaVita',19,MINT,True,'lm')
    label(214,35,'字幕微调',17,WHITE,True,'lm')
    button(424,613,35,'字体效果与自选')
    button(628,720,35,'取消')
    button(728,860,35,'保存并返回',True)
    for left,right in [(100,354),(374,516),(535,674),(693,855)]:
        button(left,left+38,80,'−')
        button(right-38,right,80,'+')
    label(227,80,fonts.ellipsis(fonts.ui(16),face.label,166),16,WHITE)
    label(431,80,'字号',14,MUTED)
    label(585,80,'X',15,MUTED,True)
    label(744,80,'Y',15,MUTED,True)
    label(102,129,'拖动或方向键移动   ·   滚轮调字号   ·   PgUp / PgDn 换字体   ·   Esc 取消',15,MUTED,False,'lm')
    button(742,860,129,'重置位置')
    return image


def menu(folder, faces, custom=None, size=None):
    current = settings(folder,faces,custom,size)
    for i,face in enumerate(faces):
        menu_image(face).save(folder/f'{i}.png')
    for i,caption in enumerate([*'0123456789+-','角色对白','全屏独白']):
        w = 10 if i<12 else 92
        badge = Image.new('RGBA',(w,24))
        d = ImageDraw.Draw(badge)
        if i>=12:
            d.rounded_rectangle((0,0,w-1,23),7,fill='#23434a')
        d.text((w//2,11),caption,font=fonts.ui(15 if i<12 else 14,True),fill=MINT,anchor='mm')
        badge.save(folder/f'label{i}.png')
    error=Image.new('RGBA',(500,24),BG)
    ImageDraw.Draw(error).text((0,12),'保存失败，请检查本机目录权限',font=fonts.ui(15),fill='#ffb5aa',anchor='lm')
    error.save(folder/'failed.png')
    return current


def cover_menu(folder, linked_only=False):
    """Universal only. Coordinates match FontMenu::cover_input in Vita space."""
    for index in range(6):
        edit,mode=divmod(index,3)
        image=Image.new('RGBA',(800,88))
        draw=ImageDraw.Draw(image)
        draw.rounded_rectangle((0,0,799,87),16,fill=BG,outline='#50657e')
        def label(x,y,text,color=WHITE,size=16,bold=False):
            draw.text((x-80,y-158),text,font=fonts.ui(size,bold),fill=color,anchor='mm')
        def button(left,right,text,active=False):
            draw.rounded_rectangle((left-80,10,right-80,44),8,fill=MINT if active else BUTTON)
            label((left+right)//2,185,text,BG if active else WHITE,16,True)
        label(126,185,'遮罩',MINT,17,True)
        button(160,212,'关',mode==0)
        button(220,304,'随字幕',mode==1)
        button(312,392,'常驻*' if linked_only else '常驻',mode==2)
        button(410,506,'')
        draw.rectangle((340,16,361,37),outline=WHITE)
        label(472,185,'取色',WHITE,16,True)
        button(516,620,'完成调整' if edit else '调整范围',bool(edit))
        button(630,714,'重置')
        label(788,185,'×',MUTED)
        tips=('拖动框内移动  ·  拉边角缩放  ·  框外拖动重画  ·  Tab 隐藏菜单  ·  完成调整后可移动字幕'
              if edit else '随字幕只遮住命中的对白区域  ·  常驻会一直遮挡画面，包括未翻译的原文')
        if linked_only and not edit:
            tips='取色后框选原文，避开头像和翻页符号   ·   * 直接取词字幕中常驻也只在命中时遮挡'
        label(480,222,tips,MUTED,15)
        image.save(folder/f'cover{index}.png')
    for i,text in enumerate(('点击对话框底色取色  ·  Esc 或点击此处取消',
                             '取色失败，请重试  ·  Esc 或点击此处取消'),6):
        image=Image.new('RGBA',(480,44))
        draw=ImageDraw.Draw(image)
        draw.rounded_rectangle((0,0,479,43),12,fill=BG,outline='#50657e')
        draw.text((240,22),text,font=fonts.ui(17,True),fill=MINT if i==6 else '#ffb5aa',anchor='mm')
        image.save(folder/f'cover{i}.png')
    for i in range(4):
        image=Image.new('RGBA',(800,54))
        draw=ImageDraw.Draw(image)
        draw.rounded_rectangle((0,0,799,53),16,fill=BG,outline='#50657e')
        draw.text((60,27),'识别等待',font=fonts.ui(17,True),fill=MINT,anchor='mm')
        draw.rectangle((116,25,436,28),fill='#50657e')
        draw.text((512,27),'ms',font=fonts.ui(16),fill=MUTED,anchor='mm')
        for j,name in enumerate(('极速','均衡','稳定')):
            left=540+82*j
            draw.rounded_rectangle((left,10,left+74,44),8,fill=MINT if i==j else BUTTON)
            draw.text((left+37,27),name,font=fonts.ui(16,True),fill=BG if i==j else WHITE,anchor='mm')
        image.save(folder/f'wait{i}.png')
