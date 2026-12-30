# 开发与实验

| [项目简介](../README.md) | [使用说明](GUIDE.md) | **● 开发与实验** | [Motivation](MOTIVATION.md) |
|:---:|:---:|:---:|:---:|

## 开发建议

想让 Agent 帮忙适配，先填好游戏 ID、日版版本号、可复现的存档或开场步骤，以及本机安装与译文库位置。**先核对取词，再决定动哪一层。** Hook 读错句时先修入口。只有当前句和译文都正确，才适合研究哪些字该隐藏。若希望沿用游戏排版或让历史回看也有机会显示中文，优先评估原生路径。

### 想做引擎特化内嵌

下面这段可以直接交给 Agent。把方括号里的内容换成自己的信息。

> 请为 [游戏 ID、版本] 做原生内嵌可行性验证。先读 [AGENTS.md](../AGENTS.md) 和 [Luna 对照](LUNA-COMPARISON.md)，查 LunaTranslator fork 中本作与同引擎的读取、解码和过滤实现。按 [VitaPilot](PILOT.md) 建立从开场到 [停点] 的独立测试路线，用日版确认场景，再对照 [QuinRose 会话](../translator/docs/RUNTIME.md) 或 [MAGES 样例](MPK.md) 追踪脚本读取、消息编号、编码、断行、字形和字宽。先用 [自备 SQLite] 的一句短译文验证，再试含原字库缺字的长句。确认长度表、偏移、控制符、姓名变量、字库页和换行上限。只让本次模拟器会话读替换资源，保留原文件，校验不符时回退日文。分别核对正文、下一句、游戏内 LOG、读档、快进和关闭会话后的日版，交付可重复步骤、失败边界及最小测试。不要提交游戏、字库、存档或译文库。

