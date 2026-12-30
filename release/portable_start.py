"""Entry point for the unpacked Windows build. Run with its private interpreter."""
from pathlib import Path
import os
import subprocess
import sys

APP = Path(__file__).resolve().parent
BIN = APP/'local/bin'
PORTABLE = BIN/'portable'


def check_runtime():
    import sqlite3
    import tkinter
    import PIL
    import font_panel
    import hook_panel
    import universal_match
    import translation_panel
    import qr_subtitles
    import subtitle_mode
    import launch_mpk
    import universal
    from qr_psv_patcher import load_builtin_profiles
    if not sys.flags.isolated or not Path(PIL.__file__).is_relative_to(APP/'python'):
        raise ValueError('请使用压缩包内的 python.exe。')
    if not load_builtin_profiles():
        raise ValueError('缺少 QR 配置文件。')
    font_panel.fonts.ui(12, True)
    font_panel.fonts.ui(12)
    for file in ('Vita3K.exe', 'Vita3K-Universal.exe', 'LunaVita-OCR.exe', 'Vita3K-Luna.exe',
                 'Vita3K-MPK.exe', 'Vita3K-Subtitles.exe', 'Vita3K-QR-Subtitles.exe',
                 'Vita3K-Capture.exe', 'plugins/platforms/qwindows.dll'):
        if not (BIN/file).is_file():
            raise FileNotFoundError(BIN/file)
    print(f'Python {sys.version.split()[0]}  Tk {tkinter.TkVersion}  '
          f'Pillow {PIL.__version__}  SQLite {sqlite3.sqlite_version}  OK', flush=True)


def main(mode):
    for key in ('TCL_LIBRARY','TK_LIBRARY','QT_PLUGIN_PATH','QT_QPA_PLATFORM_PLUGIN_PATH'):
        os.environ.pop(key, None)
    PORTABLE.mkdir(exist_ok=True)
    if PORTABLE.resolve() != PORTABLE:
        raise ValueError('请使用独立的 portable 文件夹。')
    if mode == 'setup':
        subprocess.Popen([BIN/'Vita3K.exe'], cwd=BIN, creationflags=subprocess.CREATE_NO_WINDOW)
        return
    check_runtime()
    if mode == '--check':
        return
    if mode != 'play':
        raise ValueError('Use setup, play or --check')
    from launch_qr import UX, check_storage
    installed = sorted(p.parent.name for p in (UX/'app').glob('*/eboot.bin')
                       if (p.parent/'sce_sys/param.sfo').is_file())
    if not (PORTABLE/'config.yml').is_file() or not installed:
        raise ValueError('请先双击 01-Setup-Vita3K.cmd，完成初始化并安装游戏，再退出模拟器。\n'
                         f'本包读取的游戏目录为 {UX/"app"}')
    # Check only the common storage path here. Per-title validation happens at launch.
    check_storage()
    subprocess.Popen([APP/'python/pythonw.exe','-B','-X','utf8',APP/'font_panel.py',
                      '--portable',installed[0]], cwd=APP)


if __name__ == '__main__':
    try:
        main(sys.argv[1])
    except Exception as exc:
        sys.exit(f'LunaVita  {exc}')
