"""Per-game guest text sources. Only VitaPilot can promote a trial."""
import json
import re
import tempfile
from pathlib import Path

import luna_hook
import luna_registry
from launch_qr import ROOT

REGISTERS = ('R0','R1','R2','R3')
# Vita3K 4558. Luna's first PCSG00611 entry was independently verified at
# four checkpoints. Keep the original segment guard used by Pilot trials.
PRESETS = {('PCSG00611','01.00'): dict(
    schema=1,title='PCSG00611',version='01.00',base=0x81000000,size=2008112,
    sites=[dict(guest_pc='0x810B5DEA',register='R3',codec='cp932',filter='plain')])}


def options(parser, pilot=False):
    parser.add_argument('--luna-site',help='按 Luna 登记 ID 离线试跑，不能和其他入口混用')
    parser.add_argument('--builtin', action='store_true', help='本次忽略已保存入口')
    parser.add_argument('--saved-hook',action='store_true',help='只使用同版本的本机验证记录')
    parser.add_argument('--manual-hook',nargs='?',const='saved',metavar='ID',
                        help='使用启动器保存的手调入口，在线使用前在翻译设置确认原文')
    parser.add_argument('--register',choices=REGISTERS,help='临时指定取词参数，作用于所选规则的全部入口')
    parser.add_argument('--codec',choices=luna_hook.PROFILES,help='候选、验证记录或 Luna R3 预设的编码')
    parser.add_argument('--filter',dest='hook_filter',choices=sorted({f for _,f,_ in luna_hook.TRIAL}),
                        help='解码后的过滤方式，切换编码时默认 plain')
    parser.add_argument('--from-run', help='本机探测目录名，例如 PCSG00829-日期-时间-序号')
    parser.add_argument('--candidate', help='候选编号，例如 1 或 1,10')
    parser.add_argument('--hide-glyphs',action='store_true',help='启用直接取词字幕，优先隐藏游戏字形，识别失败时使用 F8 遮罩')
    parser.add_argument('--auto-layout',action='store_true',help='从绘制字形自动定位与隐字，忽略预设范围，不使用遮罩或专用显示规则')
    parser.add_argument('--hook-overlay', action='store_true', help='直接取词命中后在 F8 区域显示字幕')
    if pilot:
        parser.add_argument('--use-samples',action='store_true',help='用已目视核对的候选样本补充无参考的正文停点')
        parser.add_argument('--save-hook', action='store_true', help='独立复测通过后保存候选')


def validate(args):
    tuning = any(getattr(args,k,None) for k in ('register','codec','hook_filter'))
    saved = getattr(args,'saved_hook',False)
    if getattr(args,'luna_site',None) is not None:
        if (not args.hook or not args.luna_site or saved or tuning or args.builtin or args.hook_alt
                or args.candidate or args.from_run or getattr(args,'manual_hook',None)
                or getattr(args,'mode','offline')!='offline'):
            raise ValueError('Luna 登记入口仅供单独离线试跑，联网前请保存并确认取词')
    if getattr(args,'manual_hook',None) is not None:
        if (not args.hook or not args.manual_hook or saved or tuning or args.builtin or args.hook_alt
                or args.candidate or args.from_run or getattr(args,'blind',False)):
            raise ValueError('--manual-hook 需要 --hook，不能与其他入口或临时参数混用')
    if (saved or tuning) and not args.hook:
        raise ValueError('手调取词需要 --hook')
    if saved and (args.builtin or args.hook_alt or args.candidate):
        raise ValueError('--saved-hook 不能同时指定其他来源')
    if tuning and (getattr(args,'save_hook',False) or getattr(args,'use_samples',False)):
        raise ValueError('手调参数不能用于自动验证保存或引用原候选样本')
    if tuning and getattr(args,'mode','offline')!='offline':
        raise ValueError('临时试跑仅支持离线。请在启动器中保存并确认取词，再使用 --manual-hook')
    if getattr(args,'auto_layout',False):
        if args.inspect or getattr(args,'route_only',False) or getattr(args,'discover',False):
            raise ValueError('--auto-layout 需要直接取词和译文，不能同时仅观察')
        args.hide_glyphs=True
    if getattr(args,'hide_glyphs',False):
        args.hook_overlay=True
    if not args.hook and (args.candidate or args.from_run or args.builtin or args.hook_overlay
                          or getattr(args,'save_hook',False)):
        raise ValueError('候选、回退和字幕参数需要 --hook')
    if bool(args.candidate) != bool(args.from_run) or (args.candidate and (args.builtin or args.hook_alt)):
        raise ValueError('试跑需要同时指定 --from-run 和 --candidate，不能混用内置入口')
    if getattr(args,'use_samples',False) and not (args.candidate and args.check_hooks and args.inspect):
        raise ValueError('--use-samples 需要指定候选、--check-hooks 和 --inspect')
    if getattr(args,'save_hook',False) and not (args.candidate and args.check_hooks and args.inspect):
        raise ValueError('--save-hook 需要 --candidate、--check-hooks 和 --inspect')