QR 可从 [生成会话](../translator/qr_runtime.py) 和 [模拟器读取](../emulator/vita3k/io/src/qr_session.h) 两端对照。先验证原脚本可以无损读回，再验证替换。遇到全新格式时记录已验证的结构，不要强套现有的偏移和字位表。作者只会考虑为自己特别想玩的游戏单独做特化，欢迎独立实现并[提交 PR](https://github.com/erobug/LunaVita/compare)。

### 想解决原字仍在或误删界面

> 请复现 [游戏 ID、版本、场景] 的 [双文、漏字、残影或误删]。先查 LunaTranslator fork 和已有 [取词规则](LUNA-COMPARISON.md)，复用或新建 [VitaPilot 路线](PILOT.md)，用独立存档、关闭 OCR 和纯色遮罩。先用 Hook 试跑逐句对照截图与原文，排除预读、重复和版本不符。若入口错误，先用 [候选探测](DISCOVERY.md) 盲排并独立复测。原文正确后用一条固定本地译文和一条缺译句，比较原版、自动定位及手动画框隐字。记录同帧的原文序号、译文命中、顶点格式、纹理坐标、字形重复、绘制批次和正文边界。判断失败发生在定位、隐藏、画字幕还是换页清除。仅跳过高置信度的正文，保留姓名、头像、翻页符和底框。无法确认、缺译或过期时保留原文。普通推进、快进、同页追加、LOG、菜单进出都要复测，再用另一款游戏验证没有误伤。

从 [自动定位](../emulator/vita3k/renderer/src/lunavita_auto.h)、[字形判定](../emulator/vita3k/renderer/src/lunavita_glyphs.h) 和 [同页恢复](../emulator/vita3k/renderer/src/lunavita_page.h) 入手。通用路径不要写死某作的纹理编号或屏幕坐标。整段烘焙在一张底图里时，先报告无法分离的依据，可保留手动遮罩作为回退。

### 提交问题与改动

Hook 或通用隐字问题可以[提 Issue](https://github.com/erobug/LunaVita/issues/new)，也欢迎先自行尝试，再提交 PR。写清版本、入口、复现步骤、预期与实际结果。PR 另附采用或舍弃现有 Luna 方案的依据、修复前后同一停点的对照和未验证项。用合成样本做回归测试，截图和日志去掉姓名、账号和本机路径。

## 开发记录索引

[处理流程](#一句对白如何出现在屏幕上) · [实测范围](#兼容性与实测范围) · [盲测](#一次取词成功但显示失败的盲测) · [时延与缺译](#时延与缺译) · [原生回填](#原生回填测试记录) · [复现](#怎样复现问题) · [构建与测试](#编译与验证) · [代码与许可](#项目结构)

基线为 Windows x64、Vita3K 4558，源码固定在 [070ebb2fc](https://github.com/erobug/Vita3K/tree/070ebb2fcf1a4625f557e35760b0e17b8b1a1f7f)。以下记录区分三类证据。**源码登记**只能说明存在候选规则，**离线回放**用于验证数据能否被读取，**模拟器实测**才核对原文、译文和实际画面。三者都不能证明整部游戏全程兼容。

## 一句对白如何出现在屏幕上

| 阶段 | 输入、输出与失败处理 | 主要实现 |
|---|---|---|
| 选入口 | 从安装数据读取 Title ID 和 APP_VER，选择内置规则、本机验证记录或手调配置。临时候选从采样重算 | [入口管理](../hook_profiles.py) · [试跑窗口](../hook_panel.py) |
| 取词 | 模拟器在已选的客体入口读取有界字符串。按通道解码、过滤，生成序号。直接 Hook 不启动 OCR | [CPU 回调](../emulator/hook.patch) · [事件处理](../emulator/vita3k/cpu/src/lunavita_hook.h) · [解码](../luna_hook.py) |
| 替代来源 | 无稳定入口时从 GXM 绘制重组字形或读取框选灰度画面，再交给本机日语 OCR | [绘制与采样](../emulator/vita3k/renderer/src/lunavita_universal.h) · [识别流程](UNIVERSAL.md#识别流程) |
| 翻译 | 本地索引先查人工译文与指定机翻。显式启用时由后台线程调用 Luna HTTP，过期回复不能覆盖新句 | [匹配与帧校验](../universal_match.py) · [缓存与请求](../live_translation.py) · [HTTP 客户端](../translator/runtime/luna_api.py) |
| 定位与隐字 | 按纹理坐标、字形排列、重复字符和逐帧变化核对原句。候选同分或越界时保留原画面。手动区域路径可用纯色遮罩 | [自动定位](../emulator/vita3k/renderer/src/lunavita_auto.h) · [字形检测](../emulator/vita3k/renderer/src/lunavita_glyphs.h) · [同页恢复](../emulator/vita3k/renderer/src/lunavita_page.h) |
| 绘制 | 生成透明字幕，按当前正文边界和用户偏移排版。清屏或换句时复核仍在画面中的段落 | [字幕画布](../emulator/vita3k/renderer/src/lunavita_qr_canvas.h) · [F8 输入](../emulator/vita3k/sdl-frontend/src/lunavita_menu.h) |

自动定位不读取游戏专用的预设矩形。输入端仍可能依赖精确的游戏版本和参数位置。当前专用规则表有 10 款游戏、14 个位置，另有 PCSG00611 的 R3 预设。直接 Hook 的日常流程不会扫描整张 Luna 注册表。具体移植与舍弃理由见 [LunaTranslator 功能对照与源码索引](LUNA-COMPARISON.md)。

另两条路径在资源层工作。**QR 原生**通过虚拟会话提供改过的场景和字库，**QR 场景字幕**用一对字形标记确定句子编号，再按需加载场景译文。MAGES 样例将两个 MPK 的读取重定向到本机副本。它们不依赖 Universal 的全屏字形定位，换引擎时要重新验证资源结构。

## 兼容性与实测范围

**能取到原文和能在正确位置隐藏原字，需要分别验证。** Hook 按游戏和版本取词。自动定位则根据本帧的字形、坐标和字符重复顺序判断哪些正文可以隐藏，不读取游戏预设框，也不用纯色遮罩。游戏继续生成日文，模拟器只改变最终绘制。逐字动画可能短暂露字。竖排、图片文字、单字和未知顶点格式仍可能失败。

| 游戏或路线 | 已验证的范围 |
|---|---|
| PCSG00696 | 开场六句正文，转旁白时清屏 |
| PCSG00459、PCSG00829 | 两句开场对白显示中文，第三句缺译恢复日文 |
| PCSG00648 | [序章同页追加、连续确认、R 跳读停点和第一章普通对白](UNIVERSAL.md#00648-的同页追加和普通对白)。未逐帧检查跳过的中间句 |
| PCSG00611 | 日版 01.00 内置 Luna R3 入口。[首次显示盲测失败](PILOT.md#pcsg00611-首次盲测)，扩展逐字增长检测后复测前三句旁白显示、第四句缺译清屏 |
| QuinRose | [原生回填](#原生回填测试记录)六款完成离线回放。[透明字幕](QR-SUBTITLES.md)四款完成回放，其中 [Alice](../Run-Subtitles-Alice.cmd)、[源氏恋絵巻](../Run-Subtitles-Genji.cmd)、[Crimson Empire](../Run-Subtitles-CrimsonEmpire.cmd) 有画面记录，[12ji](../Run-Subtitles-12ji.cmd) 仅离线验证 |
| PCSG01183 | [MAGES 原生入口](../Run-MPK-MemoriesOff.cmd)与[透明字幕入口](../Run-Subtitles-MemoriesOff.cmd)使用自备开场样例库。字幕可实时移动、调整字号和切换已加载字体 |

前四行是 Universal 的日版 01.00 场景测试。详见[自动定位实测数据](PILOT.md#自动定位实测)和[直接取词适用范围](UNIVERSAL.md#直接取词实验)。以上记录均未覆盖完整游戏流程。

### 一次取词成功但显示失败的盲测

**PCSG00611《絶対迷宮 秘密のおやゆび姫》** 的开场提供了一个可以复现的反例。

1. 不用已知地址和原文参考，VitaPilot 在四个停点记录了 1,062 条观察，得到 90 组候选。第一名的静态样本四句都对，独立运行时第一句却被空值覆盖。
2. 选用与 Luna 登记一致的 `0x810B5DEA / R3 / CP932 / plain`，独立复测四句通过。只把寄存器换成 R2，四个停点都能到达，却没有一条有效原文。该次盲排的第四名只对那份采样有意义。
3. 最初渲染器读到四句、查库命中三句，却没有隐藏任何一条。实际画面使用 P4 图集、20 字节顶点，每个字只绘一次。依赖成对阴影和正文的检测器无法确认这一批字。
4. 加入逐字增长检测后，连续两轮都隐藏了 31、19、36 个字形，第四句缺译保留日文。[首页对照图](../README.md#功能展示)展示第一句。[完整条件与测量结果](PILOT.md#pcsg00611-首次盲测)保留了失败记录。

### 时延与缺译

下表取自 [VitaPilot 自动定位记录](PILOT.md#自动定位实测)。首显从取词算到渲染器首次允许显示字幕，包含入场动画。完整隐字可能更晚。数据来自本机离线小样本库，不代表在线翻译速度。

| 场景 | 本轮停点 | 首显 |
|---|---|---|
| PCSG00696 开场 | 连续 6 句，转旁白后清除 | 中位 48.5 ms |
| PCSG00829 开场 | 前 2 句显示，第三句缺译 | 82、64 ms |
| PCSG00459 开场 | 前 2 句显示，首句完整隐字到 1,248 ms 才确认 | 449、118 ms |
| PCSG00648 序章 | 12 段中 11 段有译文，最多同页 5 段 | 正常与快速确认中位数均为 69 ms |
| PCSG00648 第一章 | R 跳读后再逐句核对 15 句，11 句中文，4 句保留原文 | 中位 134 ms |

**实时回归**使用本机模拟 HTTP 服务。PCSG00611 前三句各延迟 1.75 秒，末句返回 503。已用保存的 R3 盲排候选复核取词、隐字、显示与失败恢复。PCSG00648 的纯实时测试共请求 12 次，前 11 段完成显示，最后一段保留日文。混合模式快速推进只对缺译的末段发出 1 次请求。真实翻译商、网络状况和长时间游玩需要另测。[复现实验](PILOT.md#实时翻译回归)

## 原生回填测试记录

下表是开发环境的实测数据。后四个快捷入口依赖本机已有的日版备份和固定会话快照。新环境可按[运行手册](../translator/docs/RUNTIME.md)用自己的数据库生成会话。六个入口共用便携环境，启动器会阻止重复运行。

| 入口 | 游戏 ID | 首次额外空间 | 正文匹配 | 变更场景 |
|---|---|---:|---:|---:|
| [Alice](../Run-QR-Alice.cmd) | PCSG00614 | 已准备 | 88,809 / 88,824 | 647 |
| [源氏恋絵巻](../Run-QR-Genji.cmd) | PCSG00619 | 已准备 | 36,480 / 36,502 | 120 |
| [Crimson Empire](../Run-QR-CrimsonEmpire.cmd) | PCSG00481 | 1.95 GB | 55,533 / 55,564 | 212 |
| [Peter Pan](../Run-QR-PeterPan.cmd) | PCSG00526 | 3.10 GB | 49,470 / 49,492 | 236 |
| [十二点的钟与灰姑娘](../Run-QR-12ji.cmd) | PCSG00561 | 3.31 GB | 67,942 / 70,233 | 302 |
| [魔法使与主人](../Run-QR-MahouTsukai.cmd) | PCSG00580 | 1.97 GB | 53,501 / 53,540 | 165 |

Alice 和源氏恋絵巻启动时分别通过 `local/alice-db.txt` 和 `local/PCSG00619.source.txt` 找到本机 SQLite，库有变化时重建会话。源氏恋絵巻使用日版副本、Flamecho 译文和自动推断，详见[第六款游戏实测](GENJI.md)。其他四款在新的便携安装中使用 `local/<游戏ID>.db.txt` 指向的自备库和已安装的日版生成会话。命令行可用 `--pretrans` 显式指定。早期开发环境仍可复用已验证的译文快照，从本机日常安装复制游戏及对应许可，用本地日版备份替代 KS、GOF、CSV 的六个文件。只写入便携测试环境，不导入日常存档。已存在的测试副本若校验不符，启动器会停下并报告文件名。

12ji 正文匹配率约 96.74%，当前库没有选项译文。用 Windows 预览包内的 Python 读取本机日版和译文库，在空缓存目录重建会话，得到 302 个变更场景和 67,942 处替换。此次验证止于会话生成与校验。图片菜单、图片字幕和系统 CSV 保留日文。六款共 1,682 个变更场景完成了离线回放。Alice 和源氏恋絵巻已在模拟器中检查开场画面。正文匹配数统计的是本机库匹配到的脚本位置，不能据此判断翻译质量或完整通关情况。

[首页的《Crimson Empire》对照图](../README.md#功能展示)取自 PCSG00481 开场签名后的同一句对白。中文测试日志确认 QR 会话已加载，场景 179 重组了 9 处。右图使用原生 GOF 字库，关闭了额外字效。这次实机对照只覆盖该开场停点。

在 PowerShell 中可以只检查或只准备，不打开模拟器。

~~~powershell
.\Run-QR-PeterPan.cmd --check
.\Run-QR-PeterPan.cmd --prepare
~~~

### 专用字幕和其他样例

| 路径 | 覆盖范围 | 不能据此推断的内容 |
|---|---|---|
| [QR 场景字幕](QR-SUBTITLES.md) | 四款共 1,280 个变更场景、242,420 条字幕完成回放及逆序核对 | 带姓名宏的特殊行、历史回看、图片文字和全部存读档 |
| [源氏恋絵巻](GENJI.md) | 匿名探测 128 个剧本、18 组字库，125 个场景完成变长回放 | 其他引擎也能使用相同的 KS 与 GOF 规则 |
| [PCSG01183 原生](MPK.md)与[透明字幕](SUBTITLES.md) | 41 条人工样例，覆盖 37 个开场位置和 11 个启动提示位置。原生只对两个消息文件回填 | 样例字位足以覆盖整部作品，或其他 MAGES 游戏可以直接套用 |
| [系统调用与 OCR 采集](CAPTURE.md) | 保留 [Run-Capture.cmd](../Run-Capture.cmd) 与 [Run-OCR.cmd](../Run-OCR.cmd) 供对照 | 采集到字符串就一定能定位最终绘制 |

## 怎样复现问题

1. 记下游戏 ID、APP_VER、语言、是否有更新、存档状态、入口和画面模式。先按[开发流程](../AGENTS.md)查 Luna 的注册、解码、过滤器和地址换算。
2. 新游戏优先准备 [VitaPilot 路线](PILOT.md#给下一款游戏编写路线)。从无按键观察开始，再校准标题、姓名画面和正文。每次按键前确认资源事件和连续两帧画面，未知提示处停止。
3. 区分正文、旁白、头像、选项和历史。用固定停点盲排，独立运行复查每条原文。确认直接取词时关闭 OCR，避免把其他来源算作 Hook 成功。
4. 选一个故意留空末句的本机库，分别记录取词、查库、首次显示、完整隐字、缺译恢复和转场。比较正常推进、快速确认和游戏原生跳读。人工检查姓名、花纹、头像和翻页图标。
5. 记录 `events.jsonl` 中的 `matched`、`verified`、`lookup` 及 `layout_checked`，结合对应停点截图判断。只看到路线结束不能判为显示通过。原始采样、日志、个人存档和数据库留在本机。

~~~powershell
.\Run-Pilot.cmd PCSG00648 --discover --blind --to third
.\Run-Pilot.cmd PCSG00611 --hook --builtin --inspect --check-hooks --to fourth --no-media
python -B -X utf8 pilot_layout.py 611
python -B -X utf8 pilot_live.py 611
~~~

每次只执行一条。第一行生成本机盲排报告。第二行只确认内置 R3 取词。后两行分别依赖显示样例库和本机模拟服务，详见[探测与保存条件](DISCOVERY.md#试跑和保存)和[测试环境](PILOT.md#搭建测试版)。

## 编译与验证

[Windows 构建手册](BUILD.md)提供完整命令，含首次拉取固定版本、初始化子模块、编译依赖、复制 DLL 与资源、配置便携环境及各入口的文件名。请在 x64 开发者 PowerShell 操作。`build_capture.py` 固定复用同级 `../Vita3K/build/pr1-own` 的 **Ninja Multi-Config Release** 对象和链接参数。已完成准备时，只需重建对应入口，例如 `python -B build_capture.py --universal` 或 `python -B build_capture.py --menu`。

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

- 在 x64 开发者环境中运行 [Build-Replay.cmd](../Build-Replay.cmd)，生成的 `build\qr_replay.exe` 依次接收会话目录、原版 DATA 目录和游戏 ID。
- [Run-Pilot.cmd](../Run-Pilot.cmd) 按路线运行到目标场景。[Run-Pilot-Hooks.cmd](../Run-Pilot-Hooks.cmd) 复测 00648、00829、00459 的内置取词。[Run-Pilot-00696.cmd](../Run-Pilot-00696.cmd) 核对六句字幕和转场清屏。`python -B -X utf8 pilot_layout.py` 默认复跑四款六条路线。先准备[后台测试版、对应游戏和指定的小样本库](PILOT.md#搭建测试版)。

## 项目结构

LunaVita 原创代码及文档采用 [GPL-3.0-only](../LICENSE)。上游文件保留原有许可，包含 Luna 登记表的 Universal 组合程序按 GPLv3 分发。具体文件、基底版本和预览包对应源码见[第三方声明](../THIRD_PARTY_NOTICES.md)。

- [游戏库选择](../vita_library.py)和[预览包入口](../release/portable_start.py)负责识别 Windows 默认目录、原版自定义路径及便携库。LunaTranslator fork 的 [Vita3K 入口](https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/emulators/vita3k.cpp)从运行中的模拟器识别游戏，未提供安装库选择器。这里按 Vita3K 4558 的 [路径初始化](https://github.com/erobug/Vita3K/blob/070ebb2fcf1a4625f557e35760b0e17b8b1a1f7f/vita3k/app/src/app_init.cpp#L288-L330)和[便携路径覆盖逻辑](https://github.com/erobug/Vita3K/blob/070ebb2fcf1a4625f557e35760b0e17b8b1a1f7f/vita3k/config/src/config.cpp#L512-L514)实现。发布包复用所选库，源码版和 VitaPilot 保留独立测试环境。

- [translator](../translator/docs/RUNTIME.md) 包含预翻译处理、游戏配置、会话编译和 Luna 接口，基于 QuinRose_PSV_Pretrans_Patcher `148d3e76`，详见[本仓库副本说明](../translator/NOTICE.md)。
- [emulator](../emulator/vita3k/io/src/qr_session.h) 保存 Vita3K 文件、补丁和离线回放器。旧入口基于 `070ebb2fc`，Universal 另有[两种构建基底](UPSTREAM.md)。[早期可行性评估](feasibility.md)记录最初假设。
- [launch_qr.py](../launch_qr.py) 在模拟器子进程中设置 `VITA3K_QR_SESSION` 和 `LUNAVITA_MENU` 等会话参数。可用 `LUNAVITA_ALICE_DB` 覆盖 Alice 原生入口的数据库路径。
- **仅保留在本机** 的源码测试目录 `local/` 包含程序、固件、许可、游戏副本、存档、会话、译文、测试记录和备份。`build/` 存放生成的源码树及构建产物。两者均由 Git 忽略。截图、取词记录和日志可能包含原文、译文或玩家姓名，分享问题报告前请移除这些信息。

---

[← 使用说明](GUIDE.md)　·　[回到项目简介](../README.md)　·　[Motivation →](MOTIVATION.md)
