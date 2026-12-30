# LunaVita

LunaVita 是面向 Windows 的独立 Vita3K 翻译工具。可让游戏原生绘制中文，或将中文字幕叠加到游戏画面。默认使用本机 SQLite 译文库，游戏运行时不联网请求翻译。

## 从源码开始

仓库仅含源码、配置、测试和文档。请自行准备 Vita3K 运行环境、游戏、许可、字体和译文库。首次使用请先看[编译与验证](#编译与验证)。下表列出各模式的构建参数，均在 x64 开发者命令行运行 `python -B build_capture.py` 并附上对应参数。

| 模式 | 构建参数 | 使用说明 |
|---|---|---|
| Universal 实验 | `--universal` | [从 GXM 字形识别日文，查库后覆盖正文](docs/UNIVERSAL.md) |
| QuinRose 透明字幕 | `--qr-subtitles` | [全库索引，按场景加载，F8 实时调节](docs/QR-SUBTITLES.md) |
| QuinRose 原生回填 | `--menu` | [生成独立会话，游戏负责排版](translator/docs/RUNTIME.md) |
| MAGES 开场字幕 | `--subtitles` | [PCSG01183 透明字幕实验](docs/SUBTITLES.md) |
| MAGES 原生回填 | `--mpk` | [PCSG01183 本地样例](docs/MPK.md) |
| 取词与 OCR | 无参数 | [本机取词与日语 OCR](docs/CAPTURE.md) |

启动脚本使用 `local/bin/portable`，其中 `config.yml` 的 `pref-path` 需要指向该目录下 `fs` 的绝对路径。请先用便携版 Vita3K 安装并验证日版游戏。以 Alice 为例，可将 SQLite 的绝对路径写入 `local/alice-db.txt`，然后运行 `.\Run-Subtitles-Alice.cmd --prepare` 检查字幕准备流程。其他 QR 字幕入口读取 `local/<游戏ID>.db.txt` 或命令行 `--db`。

## 独立字体窗口

双击 [Run-LunaVita.cmd](Run-LunaVita.cmd)，在单独的窗口中选择游戏。可以在游戏运行期间打开此窗口，单独保存下次启动的设置。打开窗口本身不会暂停游戏。

1. 选择「本机预设」，或在「自选字体」中点「浏览…」选择文件。也可粘贴完整路径，例如 `C:\Windows\Fonts\Deng.ttf`。下方的对白预览会随选择更新。
2. 单击「保存设置」或「保存并启动游戏」。每款游戏有一个独立的自选位，保存另一条自选路径会替换它。切回预设后仍保留上次保存的自选路径。
3. 如果游戏已在运行，先保存游戏进度，再关掉游戏重新启动。独立窗口、原有的六个启动脚本和 F8 菜单共用选择，以最后一次保存为准。新指定的自选字体会在下次启动时加入 F8 列表。

自选位支持有中文字形的 TTF、OTF 和 TTC 文件，TTC 使用第一个字面。无需安装或复制到项目目录。文件移动或失效时，启动器会回退到游戏默认，重新指定有效路径即可。预览只用于对比字形，实际字号和排版由游戏决定。

字体路径保存在本机的 `local/menu/<游戏 ID>/custom-font.txt`，程序不会复制字体源文件。游戏字库、菜单预览图和设置放在 Git 忽略的 `local/` 下。分享项目时仅分发源码，不要附上 `local/`、`build/` 或字体文件。生成和分发字库时仍须遵守相应字体许可。

## 新游戏与通用取词

- [Universal](Run-Universal.cmd) 直接启动便携环境中的游戏，按渲染坐标重组字形，匹配后显示透明字幕。未知游戏可先用[观察模式](Run-Universal-Inspect.cmd)高亮候选区域。支持范围和实测限制见 [Universal 说明](docs/UNIVERSAL.md)。
- 若独立字形无法捕获，试用 [Universal 画面识别](Run-Universal-Screen.cmd)。按 F8 选择「随字幕」，取色并框住正文。两种模式都可以按游戏调整识别等待时间。
- [QuinRose 透明字幕](docs/QR-SUBTITLES.md) 会索引全剧本，按场景加载译文。可启动 [Alice](Run-Subtitles-Alice.cmd) 和 [源氏恋絵巻](Run-Subtitles-Genji.cmd)，按 F8 实时调节字体、字号和位置。[Crimson Empire](Run-Subtitles-CrimsonEmpire.cmd) 和 [12ji](Run-Subtitles-12ji.cmd) 已通过离线验证。
- [透明字幕实验](docs/SUBTITLES.md) 使用独立的 [PCSG01183 字幕启动器](Run-Subtitles-MemoriesOff.cmd)。进入已翻译的开场对白后按 F8，可以实时移动字幕、更换字体和调整字号。
- [PCSG01183 跨引擎实测](docs/MPK.md) 使用 MAGES 的 MPK 脚本和字库。双击 [Run-MPK-MemoriesOff.cmd](Run-MPK-MemoriesOff.cmd) 可查看本机自建 SQLite 的开场中文样例。
- 把日版游戏或 DATA 文件夹拖到 [Probe-QR.cmd](Probe-QR.cmd)，不需要游戏 ID 或译文库，即可检测 QuinRose 格式并回放变长测试文本。
- [Run-OCR.cmd](Run-OCR.cmd) 从便携游戏中选择一款，使用 Windows 本地日语 OCR 和离线译文库。译文显示在启动窗口里。仅观察系统字符串及字形调用可用 [Run-Capture.cmd](Run-Capture.cmd)。
- [测试方法及实机结果](docs/CAPTURE.md) 包含支持范围、原始取词记录与隐私说明。需要原生游戏内中文时，请使用下方 QR 入口。

## 原生回填测试记录

下表是开发环境的实测数据。后四个快捷入口依赖本机已有的日版备份和固定会话快照。新环境可按[运行手册](translator/docs/RUNTIME.md)用自己的数据库生成会话。六个入口共用便携环境，启动器会阻止重复运行。

| 入口 | 游戏 ID | 首次额外空间 | 正文匹配 | 变更场景 |
|---|---|---:|---:|---:|
| [Alice](Run-QR-Alice.cmd) | PCSG00614 | 已准备 | 88,809 / 88,824 | 647 |
| [源氏恋絵巻](Run-QR-Genji.cmd) | PCSG00619 | 已准备 | 36,480 / 36,502 | 120 |
| [Crimson Empire](Run-QR-CrimsonEmpire.cmd) | PCSG00481 | 1.95 GB | 55,533 / 55,564 | 212 |
| [Peter Pan](Run-QR-PeterPan.cmd) | PCSG00526 | 3.10 GB | 49,470 / 49,492 | 236 |
| [十二点的钟与灰姑娘](Run-QR-12ji.cmd) | PCSG00561 | 3.31 GB | 67,942 / 70,233 | 302 |
| [魔法使与主人](Run-QR-MahouTsukai.cmd) | PCSG00580 | 1.97 GB | 53,501 / 53,540 | 165 |

Alice 和源氏恋絵巻启动时检查本机 SQLite，库有变化时重建会话。源氏恋絵巻使用日版副本、Flamecho 译文和自动推断，详见[第六款游戏实测](docs/GENJI.md)。其他四款使用已验证的译文快照，首次启动会从本机日常安装复制该游戏及对应许可，用本地日版备份替代 KS、GOF、CSV 的六个文件。只写入便携测试环境，不导入日常存档。已存在的测试副本若校验不符，启动器会停下并报告文件名。

12ji 正文匹配率约 96.74%，当前库没有选项译文。图片菜单、图片字幕和系统 CSV 保留日文。六款共 1,682 个变更场景完成了离线回放。Alice 和源氏恋絵巻已在模拟器中检查开场画面。

在 PowerShell 中可以只检查或只准备，不打开模拟器。

~~~powershell
.\Run-QR-PeterPan.cmd --check
.\Run-QR-PeterPan.cmd --prepare
~~~

## 游戏内选择字体

六个 `Run-QR-*.cmd` 入口共用独立的 `local/bin/Vita3K-Luna.exe`。游戏窗口标题显示「F8 LunaVita」时，在游戏运行中按 **F8** 暂停并打开字体菜单。若已打开模拟器的 Resume / 退出菜单，先恢复游戏。

1. 用鼠标、滚轮或 ↑ ↓ 选择字体，看右侧的示例对白。← → 翻页，Home 选回游戏默认。
2. 单击「保存字体」或按 Enter。看到保存成功提示后，点「返回游戏」或按 F8 / Esc，继续当前游戏。
3. 先在游戏内保存进度，再关闭并重新运行同一入口。首次生成一种字体的字库约需 1–2 分钟，以后可复用缓存。「使用中」标记对应本次启动实际加载的字体。

字体选择按游戏保存在 `local/menu/<游戏 ID>/choice`。选择只影响使用 QR 字库绘制的正文、选项和姓名，不会改变图片文字、模拟器界面或 OCR。菜单也兼容已有的 `local/fonts/` 字体目录，含默认项与自选位最多显示 28 项。

## 项目结构

- [translator](translator/docs/RUNTIME.md) 包含独立的预翻译处理、游戏配置、会话编译和 Luna 接口。基于 QuinRose_PSV_Pretrans_Patcher 的 148d3e76 版本，保留了[原项目声明](translator/NOTICE.md)。
- [emulator](emulator/vita3k/io/src/qr_session.h) 保存基于 Vita3K 的 070ebb2fc 版本修改的 I/O 文件和离线回放器，遵循[原项目许可](emulator/COPYING.txt)。
- [launch_qr.py](launch_qr.py) 是本机 Windows 启动器。使用 Python 3.10 或更新版本和 Pillow。启动器只对子进程设置 `VITA3K_QR_SESSION` 和 `LUNAVITA_MENU`。Alice 数据库路径来自 `local/alice-db.txt`，可用环境变量 `LUNAVITA_ALICE_DB` 覆盖。
- `local/` 存放本机测试程序、日版资源、会话、许可、固件、存档、历史测试和备份。不要上传或分发本目录。
- `build/` 存放生成的独立编译树和构建产物。它与 `local/` 均由 Git 忽略。
- [早期可行性评估](docs/feasibility.md) 记录实验前的假设，当前结果以本页和测试记录为准。

## 编译与验证

在已初始化子模块的 Vita3K 工作副本旁运行以下命令。第一次通过 git archive 只读导出固定版本及其依赖，后续使用本项目的编译树。源码改动请写到 emulator 或 translator，勿编辑生成的副本。原 Vita3K 和 QRpatch 工作区不接收本项目的改动。

~~~powershell
python -m pip install -r requirements.txt
New-Item -ItemType Directory -Force local/bin
python -B prepare_emulator.py ..\Vita3K
python -B -m unittest test_launcher test_font_menu test_capture test_mages test_subtitles test_qr_subtitles test_universal -v
Push-Location translator
python -B -m unittest discover -s runtime -v
Pop-Location
~~~

在 Visual Studio 的 x64 开发者命令行运行 `Build-Replay.cmd`。生成的 `build\qr_replay.exe` 依次接收会话目录、原版 DATA 目录和游戏 ID。完整模拟器请按生成树中的 `build/Vita3K/building.md` 编译，单独设置构建目录。现有测试程序沿用已验证的本机增量构建。

本机菜单版的增量编译命令为 `python -B build_capture.py --menu`，需在 Visual Studio 的 x64 开发者命令行执行。该命令复用相邻 Vita3K 固定版本的 `build/pr1-own` Release 对象，输出到本项目的 `local/bin/Vita3K-Luna.exe`。

仅复制源码无法直接启动游戏。另一台机器需要准备自己的便携环境、游戏、许可及翻译库。按[运行手册](translator/docs/RUNTIME.md)生成会话并指定模拟器路径。
