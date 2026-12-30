"""Assemble the Windows x64 preview strictly from runtime files. See docs/BUILD.md."""
import argparse
import hashlib
import importlib.metadata
from pathlib import Path
import platform
import re
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED

import PIL

ROOT = Path(__file__).resolve().parent
VITA = ROOT.parent/'Vita3K'
BASE = '070ebb2fcf1a4625f557e35760b0e17b8b1a1f7f'
STOCK = VITA/'build/pr1-own/bin/Release'
SHARE = VITA/'build/ci-windows-msvc/vcpkg_installed/x64-windows-static-md/share'
EXES = ('Vita3K-Universal', 'LunaVita-OCR', 'Vita3K-Luna', 'Vita3K-QR-Subtitles',
        'Vita3K-Subtitles', 'Vita3K-MPK', 'Vita3K-Capture')
# icuuc.dll in the deployment tree is a copy of the Windows system component.
DLLS = ('avcodec-61 avformat-61 avutil-59 discord_game_sdk Qt6Core Qt6Gui '
        'Qt6Multimedia Qt6Network Qt6Svg Qt6Widgets swresample-5 swscale-8').split()
RESOURCES = {'icons': '.png .svg', 'data': '.qss .svg', 'plugins': '.dll',
             'shaders-builtin': '.vert .frag .spv .h .comp .hlsl', 'translations': '.qm'}
BIN = 'app/local/bin/'
PY = 'app/python/'
REPO = 'https://github.com/erobug/LunaVita'
NOTICE_FILES = ('LICENSE', 'THIRD_PARTY_NOTICES.md', 'licenses/LGPL-2.1.txt',
                'licenses/LGPL-3.0.txt')


def git(*args, cwd=ROOT):
    return subprocess.check_output(['git', *args], cwd=cwd, encoding='utf8').strip()


def files(folder, extensions, skip=()):
    if not folder.is_dir():
        raise FileNotFoundError(folder)
    for p in sorted(folder.rglob('*')):
        rel = p.relative_to(folder)
        if p.suffix.lower() in extensions.split() and not set(skip).intersection(rel.parts):
            if p.resolve() != p.absolute() or not p.is_file():
                raise ValueError(f'Unexpected file: {p}')
            yield rel.as_posix(), p


def runtime(add, crt):
    home = Path(sys.base_prefix)
    version = f'python{sys.version_info.major}{sys.version_info.minor}'
    for name in ('python.exe', 'pythonw.exe', 'python3.dll', version+'.dll', 'LICENSE.txt'):
        add(PY+name, home/name)
    for rel, p in files(crt, '.dll'):
        add(BIN+rel, p)
        add(PY+rel, p)
    for rel, p in files(home/'DLLs', '.pyd .dll'):
        if 'test' not in rel:
            add(PY+'DLLs/'+rel, p)
    for rel, p in files(home/'tcl', '.zip .tcl .dll .msg .txt', ('demos','nmake')):
        add(PY+'tcl/'+rel, p)
    skip = ('site-packages','test','tests','idlelib','ensurepip','venv','turtledemo','__pycache__')
    for rel, p in files(home/'Lib', '.py', skip):
        add(PY+'Lib/'+rel, p)
    for rel, p in files(Path(PIL.__file__).parent, '.py .pyd .dll'):
        add(PY+'Lib/PIL/'+rel, p)
    pillow = importlib.metadata.distribution('Pillow')
    license_file = next(p for p in pillow.files if p.as_posix().endswith('.dist-info/licenses/LICENSE'))
    add('licenses/Pillow.txt', pillow.locate_file(license_file))
    add(PY+version+'._pth', '.\nDLLs\nLib\n..\n../translator\n')


def project_notices(add):
    if (ROOT/'LICENSE').read_bytes() != (ROOT/'emulator/GPL-3.0.txt').read_bytes():
        raise ValueError('The two copies of GPLv3 differ')
    for name in NOTICE_FILES:
        add(name, ROOT/name)
    add('licenses/LunaTranslator.txt', ROOT/'emulator/LUNA-NOTICE.txt')
    add('licenses/GPL-3.0.txt', ROOT/'emulator/GPL-3.0.txt')
    add('licenses/QR-NOTICE.md', ROOT/'translator/NOTICE.md')


