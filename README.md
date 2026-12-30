# LunaVita

在 **Windows 版 Vita3K** 里玩日文游戏时，LunaVita 可以按原文位置显示中文字幕，也可以让部分游戏用自己的对话框和字库绘制中文。默认离线查库。需要边玩边翻时，Universal 字幕可连接本机 [LunaTranslator](https://github.com/erobug/LunaTranslator)，由它调用你配置的翻译器。

**本仓库提供源码。** 首次使用请按[Windows 构建手册](docs/BUILD.md)准备独立便携环境、自己的游戏和许可。已有普通版 Vita3K 仍需构建对应入口。游戏资源、字体、译文库和可执行程序均不随仓库分发。

[首次启动](#首次启动) · [兼容性](#兼容性与实测范围) · [实时翻译](#实时翻译) · [字体和字效](#独立字体窗口) · [新游戏](#新游戏与通用取词) · [编译与验证](#编译与验证)

## 从源码开始

| 你的游戏或目标 | 先用哪个入口 | `build_capture.py` 参数 |
|---|---|---|
| 已有取词规则，想按原文位置显示中文 | [Universal 自动定位](docs/UNIVERSAL.md#自动定位与隐字) | `--universal` |
| 未知游戏、没有取词规则 | [GXM 字形识别或画面 OCR](docs/UNIVERSAL.md#快速开始) | `--universal` |
| QuinRose，已有预翻译库 | [按场景加载透明字幕](docs/QR-SUBTITLES.md) 或 [原生回填](translator/docs/RUNTIME.md) | `--qr-subtitles` 或 `--menu` |
| PCSG01183，MAGES 开场实验 | [透明字幕](docs/SUBTITLES.md) 或 [原生回填](docs/MPK.md) | `--subtitles` 或 `--mpk` |
| 重复运行路线、筛选取词点、核对截图 | [VitaPilot 测试版](docs/PILOT.md) | `--universal --pilot` |
| 只在控制台看系统字符串或日语 OCR | [早期取词工具](docs/CAPTURE.md) | 不加参数 |

## 首次启动

以下以 **PCSG00829 日版 01.00** 为例。游戏需已能在 `local/bin/Vita3K.exe` 下正常启动。请先退出模拟器，再运行一个 LunaVita 入口。各入口共用便携目录和存档。

1. 双击 [Run-LunaVita.cmd](Run-LunaVita.cmd)，选择「外挂 · 自动定位」和游戏 ID，点击「保存并启动游戏」。
2. 有译文库时选「离线」，指定 SQLite 文件。默认读取 `artificialtrans` 表中的 `source` 和 `machineTrans`，后者为 JSON，人工译文使用 `rengong` 键。使用机翻库时填写对应翻译器 ID。没有库时可选[纯实时翻译](#实时翻译)。
3. 进入实际对白，确认中文出现、日文正文隐藏、姓名和翻页符仍在。按 **F8** 拖动字幕、滚轮调字号、PgUp / PgDn 换字体。角色对白和全屏独白分别保存位置。若画面有 Resume / 退出菜单，先恢复游戏。
4. 没有字幕时，先关闭游戏，运行下方第一行观察控制台。原文稳定后再跑第二行。两个命令分开执行，路径换成自己的库。

~~~powershell
.\Run-Universal-Hook.cmd PCSG00829 --inspect
.\Run-Universal-Hook.cmd PCSG00829 --auto-layout --db "D:\Translations\game.sqlite"
~~~

也可将库的绝对路径单独写一行，保存为 `local/PCSG00829.db.txt`，以后省略 `--db`。仅观察无需译文和 Luna 服务。已准备 QuinRose 字幕版的 Alice 玩家可先把库路径写入 `local/alice-db.txt`，用 `.\Run-Subtitles-Alice.cmd --prepare` 验证字幕准备流程。其他 QR 字幕入口读取 `local/<游戏ID>.db.txt` 或 `--db`。

### 没有字幕时怎么查

| 看到的现象 | 下一步 |
|---|---|
| 启动时提示缺少 EXE、配置或游戏 | 查[所需构建与便携目录](docs/BUILD.md)。`local/bin/portable/config.yml` 的 `pref-path` 应指向该目录下 `fs` 的绝对路径。 |
| Hook 没有日文、漏句或混入上一句 | 核对 ID 和 APP_VER，参考[新游戏与通用取词](#新游戏与通用取词)。 |
| 能取到原文，查库未命中 | 核对译文键、说话人前缀和断行。命中冲突或缺译时可能保留日文。 |
| 查库命中，但看不到中文或有重叠 | 试 [`--hide-glyphs`](docs/UNIVERSAL.md#优先隐藏原字)，用 F8 框住正文，避开头像和翻页符。仍不稳定时改用 [`--hook-overlay`](docs/UNIVERSAL.md#直接取词字幕)，在 F8 取色并选择「随字幕」。降低游戏对话框的透明度可减轻色差。 |

## 兼容性与实测范围

**能取到原文和能在正确位置隐藏原字，需要分别验证。** Hook 按游戏和版本取词。自动定位则根据本帧的字形、坐标和字符重复顺序判断哪些正文可以隐藏，不读取游戏预设框，也不用纯色遮罩。游戏继续生成日文，模拟器只改变最终绘制。逐字动画可能短暂露字。竖排、图片文字、单字和未知顶点格式仍可能失败。

| 游戏或路线 | 已验证的范围 |
|---|---|
| PCSG00696 | 开场六句正文，转旁白时清屏 |
| PCSG00459、PCSG00829 | 两句开场对白显示中文，第三句缺译恢复日文 |
| PCSG00648 | [序章同页追加、连续确认、R 跳读停点和第一章普通对白](docs/UNIVERSAL.md#00648-的同页追加和普通对白)。未逐帧检查跳过的中间句 |
| PCSG00611 | 日版 01.00 内置 Luna R3 入口。[首次显示盲测失败](docs/PILOT.md#pcsg00611-首次盲测)，扩展逐字增长检测后复测前三句旁白显示、第四句缺译清屏 |
| QuinRose | [原生回填](#原生回填测试记录)六款完成离线回放。[透明字幕](docs/QR-SUBTITLES.md)四款完成回放，其中 [Alice](Run-Subtitles-Alice.cmd)、[源氏恋絵巻](Run-Subtitles-Genji.cmd)、[Crimson Empire](Run-Subtitles-CrimsonEmpire.cmd) 有画面记录，[12ji](Run-Subtitles-12ji.cmd) 仅离线验证 |
| PCSG01183 | [MAGES 原生入口](Run-MPK-MemoriesOff.cmd)与[透明字幕入口](Run-Subtitles-MemoriesOff.cmd)使用自备开场样例库。字幕可实时移动、调整字号和切换已加载字体 |

前四行是 Universal 的日版 01.00 场景测试。详见[自动定位实测数据](docs/PILOT.md#自动定位实测)和[直接取词适用范围](docs/UNIVERSAL.md#直接取词实验)。以上记录均未覆盖完整游戏流程。

## 实时翻译

在「外挂 · 自动定位」或「外挂 · Universal 手动 / OCR」中点击「保存并启动游戏」，每次打开翻译窗口默认选中离线。

| 模式 | 启动时读取 | 发生缺译时 |
|---|---|---|
| 离线 `offline` | 原库和本机缓存 | 保留原文 |
| 混合翻译 `hybrid` | 原库和本机缓存 | 请求本机 Luna 服务 |
| 纯实时翻译 `live` | 仅本机缓存，可从零开始 | 请求本机 Luna 服务 |

混合或纯实时模式需先在 LunaTranslator 中开启本地 HTTP 服务，设置日译中和翻译器。核对端口，点「读取列表」选择翻译器 ID，留空表示使用 Luna 的默认选择。**翻译器可能把原文提交给外部服务。** LunaVita 通过本机回环地址请求翻译，凭据与服务配置由 LunaTranslator 维护。

成功结果单独写入 `local/translations/<游戏ID>/`，原库只读。下次用相同翻译器 ID 选「离线」可复用缓存。请求期间保留日文，快速跳过可能略过中间句。详见[缓存、超时与命令行](docs/UNIVERSAL.md#实时翻译与离线缓存)。[实时回归](docs/PILOT.md#实时翻译回归)使用本机模拟服务，实际延迟取决于所选翻译器。QR 原生模式另有[启动前补译](translator/docs/RUNTIME.md#预翻译和补译)。

## 独立字体窗口

双击 [Run-LunaVita.cmd](Run-LunaVita.cmd)，先选模式和游戏。支持该菜单的游戏中也可按 **F8 → 字体效果与自选**，自动打开当前游戏的独立窗口。外挂会先保存 F8 的位置和字号，再返回游戏，方便取色。

1. 选择「本机预设」，或在「自选字体」中点「浏览…」选择文件。也可粘贴完整路径，例如 `C:\Windows\Fonts\Deng.ttf`。下方的对白预览会随选择更新。
2. 单击「保存设置」或「保存并启动游戏」。每款游戏有一个独立的自选位，保存另一条自选路径会替换它。切回预设后仍保留上次保存的自选路径。
3. 点击右侧色块选色，或点「屏幕取色」后在可见画面上单击。Esc 或右键取消取色。滑动时先看左侧预览，按 Ctrl+S 应用到游戏。「恢复默认效果」也需要保存。

| 效果 | 可调参数 | 关闭方法 |
|---|---|---|
| 描边 | 颜色、宽度 0–6 像素、不透明度 0–100% | 宽度归零 |
| 阴影 | 颜色、距离 0–12 像素、方向 0–360°、不透明度 0–100% | 不透明度归零 |
| 外发光 | 颜色、范围 0–12 像素、强度 0–200% | 强度归零 |

方向顺时针，0° 向右，90° 向下。像素以 Vita 画面为参考，最终尺寸随字幕缩放。靠近字幕图边界的长阴影或大范围发光可能被裁切。

| 模式 | 保存后何时生效 | 本机目录 |
|---|---|---|
| 内嵌 · QuinRose 字库 | 字效随绘制刷新，换字体需重新启动游戏生成或加载字库 | `local/menu` |
| 外挂 · 自动定位 | 字体和效果即时更新 | `local/auto-layout` |
| 外挂 · Universal 手动 / OCR | 字体和效果即时更新。窗口启动使用画面识别，手动 Hook 和 GXM 入口沿用同一份设置 | `local/universal` |
| 外挂 · QR / MAGES 字幕 | QR 即时更新。PCSG01183 开场字幕预先生成图片，新增字体或修改字效后需重启 | `local/subtitles` |

内嵌字效只处理匹配的 QuinRose GOF 字形，由模拟器在原字周围合成。游戏仍决定正文颜色和排版，图片文字和其他引擎的原生回填没有这层效果。首次使用内嵌模式默认关闭字效，外挂没有保存过字效时沿用原绘制方式。

自选位支持有中文字形的 TTF、OTF 和 TTC 文件，TTC 使用第一个字面。无需安装或复制到项目目录。文件移动或失效时，重新启动时会回退到相应模式的默认字体，重新指定有效路径即可。预览只用于对比字形，实际字号和排版由游戏决定。

各目录下按游戏 ID 分开保存 `custom-font.txt` 和 `effects.txt`。程序只记录字体路径。游戏字库、菜单预览图和设置放在 Git 忽略的 `local/` 下。分享项目时仅分发源码，不要附上 `local/`、`build/` 或字体文件。生成和分发字库时仍须遵守相应字体许可。

## 新游戏与通用取词

**想自己试 R0 到 R3？** 在「外挂 · 自动定位」选择游戏，点「[Hook 试跑](docs/DISCOVERY.md#在启动器里试跑)」。例如 PCSG00611 日版 01.00 选「Luna 推荐 · R3」，点「只看原文试跑」，进入剧情后对照连续几句。关闭游戏即可换参数重试。点「保存用于启动」将选择用于当前版本，点「恢复自动」回到默认顺序。试跑无需译文库，不联网。保存手调参数或盲排候选后，可选离线、混合或纯实时翻译。首次在线启动需确认取词正确，手调译文使用[独立缓存](docs/UNIVERSAL.md#手调入口的在线翻译)。

- **先看原文。** [直接取词](Run-Universal-Hook.cmd)不启动 OCR。除 PCSG00696 的专用显示外，单独使用 `--hook` 默认只在控制台观察。自动定位下也可用「Hook 试跑」核对入口，详见[探测、试跑和保存](docs/DISCOVERY.md#试跑和保存)。已保存的本机规则优先，`--builtin` 可跳过本机规则。
- **没有 Hook 时。** [观察模式](Run-Universal-Inspect.cmd)按渲染坐标重组字形并高亮候选，切回控制台按 1–9 切换区域。确认后用 [Universal](Run-Universal.cmd) 查库显示。若抓不到独立字形，用[画面 OCR](Run-Universal-Screen.cmd) 在 F8 中取色、框正文、选「随字幕」。两种识别方式都可按游戏调等待时间。详见 [Universal 说明](docs/UNIVERSAL.md)。
- **发现新入口。** 按[开发流程](AGENTS.md)先查 [LunaTranslator 功能对照与源码索引](docs/LUNA-COMPARISON.md)，再用 [VitaPilot](docs/PILOT.md) 建立开场路线。运行 `.\Run-Pilot.cmd PCSG00648 --discover --blind --to third` 可生成本机截图和日文候选对照页。参见[候选探测](docs/DISCOVERY.md)与[自动定位盲测](docs/PILOT.md#自动定位盲测)。
- **疑似 QuinRose。** 将日版游戏或 DATA 目录拖到 [Probe-QR.cmd](Probe-QR.cmd)，无需游戏 ID 或译文库即可检查格式。变长文本回放需要先构建下方的回放器。
- **早期采集。** [Run-OCR.cmd](Run-OCR.cmd) 使用 Windows 日语 OCR 和离线库，译文显示在启动窗口。[Run-Capture.cmd](Run-Capture.cmd) 只观察系统字符串及字形调用。详见[采集范围、实测及隐私](docs/CAPTURE.md)。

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

Alice 和源氏恋絵巻启动时分别通过 `local/alice-db.txt` 和 `local/PCSG00619.source.txt` 找到本机 SQLite，库有变化时重建会话。源氏恋絵巻使用日版副本、Flamecho 译文和自动推断，详见[第六款游戏实测](docs/GENJI.md)。其他四款使用已验证的译文快照，首次启动会从本机日常安装复制该游戏及对应许可，用本地日版备份替代 KS、GOF、CSV 的六个文件。只写入便携测试环境，不导入日常存档。已存在的测试副本若校验不符，启动器会停下并报告文件名。

12ji 正文匹配率约 96.74%，当前库没有选项译文。图片菜单、图片字幕和系统 CSV 保留日文。六款共 1,682 个变更场景完成了离线回放。Alice 和源氏恋絵巻已在模拟器中检查开场画面。正文匹配数统计的是本机库匹配到的脚本位置，不能据此判断翻译质量或完整通关情况。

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

## 编译与验证

[Windows 构建手册](docs/BUILD.md)提供完整命令，含首次拉取固定版本、初始化子模块、编译依赖、复制 DLL 与资源、配置便携环境及各入口的文件名。请在 x64 开发者 PowerShell 操作。`build_capture.py` 固定复用同级 `../Vita3K/build/pr1-own` 的 **Ninja Multi-Config Release** 对象和链接参数。已完成准备时，只需重建对应入口，例如 `python -B build_capture.py --universal` 或 `python -B build_capture.py --menu`。

### 离线测试

在项目根目录使用 Python 3.11+，测试无需启动游戏。缺少同级 VitaPilot 时依赖它的测试会跳过。

~~~powershell
python -m pip install -r requirements.txt
python -B -X utf8 -m unittest discover -s . -p "test_*.py" -v
Push-Location translator
python -B -X utf8 -m unittest discover -s runtime -v
Pop-Location
~~~

### 模拟器与回放

- 在 x64 开发者环境中运行 [Build-Replay.cmd](Build-Replay.cmd)，生成的 `build\qr_replay.exe` 依次接收会话目录、原版 DATA 目录和游戏 ID。
- [Run-Pilot.cmd](Run-Pilot.cmd) 按路线运行到目标场景。[Run-Pilot-Hooks.cmd](Run-Pilot-Hooks.cmd) 复测 00648、00829、00459 的内置取词。[Run-Pilot-00696.cmd](Run-Pilot-00696.cmd) 核对六句字幕和转场清屏。`python -B -X utf8 pilot_layout.py` 默认复跑四款六条路线。先准备[后台测试版、对应游戏和指定的小样本库](docs/PILOT.md#搭建测试版)。

## 项目结构

- [translator](translator/docs/RUNTIME.md) 包含预翻译处理、游戏配置、会话编译和 Luna 接口，基于 QuinRose_PSV_Pretrans_Patcher `148d3e76`，保留[原项目声明](translator/NOTICE.md)。
- [emulator](emulator/vita3k/io/src/qr_session.h) 保存基于 Vita3K `070ebb2fc` 的文件、补丁和离线回放器，遵循[原项目许可](emulator/COPYING.txt)。[早期可行性评估](docs/feasibility.md)记录最初假设。
- [launch_qr.py](launch_qr.py) 在模拟器子进程中设置 `VITA3K_QR_SESSION` 和 `LUNAVITA_MENU` 等会话参数。可用 `LUNAVITA_ALICE_DB` 覆盖 Alice 原生入口的数据库路径。
- **仅保留在本机** 的 `local/` 包含程序、固件、许可、游戏副本、存档、会话、译文、测试记录和备份。`build/` 存放生成的源码树及构建产物。两者均由 Git 忽略。截图、取词记录和日志可能包含原文、译文或玩家姓名，分享问题报告前请移除这些信息。