def version(sfo):
    raw = luna_hook.version(sfo) or b''
    if not re.fullmatch(rb'[0-9]{2}\.[0-9]{2}', raw):
        raise ValueError('无法读取 APP_VER，未加载取词配置')
    return raw.decode('ascii')


def path(title, ver):
    dest = ROOT/'hooks'/f'{title}-{ver}.json'
    if not re.fullmatch(r'[A-Z]{4}[0-9]{5}',title) or dest.resolve()!=dest:
        raise ValueError('Invalid Hook profile path')
    return dest


def discovery(title, ver, run, blind):
    # Reproduce the ranking from the original stream. An edited HTML/JSON
    # report must never supply a new PC, codec or register to the emulator.
    from discover import analyze
    folder = ROOT/'pilot/runs'/run
    if not re.fullmatch(title+r'-[0-9]{8}-[0-9]{6}-[0-9]{6}',run) or folder.resolve()!=folder:
        raise ValueError('请指定同一游戏的探测目录名')
    result,_ = analyze(folder,blind=blind)
    if result['title']!=title or result['version']!=ver:
        raise ValueError('探测记录与游戏或版本不一致')
    with (folder/'work/samples.tsv').open('rb') as stream:
        _,base,size = stream.readline(100).split()
    return int(base),int(size),result['candidates']


def trial(title, ver, run, numbers, blind=False, reviewed=None):
    if not re.fullmatch(r'[1-9][0-9]{0,5}(,[1-9][0-9]{0,5})?',numbers):
        raise ValueError('请指定一到两个候选编号')
    base,size,rows = discovery(title,ver,run,blind)
    sites = []
    for number in map(int,numbers.split(',')):
        if number>len(rows):
            raise ValueError('候选编号超出范围')
        row = rows[number-1]
        if reviewed is not None:
            # Explicitly selected samples supply references only where the
            # route has none. Never put the raw samples into the saved profile.
            import hashlib
            from universal_match import normalize
            for name,text in row['samples'].items():
                key = normalize(text)
                if key:
                    reviewed.setdefault(name,set()).add(hashlib.sha256(key.encode()).hexdigest())
        sites.append({k:row[k] for k in ('guest_pc','register','codec','filter')})
    return dict(schema=1,title=title,version=ver,base=base,size=size,sites=sites)


def encode(profile,title,ver):
    try:
        base,size,sites = (profile[k] for k in ('base','size','sites'))
        if (profile['schema']!=1 or profile['title']!=title or profile['version']!=ver
                or type(base)!=int or type(size)!=int or not 0x80000000<=base<base+size<=0xc0000000
                or not isinstance(sites,list) or not 1<=len(sites)<=2):
            raise ValueError
        values = [base,size,len(sites)]
        seen = set()
        for row in sites:
            pc = int(row['guest_pc'],16)
            if (pc in seen or pc%2 or not base<=pc<=base+size-4
                    or not re.fullmatch('R[0-3]',row['register'])):
                raise ValueError
            seen.add(pc)
            index = [(c,f) for c,f,_ in luna_hook.TRIAL].index((row['codec'],row['filter']))
            values.extend([pc,int(row['register'][1]),index])
        return ' '.join(map(str,values))
    except (KeyError,TypeError,ValueError):
        raise ValueError('取词配置格式、入口或版本无效，可用 --builtin 忽略') from None


