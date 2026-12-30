# 用 VitaPilot 复测 Universal

首次运行先[搭建测试版](#搭建测试版)，再用[本机入口](#本机入口)确认路线和取词。新游戏先按完整 Title ID 查 [LunaTranslator 的规则](LUNA-COMPARISON.md)，再准备可重复的开场路线。路线负责进入目标场景。取词、查库、显示和清屏各有独立证据。

## 实时翻译回归

在 LunaVita 根目录运行。脚本只绑定本机临时端口，使用自行准备的日版 01.00 游戏和小样本库模拟 Luna HTTP。它不连接外部翻译商。缓存隔离在每轮的 `translations` 目录中，未使用日常缓存。

| 参数 | 所需本机样本库 | 预期请求 |
|---|---|---|
| `611`（默认） | `local/universal/PCSG00611/overlay-test.sqlite`，仅开场前三句 | 纯实时请求 4 次，最后一次无译文 |
| `pages` | `local/universal/PCSG00648/page-test.sqlite`，见[序章样例](#00648-序章与第一章) | 纯实时请求 12 次，最后一次无译文 |
| `rapid` | 同上 | 混合模式只请求第 12 段 |

~~~powershell
python -B -X utf8 pilot_live.py 611
python -B -X utf8 pilot_live.py pages
python -B -X utf8 pilot_live.py rapid
~~~

- PCSG00611 纯实时从空库进入开场。核对用的 `--expect-db` 仅交给截图校验，前三句各延迟 1.75 秒再回包，首次实测显示耗时分别为 1951、1944、1963 ms。第四句 HTTP 503，保留日文。关闭服务，再用生成的 SQLite 作为 `--db`、指定 `--engine fixture` 离线重跑，三句命中、缺译恢复、位置和字形核对通过。
- PCSG00648 纯实时测试每次延迟 500 ms。十二段请求中前十一段完成隐字和同页追加，末段模拟缺译。混合快速推进时，前十一段使用已有译文，仅末段发出一次请求。上述时间包含游戏绘制和人为延迟，不能预测真实翻译器速度。未验证外部服务、长时运行或全部 OCR 场景。

## 本机入口

在 LunaVita 目录运行。每次启动一个新进程，结束后自动关闭。可以用其他窗口遮住游戏，请保持游戏窗口未最小化。不要在运行期间手动操作游戏或手柄。

~~~powershell
.\Run-Pilot.cmd PCSG00696 --hook --inspect --to title
.\Run-Pilot.cmd PCSG00481 --hook --inspect --to story --min-hooks 2
.\Run-Pilot-00696.cmd
~~~

- 第一个命令停在标题。第二个使用默认姓名进入日版操作提示，要求至少两条非空取词。QR 只观察，命中也不写字幕。
- 第三个命令需要本机 `local/universal/PCSG00696/hook-test.sqlite` 中有开场六句译文。也可运行 `.\Run-Pilot.cmd PCSG00696 --hook --to story --check-dialogue --db "D:\Translations\sample.sqlite"`。只有这个专用检查会在到达正文后自动推进六句。
- `--hook` 关闭 OCR，按 [Universal 支持列表](UNIVERSAL.md) 检查游戏版本。无直接取词规则时省略它，使用 GXM，或指定 `--screen` 使用画面 OCR。画面 OCR 和手动 Hook 字幕会复制本机该游戏已有的 `local/universal/<ID>/settings.txt`，包括字号、位置和遮罩。不会复制 `custom-font.txt` 或 `effects.txt`，自动定位也不复制历史布局。复测自选字体可传 `--font`。测试中的 F8 调整只写本轮目录。后台模式不读取控制台选区按键。
- 测试版与日常 LunaVita 共用便携环境、游戏和存档，同一时间只能跑一款。新游戏路线可能触发游戏自动保存。请使用测试用的存档。不要安排自动删除存档、覆盖保存或购买等操作。

## 搭建测试版

需要 Windows 10 1903 或更新版本的交互式桌面、64 位 Python 和 Pillow。按[编译与验证](DEVELOPMENT.md#编译与验证)准备同级目录 Vita3K、LunaVita 和本机便携环境。另行准备同级的完整 VitaPilot 项目，包括 `../VitaPilot/bridge/build.py`、`bridge/pad.h`、`vitapilot/` 和 `profiles/`。这里的 [pilot/profiles](../pilot/profiles) 仅包含部分游戏路线，无法代替按键桥和窗口采集代码。没有 VitaPilot 时可直接使用日常版 Universal。进入 LunaVita 根目录，在 x64 开发者命令行运行以下命令。

~~~powershell
python -B build_capture.py --universal --pilot
~~~

两个项目须使用同一 Vita3K 4558 版本（`070ebb2fcf1a4625f557e35760b0e17b8b1a1f7f`）和 `build/pr1-own` 对象目录。构建复用 VitaPilot 的按键桥编译函数，只替换测试版的两个输入单元，保留 LunaVita 的 F8 菜单。输出为 `local/bin/Vita3K-Universal-Pilot.exe`。测试版只向本轮进程的按键桥发送 Vita 按键，使用 Windows Graphics Capture 截取该窗口。日志需开启 INFO 级文件打开记录。

原文检查只需要游戏和路线。严格的显示检查还要求本地 SQLite 的 `artificialtrans.source` 对应实际取词，`machineTrans` 的 JSON 中有非空 `rengong` 译文。路线只提供摘要，不能从摘要还原日文或自动生成译文库。可先用 `--hook --inspect` 核对本机原文，再按对应测试列出的命中及缺译位置建库。普通游玩可以用完整译文库，严格回归依赖人为保留的未翻译句。

## 给下一款游戏编写路线

确认路线能稳定推进后，如果没有对应的取词规则，使用 [候选取词探测](DISCOVERY.md)。可以把连续正文步骤标记为 `"dialogue": true`，无原文参考也能按换页情况排序。

1. 检查 VitaPilot 的 `profiles/<ID>.json`。核对日版或补丁版、版本号、首次运行提示、存档和系统确认键。先运行 `.\Run-Pilot.cmd PCSG00696 --to open --settle 8 --inspect`，把示例 ID 换成待测游戏。此模式从找到窗口后开始等候，只采集 `open.png`，不按键。
2. 对照本轮 `vita3k.log` 的 `Opening file: app0:` 记录和截图。选择能区分当前状态与相邻状态的区域，例如包含按钮高亮和提示文字。切到 VitaPilot 目录运行 `python -B -m vitapilot match "截图绝对路径.png" --box 0.29 0.335 0.71 0.688`，获得归一化选区、16×10 灰度特征和阈值。按实际截图改选区。只在连续两帧都匹配时才继续。检查相邻状态的误差后再选阈值。
3. 在 LunaVita 的 `local/pilot/profiles/<ID>.json` 写一份完整路线。以下示例展示纯文件步骤和视觉步骤。文件名与特征需要按实测替换。可参考 [无存档提示](../pilot/PCSG00696-nosave.json) 的实际特征。纯文件步骤只用于确定的资源事件，菜单选项和确认提示应加视觉检查。

~~~json
[
  {"name":"logo","path":"logo/intro.par","delay":0.5,"press":"start"},
  {"name":"title","box":[0.2,0.3,0.8,0.7],"match":"替换为 match 命令输出的特征","limit":4,"press":"start"}
]
~~~

4. 先用 `--to title` 确认停点。默认移除目标步骤的按键。确认按钮含义后用 `--to title --after 3` 复跑，执行该步的一个指定按键，等待 3 秒后采集 `after.png` 并退出。按此方式逐步添加选项、姓名、正文等停点。默认会根据独立片头视频文件尝试跳过，校准时可加 `--no-media` 禁用。未确认的步骤会等到超时，尽量留下 `stopped.png`。默认总时限 70 秒，可加 `--timeout 120`。
5. 选择路线的优先级依次为 `--profile 文件`、本地完整路线、[LunaVita 内置路线](../pilot/profiles)、VitaPilot 同级项目的路线。仅复用同级路线时，00696 缺少存档槽会追加开场提示识别，00481 的 story 会使用[日版特征](../pilot/PCSG00481-story.json)。本地完整路线需要自己包含这些步骤。确认路线稳定后，再以同样的停点比较功能。

## 三款日版的直接取词回归

运行 [Run-Pilot-Hooks.cmd](../Run-Pilot-Hooks.cmd) 使用 `--builtin` 依次测试 00648、00829 主入口、00459，忽略已保存候选。任一失败，整批返回非零。可只运行其中一项，也可单独跑 00829 备用入口。

~~~powershell
.\Run-Pilot.cmd PCSG00648 --hook --inspect --to third --check-hooks
.\Run-Pilot.cmd PCSG00829 --hook --inspect --to third --check-hooks
.\Run-Pilot.cmd PCSG00829 --hook --hook-alt --inspect --to third --check-hooks
.\Run-Pilot.cmd PCSG00459 --hook --inspect --to third --check-hooks
~~~

- 三款路线都可停在 title、story、second、third。00459 还有 intro，约 32 秒到第一条居中独白。之后等待自动演出进入下方对白框，该游戏默认超时 165 秒。00829 使用默认姓名。00648 和 00829 的路线已指定 MP4 的按键时机，自动关闭额外的片头跳过逻辑。
- 新游戏可用 `--route-only` 单独校准路线，关闭识别和字幕。确认画面后，按 [normalize](../universal_match.py) 归一化已人工核对的原文，对 UTF-8 字节求 SHA-256，将十六进制摘要放到对应步骤的 `text_sha256` 字段。路线文件不含原文或原始截图。
- `--check-hooks` 在目标按键发出前读取同一场景最新的 Hook 事件，核对带摘要的各步，匹配时记录 verified。缺失、空白或不同会停下。只统计 `--min-hooks` 会把系统提示也计入，无法证明正文正确。正文检查允许空译文库，不验证译文。

## 直接取词字幕回归

为每款游戏准备一份只收录开场第一、二句对白的本机 SQLite，第三句留空。用常规原文摘要检查取词，同时检查显示。可按[候选手册](DISCOVERY.md#试跑和保存)改用已验证的候选或加 `--builtin`。

~~~powershell
.\Run-Pilot.cmd PCSG00829 --hook --hook-overlay --to third --check-hooks --check-overlay --db local/universal/PCSG00829/overlay-test.sqlite
.\Run-Pilot.cmd PCSG00459 --hook --hook-overlay --to third --check-hooks --check-overlay --db local/universal/PCSG00459/overlay-test.sqlite
~~~

两帧均通过才推进。命中时检查本句原文摘要、组号、回写的整条中文、模拟器可见日志和截图中的底色、亮字与暗描边。测试脚本在该事件到达 1.6 秒后才允许按键，以免只跳过打字动画。日常显示不等待。未命中时要求已无可见字幕且日文画面与原路线匹配。末句必须未命中。此检查适合中等亮度的纯色遮罩。它不能证明字形无误或画面所有区域都无遮挡，仍需看截图。

本机 1.00 日版、Vita3K 4558，关 OCR，正常推进。00829 已保存的 UTF-8 候选和内置主入口分别通过。00459 内置入口及双候选分别通过，开头居中独白保留日文。两款均显示前两句、第三句回到原画面。00459 初版下沿压到翻页花标，收至 y=497 后复核花标完整。00696 另跑专用检查，六句字幕后转入旁白清屏。未测试长时游玩及快进。

### 隐藏原字回归

前两款沿用两句库，00696 使用连续六句库。保留 F8 的「随字幕」回退，以便发现只显示了纯色遮罩的情况。

~~~powershell
.\Run-Pilot.cmd PCSG00829 --hook --hide-glyphs --check-hooks --check-overlay --no-media --to third --db local/universal/PCSG00829/overlay-test.sqlite
.\Run-Pilot.cmd PCSG00459 --hook --hide-glyphs --check-hooks --check-overlay --no-media --to third --db local/universal/PCSG00459/overlay-test.sqlite
.\Run-Pilot.cmd PCSG00696 --hook --hide-glyphs --to story --check-dialogue --db local/universal/PCSG00696/hook-test.sqlite
~~~

开启 `--hide-glyphs` 时，每句命中还要求同组渲染日志出现 `glyph group … complete true`。`--check-overlay` 核对译文回复、原文字形重复顺序和截图中的明暗笔画，第三句仍须匹配日文原画面。00696 专用检查要求命中时有笔画、无默认色块，转旁白时清屏。最后看截图确认底图、姓名牌、翻页标记和范围外的文字。

日版 1.00、Vita3K 4558、Windows Vulkan 1×、关闭 OCR，三条路线均正常退出。00829 和 00459 各两句成功隐字，第三句无译文恢复日文。00696 连续六句成功隐字，随后转旁白。这三款只测了开场正常推进，逐字显示或换句时偶见短暂闪动。00648 的同页追加和快进另见[序章与第一章](#00648-序章与第一章)。

## 自动定位盲测

把渲染器能看到的信息限制为全屏绘制、当前取词、字形重复顺序和本机译文。四款游戏统一用 `--auto-layout`，不复制历史 F8 配置，不读取对白预设或过去截图，不启用专用分页规则、OCR 或纯色遮罩。测试路线仍用游戏 ID、画面特征和已验证的 Hook 来操作游戏和核验原文。路线的角标和对白框坐标不传给检测器。开发过程中看过这些游戏的绘制数据，未知游戏的泛化能力需要另外验证。

~~~powershell
python -B -X utf8 pilot_layout.py
python -B -X utf8 pilot_layout.py 696 829 459 pages rapid
.\Run-Pilot.cmd PCSG00829 --hook --builtin --auto-layout --to third --check-hooks --check-overlay --no-media --db local/universal/PCSG00829/overlay-test.sqlite
~~~

第一条运行四款六条路线，第二条省略较长的第一章路线，第三条给出单款入口。需要下文的本机小样本库。测试独立于用户设置，每轮另建目录。00648 在已配置好「全て」的隔离副本中可用 `--tsuki-test skip` 和 `--tsuki-test skip-chapter`，分别使用序章和第一章样例库。默认批处理不会修改跳读设置。

新游戏先按本页「给下一款游戏编写路线」校准，再单独核对取词。若已有确认过的取词配置，沿用第三条命令并替换游戏 ID、停点和库路径，去掉 `--builtin`。至少应有一条已翻译的正文，最后一条刻意不翻译。游戏和路线需要片头自动跳过时去掉 `--no-media`。记录首次结果后再做适配。通过时看 `events.jsonl` 的 `layout_checked`，其中每个取词组的矩形均来自本轮渲染日志。仍需复核截图中的头像、姓名、正文位置和翻页符。

### 自动定位实测

以下数据只计本机样例库中的正文停点。首显从取词算到渲染器首次允许显示译文，包含游戏入场动画。完整隐字另查同组 `complete true`，可能晚于首显。两种时间都不能用来推断逐帧无露字。

| 路线 | 画面与日志 | 首显中位数（范围）或逐句耗时 |
| --- | --- | --- |
| 00696 开场 | 6 句中文，第 7 组转入旁白时清除字幕，保留日文 | 48.5 ms（44–148 ms） |
| 00829 开场 | 前两句自动隐字，第三句缺译保留日文 | 82、64 ms |
| 00459 开场 | 前两句自动隐字，第三句缺译保留日文。首句在 1248 ms 时记录到完整隐字 | 449、118 ms |
| 00648 序章，正常确认 | 11 段中文，最多同页 5 段。第 12 段保留日文和同页前两段中文 | 69 ms（48–249 ms） |
| 00648 序章，快速确认 | 同一组 12 段，首末取词相隔 5.91 秒，11 个字幕范围与正常确认一致 | 69 ms（67–248 ms） |
| 00648 R 跳读后停在第 25 段 | 首次显示同页 3 段，再追加到 5 段，第 28 段换页清空译文 | 第 25–27 段依次为 50、100、70 ms |
| 00648 R 跳至第一章后逐句确认 | 15 句中 11 句显示中文，4 句缺译。保留头像、姓名和金边对话框 | 134 ms（84–219 ms） |

修正了入场动画收尾时纵坐标取整引起的一帧闪动。复测首段从 y=34 变到 y=33 时保持可见。R 跳读只核验停点和继续推进后的画面，未逐帧核对跳过的段落。尚未验证长时游玩、竖排、单字或整页图片文字。

### PCSG00611 首次盲测

《絶対迷宮 秘密のおやゆび姫》日版 01.00，Vita3K 4558，隔离环境无原存档。先无按键采样，等到标题选 Start，用默认姓名按 START 决定。接下来四句均为开场旁白，背景依次变化。每一步都核对资源打开事件和连续两帧的画面特征，参见[路线](../pilot/profiles/PCSG00611.json)。

1. **盲排与独立验证**　不传原文参考或固定地址，1062 条观察记录产生 90 组候选。第一名的日文样本四句全对，独立运行却在第一句被空值覆盖。与 [Luna 登记](LUNA-COMPARISON.md#pcsg00611-首次盲测) 一致的 R3 候选本轮排第四，独立核对四句均通过。编号随采样变化，复跑应按报告里的 0x810B5DEA、R3、CP932、plain 选取。保存仅影响本机 01.00。
2. **冻结原算法**　小样库只含前三句。首次严格显示检查在第一句超时。保持同一版本，改用原文画面作为路线检查，四次取词、三次命中、三句均未隐藏或显示字幕。此结果计为显示盲测失败。
3. **扩展后复测**　实测为 P4 图集，20 字节顶点、每字只画一次，中点只有约 3×3 像素。新增[按字形增长确认整批文字](../emulator/vita3k/renderer/src/lunavita_auto.h)后，连续两轮各隐藏 31、19、36 个字形。两轮首显依次为 430、94、98 ms 和 423、77、96 ms，末句均清空字幕并保留原文。保留姓名牌与半透明花纹。渲染器未加游戏 ID、预设区域或纯色遮罩。

首次盲测时使用经复测保存的本机入口。当前日版 01.00 已内置相同的 Luna R3 规则，可以直接复跑。已保存的本机入口优先，若要单独核对内置规则，可在第二条命令添加 `--builtin`。准备 `local/universal/PCSG00611/overlay-test.sqlite`，收录前三句，第四句留空。默认四款批处理不含 00611。要重做候选筛选，参见[候选试跑和保存](DISCOVERY.md#试跑和保存)。

~~~powershell
python -B -X utf8 pilot_layout.py 611
.\Run-Universal-Hook.cmd PCSG00611 --auto-layout --db local/universal/PCSG00611/overlay-test.sqlite
~~~

范围仅限开场旁白普通推进。逐字增长前可能短暂露出日文，瞬间整句显示、角色对白、选项和长时游玩均未验证。

## 00648 序章与第一章

先用 `--inspect` 观察。`--tsuki-test` 在普通路线的停点后继续执行专用步骤。使用日版 1.00 默认剧情、内置取词入口、关闭 OCR。`pages` 和 `rapid` 在确认新游戏后检查前 12 个段落。`chapter` 从第三段起连续确认全屏正文，直到第一章金边对话框出现，约需 8 分钟。识别依据为连续画面、当前 Hook 事件和[第一章原文摘要](../pilot/PCSG00648-dialogue.json)，没有按固定句数盲按。每条最多尝试 5 次，画面不符或事件停滞时停下留图。启动视频和标题之后只用圆圈键，剧情内 Start 是快速保存。

~~~powershell
.\Run-Pilot.cmd PCSG00648 --hook --builtin --to third --tsuki-test chapter --inspect
.\Run-Pilot.cmd PCSG00648 --hook --builtin --to third --tsuki-test chapter --hide-glyphs --db local/universal/PCSG00648/dialogue-test.sqlite
.\Run-Pilot.cmd PCSG00648 --hook --builtin --to yes --tsuki-test pages --hide-glyphs --db local/universal/PCSG00648/page-test.sqlite
.\Run-Pilot.cmd PCSG00648 --hook --builtin --to yes --tsuki-test rapid --hide-glyphs --db local/universal/PCSG00648/page-test.sqlite
~~~

显示回归使用专门的本机样例库。第一章库只收录下方框 15 句中的 11 句，刻意漏掉第 3、6、13、15 句。序章库收录[前 12 段](../pilot/PCSG00648-pages.json)的前 11 段以及第 23–27 段。不要用整本游戏库运行严格检查。日常入口可以用任意兼容库。只观察时不检查译文。

游戏内 R 跳读单独使用以下命令。仅在独立测试环境中使用，先在游戏 Config → その他 → スキップするテキスト 选择「全て」。默认只跳过已读部分。脚本本身不改设置。确认第一段后按 R，按[原文摘要](../pilot/PCSG00648-skip.json)定位同页对白，用 × 取消跳读。落在第 24–27 段后逐句推进到第 28 段，核对同页译段数、目标句完整隐字、缺译换页清空。停点受帧率影响，越界或未推进时停下留图。

~~~powershell
.\Run-Pilot.cmd PCSG00648 --hook --builtin --to yes --tsuki-test skip --hide-glyphs --db local/universal/PCSG00648/page-test.sqlite
.\Run-Pilot.cmd PCSG00648 --hook --builtin --to yes --tsuki-test skip-chapter --hide-glyphs --db local/universal/PCSG00648/dialogue-test.sqlite
~~~

`skip-chapter` 另需保持「スキップモードの解除」的「シーン始め」开启。使用第一章库，在开场和两个已知场景的停点分别核对正文摘要和连续两帧画面，再按 R。第一章出现后执行与 `chapter` 相同的 15 句检查。途中跳过的句子不作为取词完整性样本。

`pages` 每段等至少 2.3 秒，`rapid` 在两帧确认后快速连按，可能在打字动画中截图。两者都检查原文、译文命中集合、最终隐字记录、同页段数和纯色回退。`rapid` 检查的是连续确认键推进，不代表游戏菜单的跳读或模拟器加速。以 `display_checked` 为显示检查通过的标记，`first_ms` 记录取词到渲染器首次允许显示的间隔，包含游戏入场动画。截图还需复核断行、标点、翻页符、头像与姓名。

### 本机复测记录

Windows Vulkan 1×，960×544，日版 1.00，独立 VitaPilot 测试版。初次套用原有方案，在带头像的对白上只触发了纯色遮罩。增加成对绘制识别后，下表每轮命中的 11 条都记录了完整隐字，没有纯色回退。时间从 Hook 到渲染器记录首次显示，包含入场动画，不代表显示器延迟。

| 路线 | 检查点 | 中位数 | 范围 |
|---|---|---:|---:|
| chapter | 下方对话框 15 句，4 句未收录 | 119 ms | 98–252 ms |
| pages | 全屏 12 段，末段未收录 | 67 ms | 53–232 ms |
| rapid 第一次 | 同样 12 段，首末取词相隔 5.78 秒 | 68 ms | 57–216 ms |
| rapid 第二次 | 同样 12 段，首末取词相隔 5.86 秒 | 68 ms | 46–199 ms |
| skip-chapter（补查版） | 三次 R 跳读后检查第一章 15 句，全程 98.5 秒 | 134 ms | 85–267 ms |

复查了第一章长句右端、头像对白和下一句未翻译的截图，另核对了序章五段共存、换页后两段中文与新增日文同屏。此前首句入场、插入注音时曾有瞬间消失，表中两轮快速推进日志只在两次换页时清空。另复跑 00829 的两句中文和缺译恢复通过。

另在隔离副本上验证 R 跳读。初版停在第 25 段时只翻译了最后一段，增加同页补查后在相同停点看到了三段中文，随后追加至四段、五段，第 28 段换页只显示日文。第 25–27 段的首次显示耗时分别为 33、68、69 ms。进入 Config 时原先浮在窗口上的译文已消失，返回剧情时恢复。补查版再跑 rapid，11 条命中全部隐字，首显中位数 68 ms。快速跳过的中间帧不保证每段都显示中文，未逐帧检查全程，未验证长时游玩。

## 判断测试结果

本轮文件位于 `local/pilot/runs/<ID>-<时间>/`。不要提交截图、日志、工作文件、字体和数据库。按顺序查看 `events.jsonl`。

| 事件 | 能确认的内容 |
|---|---|
| matched | 已到达该文件或画面停点 |
| tap | sampled 表示模拟器采到了按键，foreground 表示发键时游戏是否在前台。游戏是否响应要看下一步 |
| hook、lookup | 非空原文条数和查库命中数。按事件序号计数，同一句重复出现可以计多次 |
| verified | 此画面下的直接取词与预先核对过的日文经归一化后一致 |
| subtitle、original | 通用字幕检查分别表示可见译文和原文画面通过。00696 专用检查的 subtitle 表示出现预期正文序号、有效译文回复、渲染器显示记录和深色笔画。纯色模式要求默认遮罩底色，隐字模式要求同组完整隐字记录 |
| cleared | 第七组已转入旁白，有隐藏记录，截图中默认遮罩消失 |
| done、exit | 目标和附加检查完成，退出码应为 0。出现 stopped 即使模拟器正常退出也算测试失败 |

00696 案例只验证正常推进，使用默认开场区域。画面检查不能逐字校对译文、排除所有文字重叠或证明快进表现。需用 `dialogue-1.png` 至 `dialogue-7.png` 复核排版。

## 本机 1.00 日版实测

| 游戏 | 到达 story | 直接取词 | 显示与退出 |
|---|---:|---|---|
| PCSG00648 | 28.31 秒 | 追加式独白三段逐屏核对通过 | 仅观察，34.57 秒正常退出 |
| PCSG00829 | 43.34 秒 | 主入口前三句逐屏核对通过，另有 4 条提示。另跑备用入口核对同样三句 | 仅观察，主入口 48.86 秒正常退出 |
| PCSG00459 | 109.10 秒 | 31.61 秒核对第一条居中独白，自动演出结束后核对下方对白框前三句 | 仅观察，114.86 秒正常退出 |
| PCSG00696 | 22.22 秒 | 6 句正文命中，第 7 组旁白保留日文 | 6 次字幕检查、清屏通过，43.95 秒正常退出 |
| PCSG00481 | 24.15 秒 | 签名和操作提示 2 条均抓到。库中带角色名，旧版精确查库 0 条命中 | 控制台观察，24.86 秒正常退出 |

表中各轮按键均在后台被采样。新增三款由同一批命令顺序运行，关闭 OCR，无译文库，10 个画面与对应文本均匹配。00696 六句从取词到收到译文为 18–31 毫秒，到渲染器允许显示为 80–253 毫秒，包含游戏对话框出现的等待。时间仅代表本机单次运行。00481 另用 `--to signed --after 2.5 --min-hooks 2` 验证了下一屏采样和条数检查。

preview.5 复测时按标题菜单区域校准 00481 的画面特征，选择盲排首位候选后独立启动。签名完成和操作提示均通过姓名清洗查到译文。另用 01183 验证同页追加独白，已翻译的画面改用中文区域确认停点。两次都手动设置了遮罩，详见[预翻译库对照](DISCOVERY.md#预翻译库对照)。