def vita_notices(add, base):
    """Read notices from the pinned source exports, never from the game library."""
    from build_base import base_paths
    trees = [('pr1-own', ROOT/'build/Vita3K', BASE)]
    if base != 'pr1-own':
        _, src, _, _, rev = base_paths(base == 'v6')
        trees.append((base, src, rev))
    for flavor, tree, rev in trees:
        if tree.resolve() != tree or (tree/'.lunavita-base').read_text('ascii') != rev:
            raise ValueError(f'Unexpected Vita3K export: {tree}')
        external = tree/'external'
        prefix = f'licenses/Vita3K/{flavor}/'
        for p in sorted(external.rglob('*')):
            if not re.fullmatch(r'(?:LICENSE(?:_LLVM|_1_0)?|LICENCE|COPYING|COPYRIGHT|NOTICE|AUTHORS)'
                                r'(?:\.(?:txt|md|rst))?', p.name, re.I):
                continue
            if p.is_file():
                if p.resolve() != p or p.stat().st_size > 1024**2:
                    raise ValueError(f'Unexpected dependency notice: {p}')
                add(prefix+p.relative_to(external).as_posix(), p)
        # These dependencies keep their license in a source header.
        for rel, lines, ending in [('cli11/CLI11.hpp', 32, 'SUCH DAMAGE.'),
                                   ('GPUOpen/ffx_a.h', 40, 'THE SOFTWARE.'),
                                   ('GPUOpen/ffx_fsr1.h', 29, 'THE SOFTWARE.'),
                                   ('glad/include/KHR/khrplatform.h', 25, '*/'),
                                   ('dlmalloc/dlmalloc.h', 15, '*/')]:
            p = external/rel
            if p.resolve() != p:
                raise ValueError(f'Redirected header: {p}')
            notice = '\n'.join(p.read_text('utf8').splitlines()[:lines])
            if not notice.endswith(ending):
                raise ValueError(f'Review updated license header: {p}')
            add(prefix+rel+'.txt', notice+'\n')


def emulator(add, base='pr1-own'):
    home = ROOT/'build'/base
    stock = STOCK if base=='pr1-own' else home/'msvc/bin/Release'
    for name in ('COPYING.txt', *(d+'.dll' for d in DLLS)):
        add(BIN+name, stock/name)
    for directory, extensions in RESOURCES.items():
        for rel, p in files(stock/directory, extensions):
            add(BIN+directory+'/'+rel, p)
    for exe in EXES:
        folder = ROOT/'local/bin'
        if base!='pr1-own' and exe in ('Vita3K-Universal','LunaVita-OCR'):
            folder = home/'universal'
        add(BIN+exe+'.exe', folder/(exe+'.exe'))
    add(BIN+'qt.conf', '[Paths]\nPlugins = plugins\n')
    copyrights = sorted(SHARE.glob('*/copyright'))
    if not copyrights:
        raise FileNotFoundError(SHARE)
    for p in copyrights:
        add('licenses/vcpkg/'+p.parent.name+'.txt', p)
    vita_notices(add, base)


