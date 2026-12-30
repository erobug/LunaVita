"""Build the pinned upstream Release base or the optional v6 comparison."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from prepare_emulator import ROOT, OVERLAY, FILES, snapshot

UPSTREAM = '482b41a791e384e49c85821ba73c93fe9b040382'
V6 = 'efdcfb317b44ff9f5cb85ea8b8967ab5365a6635'
PATCHES = ('ocr','menu','subtitles','uniform','native_style','hook','discover',
           'main_self','registry','glyphs','page')


def base_paths(v6):
    home = ROOT/('build/v6' if v6 else 'build/official')
    return home, home/'src', home/'msvc', home/'patched', V6 if v6 else UPSTREAM


def prepare(v6):
    HOME,SOURCE,BUILD,DEST,REV = base_paths(v6)
    if (SOURCE/'.lunavita-base').read_text(encoding='ascii')!=REV:
        raise RuntimeError('Unexpected base revision')
    if any(p.resolve()!=p for p in (HOME,SOURCE,BUILD,DEST)):
        raise RuntimeError('Refusing redirected build tree')
    HOME.mkdir(exist_ok=True,parents=True)
    # Recreate the modified units from pristine sources on every link.
    paths = {'vita3k/Windows.manifest'}
    for name in PATCHES:
        patch = (OVERLAY/(name+'.patch')).read_text(encoding='utf8')
        paths.update(line[6:] for line in patch.splitlines() if line.startswith('+++ b/'))
    for path in sorted(paths.union(FILES)):
        target = DEST/path
        if target.resolve()!=target or not target.is_relative_to(DEST):
            raise RuntimeError(f'Unexpected path: {target}')
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile((SOURCE if path in paths else OVERLAY)/path,target)
    for name in PATCHES:
        # We compile batch.cpp directly. Do not change the upstream source list.
        prefix = DEST.relative_to(ROOT).as_posix()
        flags = ['-C2'] if name=='discover' else []
        if not v6 and name in ('subtitles','menu','uniform'):
            flags = ['-C1']
        subprocess.run(['git','apply',*flags,'--directory='+prefix,
                        '--exclude='+prefix+'/vita3k/renderer/CMakeLists.txt',
                        OVERLAY/(name+'.patch')],cwd=ROOT,check=True)
    if not v6:
        # Observe the uniform only after the upstream CPU/GPU sync.
        unit = DEST/'vita3k/renderer/src/state_set.cpp'
        code = unit.read_text(encoding='utf8')
        observe = '#ifdef LUNAVITA_UNIVERSAL\n    if (is_vertex) lunavita::observe_uniform(render_context,mem,data,size,block_num);\n#endif\n'
        sync = '    finish_writes_to(renderer, mem, data.address(), data.address() + size);\n'
        if code.count(observe+'\n'+sync)!=1:
            raise RuntimeError('Unexpected uniform read order')
        unit.write_text(code.replace(observe+'\n'+sync,sync+observe+'\n'),encoding='utf8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--v6',action='store_true')
    parser.add_argument('--windows-qt6110',action='store_true',
                        help='Use the local Windows Qt 6.11.0 SDK (upstream c67de0c9d addresses macOS)')
    parser.add_argument('--source',type=Path,default=ROOT.parent/'Vita3K')
    args = parser.parse_args()
    repo = args.source.resolve(strict=True)
    HOME,SOURCE,BUILD,DEST,REV = base_paths(args.v6)
    if any(p.resolve()!=p for p in (HOME,SOURCE,BUILD)):
        raise RuntimeError('Refusing redirected build tree')
    HOME.mkdir(exist_ok=True,parents=True)
    if not SOURCE.exists():
        with tempfile.TemporaryDirectory(dir=HOME) as tmp:
            tree = Path(tmp)/'src'
            snapshot(repo,tree,REV)
            (tree/'.lunavita-base').write_text(REV,encoding='ascii')
            tree.rename(SOURCE)
    if (SOURCE/'.lunavita-base').read_text(encoding='ascii')!=REV:
        raise RuntimeError('Unexpected source revision')
    if not args.v6:
        qt = SOURCE/'cmake/qt6.cmake'
        configured = qt.read_text(encoding='utf8')
        minimum = 'set(VITA3K_QT_MIN_VER 6.11.2)'
        windows = 'set(VITA3K_QT_MIN_VER 6.11.0)'
        if args.windows_qt6110 and os.name!='nt':
            raise RuntimeError('Windows SDK only')
        updated = configured.replace(minimum,windows) if args.windows_qt6110 else configured.replace(windows,minimum)
        if updated!=configured:
            qt.write_text(updated,encoding='utf8')
    cache = ROOT.parent/'Vita3K/build/ci-windows-msvc'
    (BUILD/'external').mkdir(exist_ok=True,parents=True)
    for name in ('ffmpeg.zip','discord_game_sdk.zip'):
        if not (BUILD/'external'/name).exists():
            shutil.copyfile(cache/'external'/name,BUILD/'external'/name)
    toolchain = Path(os.environ['VSINSTALLDIR'])/'VC/vcpkg/scripts/buildsystems/vcpkg.cmake'
    subprocess.run(['cmake','-S',SOURCE,'-B',BUILD,'-G','Ninja Multi-Config',
                    '-DCMAKE_PREFIX_PATH='+os.environ.get('QTDIR','C:/Qt/6.11.0/msvc2022_64'),
                    '-DCMAKE_TOOLCHAIN_FILE='+toolchain.as_posix(),
                    '-DVCPKG_INSTALLED_DIR='+str(cache/'vcpkg_installed'),
                    '-DVCPKG_TARGET_TRIPLET=x64-windows-static-md','-DVCPKG_MANIFEST_INSTALL=OFF',
                    '-DUSE_LTO=NEVER','-DCMAKE_EXPORT_COMPILE_COMMANDS=ON',
                    '-DCMAKE_POLICY_VERSION_MINIMUM=3.5'],check=True)
    subprocess.run(['cmake','--build',BUILD,'--config','Release','--target','vita3k',
                    '--parallel',os.environ.get('CMAKE_BUILD_PARALLEL_LEVEL','10')],check=True)


if __name__=='__main__':
    main()
