"""Create an isolated, disposable Vita3K source tree for LunaVita builds."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent
REV = '070ebb2fcf1a4625f557e35760b0e17b8b1a1f7f'
DEST = ROOT/'build/Vita3K'
OVERLAY = ROOT/'emulator'
FILES = ('vita3k/cpu/src/lunavita_hook.h',
         'vita3k/cpu/src/lunavita_discover.h',
         'vita3k/cpu/src/lunavita_registry.h', 'vita3k/cpu/src/lunavita_sites.inc',
         'vita3k/overlay/include/overlay/lunavita_panel.h', 'vita3k/sdl-frontend/src/lunavita_menu.h',
         'vita3k/overlay/include/overlay/lunavita_caption_options.h',
         'vita3k/overlay/include/overlay/lunavita_cover.h',
         'vita3k/renderer/src/lunavita_subtitles.h',
         'vita3k/renderer/src/lunavita_effects.h',
         'vita3k/renderer/src/lunavita_native.h',
         'vita3k/renderer/src/lunavita_universal.h',
         'vita3k/renderer/src/lunavita_draws.h',
         'vita3k/renderer/src/lunavita_glyphs.h',
         'vita3k/renderer/src/lunavita_page.h',
         'vita3k/renderer/src/lunavita_auto.h',
         'vita3k/renderer/src/lunavita_qr_marker.h',
         'vita3k/renderer/src/lunavita_qr_lines.h',
         'vita3k/renderer/src/lunavita_qr_canvas.h',
         'vita3k/renderer/src/lunavita_ocr.h', 'vita3k/renderer/src/lunavita_ocr.cpp',
         'vita3k/modules/lunavita_capture.h', 'vita3k/io/CMakeLists.txt', 'vita3k/io/src/io.cpp',
         'vita3k/io/src/qr_session.h', 'vita3k/io/tests/qr_replay.cpp')


def git(repo, *args):
    return subprocess.check_output(['git', '-C', repo, *args], encoding='utf8').strip()


def snapshot(repo, dest, revision):
    # Export only pinned Git objects, including recursively initialized dependencies.
    with tempfile.TemporaryFile() as archive:
        subprocess.run(['git', '-C', repo, 'archive', '--format=zip', '-0', revision],
                       stdout=archive, check=True)
        with zipfile.ZipFile(archive) as z:
            z.extractall(dest)
    for line in git(repo, 'ls-tree', '-r', revision).splitlines():
        if line.startswith('160000 commit '):
            info, path = line.split('\t')
            # Vita3K disables cubeb tests, Rust backends and sanitizers.
            if repo.name == 'cubeb' and path in ('cmake/sanitizers-cmake', 'googletest',
                                                'src/cubeb-coreaudio-rs', 'src/cubeb-pulse-rs'):
                continue
            if not (repo/path/'.git').exists():
                raise RuntimeError(f'Need initialized submodule: {repo/path}')
            snapshot(repo/path, dest/path, info.split()[2])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', nargs='?', type=Path, default=ROOT.parent/'Vita3K')
    args = parser.parse_args()
    if DEST.resolve() != DEST or DEST.parent.resolve() != DEST.parent:
        raise RuntimeError('Refusing redirected build directory')
    if not DEST.exists():
        DEST.parent.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=DEST.parent) as tmp:
            tree = Path(tmp)/'Vita3K'
            snapshot(args.source.resolve(strict=True), tree, REV)
            (tree/'.lunavita-base').write_text(REV, encoding='ascii')
            tree.rename(DEST)
    if (DEST/'.lunavita-base').read_text(encoding='ascii') != REV:
        raise RuntimeError('Unexpected build tree')
    for name in FILES:
        target = DEST/name
        if target.resolve() != target:
            raise RuntimeError(f'Redirected build path: {target}')
        target.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(OVERLAY/name, target)
    for module in ('ScePgf', 'SceLibKernel', 'SceLibc'):
        target = DEST/'vita3k/modules'/module/(module+'.cpp')
        if target.resolve() != target:
            raise RuntimeError(f'Redirected module: {target}')
    for name in ('capture', 'ocr', 'menu', 'subtitles', 'uniform', 'native_style', 'hook', 'discover', 'main_self', 'registry', 'glyphs', 'page'):
        patch = ['git', 'apply', '--directory=build/Vita3K', 'emulator/'+name+'.patch']
        # registry extends the body introduced by hook. On a repeated build
        # the original hook hunk no longer matches in reverse.
        followup = {'hook':'registry', 'discover':'main_self'}.get(name)
        if followup and not subprocess.run(patch[:-1]+[f'emulator/{followup}.patch','--reverse','--check'],
                                              cwd=ROOT,stderr=subprocess.DEVNULL).returncode:
            continue
        if subprocess.run(patch + ['--reverse', '--check'], cwd=ROOT, stderr=subprocess.DEVNULL).returncode:
            subprocess.run(patch, cwd=ROOT, check=True)
    print('Ready:', DEST)


if __name__ == '__main__':
    main()