def adjust(profile,args):
    # Copy even the nested site rows. A trial must never mutate the preset.
    sites=[]
    for row in profile['sites']:
        codec=getattr(args,'codec',None) or row['codec']
        default=row['filter'] if codec==row['codec'] else 'plain'
        sites.append(dict(row,register=getattr(args,'register',None) or row['register'],
                          codec=codec,filter=getattr(args,'hook_filter',None) or default))
    return dict(profile,sites=sites)


def resolve(title,sfo,args):
    ver = version(sfo)
    file = path(title,ver)
    args.hook_scope=None
    args.catalog_site=None
    if getattr(args,'luna_site',None):
        args.catalog_site=luna_registry.select(title,ver,args.luna_site)
        print(args.catalog_site.label,flush=True)
        return None
    if getattr(args,'manual_hook',None):
        from hook_panel import saved_launch
        _,manual=saved_launch(ROOT/'auto-layout'/title,title,ver)
        if manual is None or args.manual_hook not in ('saved',manual.key):
            raise ValueError('已保存的手调入口不存在或已变更，请重新打开「Hook 试跑」核对设置')
        if getattr(args,'mode','offline')!='offline' and not manual.confirmed():
            raise ValueError('请先在启动器的翻译设置中确认这组参数取词正确')
        args.hook_scope=manual.key
        args.catalog_site=manual.catalog_site
        args.register=manual.register
        args.hook_alt=manual.alternate
        print('手调取词',manual.description,flush=True)
        return manual.wire
    if args.candidate:
        reviewed = {} if getattr(args,'use_samples',False) else None
        profile = trial(title,ver,args.from_run,args.candidate,getattr(args,'blind',False),reviewed)
        if reviewed is not None:
            args.reviewed = reviewed
        args.trial_profile = profile
        source = '试跑'
    elif not args.builtin and not args.hook_alt and file.is_file():
        profile = json.loads(file.read_text(encoding='utf8'))
        source = '自动加载'
    elif getattr(args,'saved_hook',False):
        raise ValueError('本机验证记录已不存在，请重新选择 Hook 来源')
    elif (title,ver) in PRESETS:
        profile = PRESETS[title,ver]
        source = 'Luna 推荐'
    else:
        luna_hook.check_version(title,sfo)
        if getattr(args,'codec',None) or getattr(args,'hook_filter',None):
            raise ValueError('专用内置规则仅支持切换寄存器，调整编码请先选择探测候选')
        print('使用内置取词规则',getattr(args,'register',None) or '默认寄存器')
        return None
    encode(profile,title,ver)
    profile=adjust(profile,args)
    wire = encode(profile,title,ver)
    print(source, title, ver, *(f"{s['guest_pc']} {s['register']} {s['codec']} {s['filter']}"
                                for s in profile['sites']), flush=True)
    return wire


def save(profile,checks,out):
    events = [json.loads(s) for s in (out/'events.jsonl').read_text(encoding='utf8').splitlines()]
    verified = [e for e in events if e['event']=='verified']
    seqs = [e['seq'] for e in verified]
    channels = {e['channel'] for e in verified}
    expected = {f"trial{i}/{s['codec']}/{s['filter']}" for i,s in enumerate(profile['sites'],1)}
    if (not events or events[0].get('title')!=profile['title'] or events[0].get('version')!=profile['version']
            or events[-1].get('event')!='exit' or events[-1].get('code')!=0
            or not any(e['event']=='done' for e in events)
            or len(set(checks.values()))<3 or [e['name'] for e in verified]!=list(checks)
            or seqs!=sorted(set(seqs)) or channels!=expected):
        raise ValueError('未保存。需要正常退出、至少三条不同参考原文、按顺序全部通过且每个入口都命中')
    title,ver = profile['title'],profile['version']
    encode(profile,title,ver)
    dest = path(title,ver)
    dest.parent.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dest.parent,mode='w',encoding='ascii',delete=False) as tmp:
        json.dump(profile,tmp,indent=2)
        tmp.write('\n')
    Path(tmp.name).replace(dest)
    print('已保存取词配置',dest)
