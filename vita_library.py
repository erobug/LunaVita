"""Read an existing Vita3K library. Only LunaVita's own configuration is written."""
from dataclasses import dataclass
from contextlib import contextmanager
import json
import msvcrt
import os
from pathlib import Path
import re
import xml.etree.ElementTree as ET

import luna_hook

LOCAL = Path(__file__).resolve().parent/'local'
PACKAGED = (LOCAL.parent/'portable_start.py').is_file()
GAME_ID = re.compile('[A-Z]{4}[0-9]{5}')


@contextmanager
def launch_lock(local):
    with (local/'qr-launch.lock').open('a+b') as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise RuntimeError('请先关闭正在运行的游戏，再切换游戏库或启动其他游戏。') from None
        yield


def default_root():
    return Path(os.environ['APPDATA'])/'Vita3K/Vita3K'


def scalar(path, key):
    """Read only top-level scalar settings emitted by Vita3K, never arbitrary YAML."""
    if not path.is_file():
        return ''
    values = [s.split(':',1)[1].strip() for s in path.read_text(encoding='utf-8-sig').splitlines()
              if s.startswith(key+':')]
    if not values:
        return ''
    if len(values) != 1:
        raise ValueError(f'配置有多个 {key}，请直接选择包含 ux0 的目录。')
    value = values[0]
    if value.startswith('"'):
        value = json.loads(value)
    elif value.startswith("'") and value.endswith("'"):
        value = value[1:-1].replace("''","'")
    if not isinstance(value,str):
        raise ValueError(f'无效的 {key}')
    return value


def locate(folder):
    """Mirror Vita3K 4558 on Windows: portable takes precedence over pref-path."""
    folder = Path(folder).resolve(strict=True)
    if folder.name.lower() == 'ux0':
        folder = folder.parent
    config = folder/'config.yml'
    if (folder/'portable').is_dir() and not (folder/'ux0').is_dir():
        config = folder/'portable/config.yml'
        root = folder/'portable/fs'
    elif (folder/'fs/ux0').is_dir() and not (folder/'ux0').is_dir():
        root = folder/'fs'
    elif (folder/'ux0').is_dir():
        root = folder
        if folder.name.lower() == 'fs' and folder.parent.name.lower() == 'portable':
            config = folder.parent/'config.yml'
    elif config.is_file():
        pref = scalar(config,'pref-path')
        root = Path(pref) if pref else default_root()
        if not root.is_absolute():
            raise ValueError('存储路径不是绝对路径，请直接选择包含 ux0 的目录。')
    else:
        raise ValueError('请选择原版 Vita3K 目录、包含 ux0 的数据目录，或 ux0 文件夹。')
    return root.resolve(), scalar(config,'user-id')


def users(root):
    result = []
    for file in sorted((root/'ux0/user').glob('*/user.xml')):
        uid = file.parent.name
        if not re.fullmatch(r'[0-9]{2,}',uid) or file.resolve()!=file:
            continue
        try:
            user = ET.parse(file).getroot()
        except ET.ParseError:
            continue
        if user.tag=='user' and (user.get('id') or uid)==uid:
            result.append(uid)
    return result


def installed(root):
    games = {}
    for directory in sorted((root/'ux0/app').glob('*')):
        title = directory.name
        if not GAME_ID.fullmatch(title) or not (directory/'eboot.bin').is_file():
            continue
        try:
            with (directory/'sce_sys/param.sfo').open('rb') as stream:
                sfo = stream.read(1024*1024)
        except OSError:
            continue
        if luna_hook.sfo_string(sfo,b'TITLE_ID') != title.encode():
            continue
        name = luna_hook.sfo_string(sfo,b'STITLE') or luna_hook.sfo_string(sfo,b'TITLE') or b'Vita'
        games[title] = ' '.join(name.decode('utf8','replace').split())[:64]
    return games


@dataclass(frozen=True)
class Library:
    root: Path
    user: str

    @property
    def saves(self):
        return self.root/'ux0/user'/self.user/'savedata'

    @property
    def token(self):
        return f'{self.root}|{self.user}'

    def validate(self):
        if not self.root.is_absolute() or self.root.resolve()!=self.root or not (self.root/'ux0/app').is_dir():
            raise ValueError('找不到原版游戏库，请重新选择数据目录。')
        if not (self.root/'vs0').is_dir() or not any((self.root/'vs0').iterdir()):
            raise ValueError('未找到固件，请先用原版 Vita3K 安装固件。')
        if self.user not in users(self.root):
            raise ValueError('未找到所选用户，请先用原版 Vita3K 创建用户。')
        for p in (self.root/'ux0',self.root/'ux0/app',self.saves):
            if p.resolve()!=p:
                raise ValueError(f'存储目录被重定向，请检查 {p}')

    def check(self, local):
        self.validate()
        config = local/'bin/config.yml'
        if (local/'bin/portable').exists():
            raise ValueError('检测到旧版 portable 目录，请把新版解压到空目录，再选择原来的 portable/fs。')
        if (config.resolve()!=config or Path(scalar(config,'pref-path'))!=self.root
                or scalar(config,'user-id')!=self.user):
            raise ValueError('启动器配置与所选游戏库不一致，请运行 Change-Library.cmd。')
        if os.environ.get('LUNAVITA_LIBRARY',self.token)!=self.token:
            raise ValueError('游戏库已切换，请关闭旧窗口并重新启动 LunaVita。')

    def save(self, local):
        """Caller holds the same lock as the game. Never write the source config."""
        import font_menu
        self.validate()
        binary = local/'bin'
        if binary.resolve()!=binary or (binary/'portable').exists() or binary==self.root:
            raise ValueError('请将新版解压到空目录，保留原版 Vita3K 和旧包。')
        config = '\n'.join(['initial-setup: true','check-for-updates-mode: 0','user-auto-connect: true',
                            'pref-path: '+json.dumps(self.root.as_posix(),ensure_ascii=False),
                            'user-id: '+json.dumps(self.user)])
        font_menu.write_setting(binary/'config.yml',config)
        font_menu.write_setting(local/'library.json',json.dumps(
            dict(root=str(self.root),user=self.user),ensure_ascii=False))


def selected(local=LOCAL):
    path = local/'library.json'
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding='utf8'))
        if not isinstance(data['user'],str) or not re.fullmatch(r'[0-9]{2,}',data['user']):
            raise ValueError
        root = Path(data['root'])
        if not root.is_absolute():
            raise ValueError
        return Library(root,data['user'])
    except (KeyError,TypeError,ValueError) as exc:
        raise ValueError('无法读取游戏库设置，请用 Change-Library.cmd 重新选择。') from exc
