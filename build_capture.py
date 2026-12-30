"""Optional MSVC incremental build from an existing pr1-own Release object tree."""
import subprocess
import sys
from prepare_emulator import ROOT, DEST, REV, git, main

universal = '--universal' in sys.argv
if universal:
    sys.argv.remove('--universal')
menu = '--menu' in sys.argv
qr_subtitles = '--qr-subtitles' in sys.argv
subtitles = '--subtitles' in sys.argv or qr_subtitles or universal
if qr_subtitles:
    sys.argv.remove('--qr-subtitles')
if '--subtitles' in sys.argv:
    sys.argv.remove('--subtitles')
mpk = '--mpk' in sys.argv
if mpk:
    sys.argv.remove('--mpk')
if menu:
    sys.argv.remove('--menu')
main()
source = ROOT.parent/'Vita3K'
if git(source, 'rev-parse', 'HEAD') != REV:
    raise RuntimeError('The incremental build requires the pinned Vita3K version')
build = source/'build/pr1-own'
out = ROOT/('build/subtitles' if subtitles else 'build/mpk' if mpk else 'build/menu' if menu else 'build/capture')
if qr_subtitles:
    out = ROOT/'build/qr-subtitles'
if universal:
    out = ROOT/'build/universal'
out.mkdir(exist_ok=True)
commands = subprocess.check_output(['ninja', '-f', 'build-Release.ninja', '-t', 'commands', 'Vita3K.exe'],
                                   cwd=build, encoding='utf8').splitlines()
objects = []
paths = ['sdl-frontend/src/session.cpp', 'renderer/src/renderer.cpp', 'io/src/io.cpp'] if menu else [
    'renderer/src/lunavita_ocr.cpp', 'renderer/src/batch.cpp', 'io/src/io.cpp',
    *(f'modules/{m}/{m}.cpp' for m in ('SceLibc', 'SceLibKernel', 'ScePgf'))]
if subtitles:
    paths = ['renderer/src/scene.cpp', 'renderer/src/state_set.cpp', 'renderer/src/renderer.cpp',
             'sdl-frontend/src/session.cpp', 'io/src/io.cpp']
if universal:
    paths.remove('io/src/io.cpp')  # Do not link the virtual translation sessions.
    paths.append('renderer/src/batch.cpp')  # Optional OCR of the game framebuffer.
for path in paths:
    src = DEST/'vita3k'/path
    old = source/'vita3k'/path.replace('lunavita_ocr.cpp', 'batch.cpp')
    cmd = next(c for c in commands if c.endswith(' -c '+str(old)))
    opts = cmd.split('" ', 1)[1].split('/showIncludes')[0].replace('/GL ', '')
    obj = out/(src.stem+'.obj')
    if universal:
        opts += ' /DLUNAVITA_UNIVERSAL'
    rsp = obj.with_suffix('.rsp')
    rsp.write_text(opts+f' /I"{source}/external/miniz" /Fo"{obj}" /c "{src}"', encoding='utf8')
    subprocess.run(['cl.exe', '@'+str(rsp)], cwd=build, check=True)
    objects.append(f'"{obj}"')
if universal:
    picker=out/'picker.obj'
    subprocess.run(['cl.exe','/nologo','/std:c++20','/O2','/MD','/utf-8','/c',
                    '/Fo:'+str(picker),str(ROOT/'emulator/universal_picker.cpp')],cwd=out,check=True)
    objects.append(f'"{picker}"')
lines = (build/'CMakeFiles/impl-Release.ninja').read_text(encoding='utf8').splitlines()
i = next(i for i, line in enumerate(lines) if line.startswith(r'build bin\Release\Vita3K.exe: '))
objects.insert(0, lines[i].split(' ', 3)[-1].split(' |')[0])
libs = next(s for s in lines[i:i+12] if s.startswith('  LINK_LIBRARIES = ')).split(' = ', 1)[1]
rsp = out/'link.rsp'
rsp.write_text(' '.join(objects)+' '+libs, encoding='utf8')
exe = ROOT/'local/bin'/('Vita3K-MPK.exe' if mpk else 'Vita3K-Luna.exe' if menu else 'Vita3K-Capture.exe')
if subtitles:
    exe = ROOT/'local/bin/Vita3K-Subtitles.exe'
if qr_subtitles:
    exe = ROOT/'local/bin/Vita3K-QR-Subtitles.exe'
if universal:
    # Stage both programs outside the live portable installation until link succeeds.
    exe = out/'Vita3K-Universal.exe'
    subprocess.run(['cl.exe','/nologo','/std:c++20','/EHsc','/O2','/utf-8',
                    '/Fo:'+str(out/'ocr.obj'),'/Fe:'+str(exe.parent/'LunaVita-OCR.exe'),
                    str(ROOT/'emulator/universal_ocr.cpp')],cwd=out,check=True)
subprocess.run(['link.exe', '/nologo', '@'+str(rsp), '/out:'+str(exe), '/implib:'+str(out/'capture.lib'),
                '/machine:x64', '/INCREMENTAL:NO', '/subsystem:windows', '/LTCG', '/MANIFEST:EMBED',
                '/MANIFESTINPUT:'+str(DEST/'vita3k/Windows.manifest')], cwd=build, check=True)
if universal:
    from launch_qr import portable_lock
    with portable_lock():
        for binary in (exe, out/'LunaVita-OCR.exe'):
            binary.replace(ROOT/'local/bin'/binary.name)