def scripts(add, revision, base='pr1-own'):
    universal_base = f'https://github.com/erobug/Vita3K/tree/{BASE}'
    if base!='pr1-own':
        from build_base import base_paths
        _,src,_,_,rev = base_paths(base=='v6')
        if (src/'.lunavita-base').read_text(encoding='ascii')!=rev:
            raise RuntimeError('Unexpected Universal revision')
        owner = 'erobug' if base=='v6' else 'Vita3K'
        universal_base = f'https://github.com/{owner}/Vita3K/tree/{rev}'
    table='emulator/vita3k/cpu/src/lunavita_sites.inc'
    add('app/'+table,ROOT/table)
    project_notices(add)
    for rel in git('ls-files','*.cmd','*.py','translator/profiles/*.json').splitlines():
        p = ROOT/rel
        if p.name.startswith(('test_', 'pilot_', 'Run-Pilot','tools_import_')) or rel in (
                'build_capture.py','build_base.py','prepare_emulator.py','Build-Replay.cmd','Run-LunaVita.cmd'):
            continue
        if rel.startswith('release/'):
            continue
        if p.suffix == '.cmd':
            cmd = p.read_text(encoding='utf8').replace('python -B', r'"%~dp0python\python.exe" -B')
            cmd = cmd.replace('pythonw.exe -B', r'"%~dp0python\pythonw.exe" -B')
            add('app/'+rel, cmd)
        elif p.parent == ROOT or rel.startswith('translator/'):
            add('app/'+rel, p)
    for name in ('Change-Library.cmd','LunaVita.cmd','README.txt','portable_start.py'):
        p = ROOT/'release'/name
        content = p.read_text(encoding='utf8')
        if name=='README.txt' and base!='pr1-own':
            edition = '官方上游 482b41a79' if base=='official' else 'v6 兼容版 efdcfb317'
            content = (f'Universal 预发布 · {edition}\n'
                       'PCSG00921 本篇请使用 v6 包，选择 Hook 试跑 → 下天の華 本篇 → Hook 纯色遮罩。\n'
                       '本地实测与已知限制见 UPSTREAM.md。请先备份存档。\n\n'+content)
        add(('app/' if name.endswith('.py') else '')+name,content)
    guide = (ROOT/'docs/GUIDE.md').read_text(encoding='utf8')
    def link(match):
        from urllib.parse import urljoin
        return ']('+urljoin(f'{REPO}/blob/{revision}/docs/', match[1])+')'
    add('GUIDE.md', re.sub(r'\]\((?!#)([^()\s]+)\)', link, guide))
    if base!='pr1-own':
        notes = (ROOT/'docs/UPSTREAM.md').read_text(encoding='utf8')
        add('UPSTREAM.md', re.sub(r'\]\((?!#)([^()\s]+)\)', link, notes))
    add('licenses/SOURCES.txt', f"""LunaVita preview for Windows x64
LunaVita: GPL-3.0-only unless otherwise stated. See LICENSE and THIRD_PARTY_NOTICES.md.
Source and build instructions: {REPO}/tree/{revision}
{REPO}/blob/{revision}/docs/BUILD.md
{REPO}/blob/{revision}/docs/UPSTREAM.md
Upstream Vita3K sources: GPL-2.0-or-later, see app/local/bin/COPYING.txt.
Vita3K-Universal.exe including the Luna registry: GPL-3.0-only, see LICENSE.
LunaTranslator adaptations: licenses/LunaTranslator.txt and licenses/GPL-3.0.txt
Universal Vita3K base: {universal_base}
Legacy modes: https://github.com/erobug/Vita3K/tree/{BASE}
Changes: {REPO}/tree/{revision}/emulator
CPython {platform.python_version()} (including Tcl/Tk): app/python/LICENSE.txt
Pillow {PIL.__version__}: licenses/Pillow.txt
Build dependency notices: licenses/Vita3K/ and licenses/vcpkg/
Qt 6.11.0 shared libraries: licenses/LGPL-3.0.txt and LICENSE
Qt source: https://download.qt.io/archive/qt/6.11/6.11.0/submodules/
Qt licensing: https://www.qt.io/licensing/open-source-lgpl-obligations
FFmpeg 7.1.3 shared libraries: licenses/LGPL-2.1.txt
FFmpeg source: https://github.com/FFmpeg/FFmpeg/tree/n7.1.3
Microsoft Visual C++ x64 Redistributable: https://aka.ms/vs/17/release/vc_redist.x64.exe
Discord Game SDK: https://discord.com/developers/docs/game-sdk/sdk-starter-guide
""")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--crt', type=Path, required=True, help='x64 Microsoft.VC*.CRT directory')
    parser.add_argument('--version', default='0.1.0-preview.7')
    parser.add_argument('--universal-base',choices=('official','v6','pr1-own'),default='official')
    args = parser.parse_args()
    if sys.platform != 'win32' or platform.machine() != 'AMD64' or sys.maxsize < 2**32:
        parser.error('Requires x64 Windows Python')
    if not re.fullmatch('[0-9][a-zA-Z0-9.-]*', args.version):
        parser.error('Invalid version')
    if not (args.crt/'msvcp140.dll').is_file() or 'x64' not in args.crt.parts:
        parser.error('Select the x64 Microsoft.VC*.CRT directory')
    if git('rev-parse','HEAD',cwd=VITA) != BASE:
        parser.error('Unexpected Vita3K revision')
    revision = git('rev-parse','HEAD')
    suffix = '' if args.universal_base=='pr1-own' else '-'+args.universal_base
    target = ROOT/'build/release'/f'LunaVita-{args.version}{suffix}-windows-x64.zip'
    target.parent.mkdir(parents=True,exist_ok=True)
    temp = target.with_suffix('.zip.part')
    seen = set()
    with ZipFile(temp,'w',ZIP_DEFLATED,compresslevel=6) as z:
        def add(name, source):
            if name.lower() in seen or '..' in Path(name).parts or Path(name).is_absolute():
                raise ValueError(name)
            seen.add(name.lower())
            dest = 'LunaVita/'+name
            if isinstance(source,Path):
                z.write(source,dest)
            else:
                encoding = 'utf-8-sig' if name == 'README.txt' else 'utf8'
                z.writestr(dest,source.replace('\n','\r\n').encode(encoding))
        scripts(add,revision,args.universal_base)
        runtime(add,args.crt)
        emulator(add,args.universal_base)
    with ZipFile(temp) as z:
        missing = [name for name in NOTICE_FILES if 'LunaVita/'+name not in z.namelist()]
        if missing:
            raise ValueError(f'Missing license materials: {missing}')
        if bad := z.testzip():
            raise ValueError(bad)
    temp.replace(target)
    with target.open('rb') as stream:
        digest = hashlib.file_digest(stream,'sha256').hexdigest()
    target.with_suffix('.zip.sha256').write_text(f'{digest}  {target.name}\n',encoding='ascii')
    print(target, len(seen), target.stat().st_size, digest)


if __name__ == '__main__':
    main()
