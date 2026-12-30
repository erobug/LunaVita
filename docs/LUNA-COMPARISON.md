# LunaVita 与 LunaTranslator 功能对照

**优先复用 Luna 的取词规则、文本处理和翻译接口。** 继续由 Vita3K 负责判断画面上哪些字可隐藏、何时清屏以及如何让游戏原生绘制中文。已有 QR 场景字幕能按场景和句子编号获取译文，保留这条快进路径。下文的优先顺序用于开发调查，当前各启动器仍独立运行。

## Vita3K 直接取词兼容目标

以 fork 的 Vita3K 固定登记表为兼容基线。preview.6 新增[登记表和专用读取路径](DISCOVERY.md#luna-登记表)。复核默认分支 vita3k.cpp 与 vita3k_1.cpp，Git blob 为 `a590b833` 与 `187123e2`，与下述 0266c84 一致。字符映射依据 resource/resource.rc（`f8534ffb`）和 engines/mages/readString.cpp（`44ac522d`），详见[来源与改动](../emulator/LUNA-NOTICE.txt)。原版通过 JIT 记录定位入口。LunaVita 在固定版模拟器的客体代码翻译回调中匹配相同的游戏和地址，用受检读取代替宿主指针读取。OCR、自动定位和译文库匹配的结果不能证明直接取词兼容。

## 核查范围

PCSG00921 的分篇启动、登记地址换算和 PCSG00611 的上游验证见[双基底实测](UPSTREAM.md)。

**核查后进展**　[Universal 直接取词实验](UNIVERSAL.md#直接取词实验) 已加入六款 QR 的观察规则，以及 PCSG00696 的三个入口。PCSG00619 已验证默认主角名与多行取词。PCSG00696 普通对白已接入字幕，旁白已实机取到，选项仍待验证。下文表格与建议记录的是接入前的基线。

[VitaPilot 后台回归](PILOT.md) 已复测 PCSG00696 六句正文和转入旁白时的清屏。PCSG00481 日版已取到签名完成和操作提示两条原文。本机 SQLite 对应两条均在引号前带角色名，Hook 读到的正文无此前缀，精确索引未命中。preview.5 的[辅助匹配](DISCOVERY.md#预翻译库对照)在同一游戏复测时两处均显示中文。

- LunaVita 基线为 `universal@5825fae`。本次检查已实现的翻译和显示流程，另列本机临时实验。未重新游玩所有样本。
- 首查 [erobug/LunaTranslator 0266c84][fork]，再对照 [HIllya51/LunaTranslator 7f9a76f][upstream]。两边的 `vita3k.cpp`、`vita3k_1.cpp`、`ocrtext.py`、`ocrtranslationoverlay.py` 和 `premt.py` 对应文件内容一致。以下源码链接固定到 fork 本次版本。
- **登记**指能在源码定位到规则。**回放**指拿已采集的数据检查处理结果。**实机**指在本机模拟器中进入实际场景核对画面。三种证据分开记录。

## Universal 实时翻译

保存的手调入口沿用下述 Luna HTTP 协议。模拟器端负责[确认原文和隔离缓存](UNIVERSAL.md#手调入口的在线翻译)，不向翻译器传递寄存器、入口地址或采样记录。PCSG00611 日版 01.00 选择盲排中的 R3 候选后，以 VitaPilot 和本机模拟接口复测开场四句。前三句完成隐字与字幕显示，末句模拟服务失败时保留原文。此轮没有调用真实翻译商。

核对 fork 的 [servicecollection.py](https://github.com/erobug/LunaTranslator/blob/HEAD/src/LunaTranslator/network/server/servicecollection.py)（blob `9f22edafbc4fe7cdef80fe2db461d5c0a296bf42`）。复用 `/api/list/translator` 读取可用 ID，并通过 `/api/translate` 发送 `text` 和可选的 `id`。Luna 负责翻译器、凭据和服务配置。QR 预取与 Universal 共用[本机 HTTP 客户端](../translator/runtime/luna_api.py)，各自按 GOF 或字幕格式验证输出。Luna 的服务等待翻译完成，[实时客户端](../live_translation.py) 独立于帧循环，避免阻塞本地命中。参见[三种模式](UNIVERSAL.md#实时翻译与离线缓存)和[本机模拟服务实测](PILOT.md#实时翻译回归)。

## 字体效果与自选位

核对 fork 的 [yinying.py](https://github.com/erobug/LunaTranslator/blob/HEAD/src/LunaTranslator/gui/rendertext/textbrowser_imp/yinying.py)（blob `7a2eaf1da0fae8fc4a582019d2f1b1f8762cd9e5`）、同目录 [base.py](https://github.com/erobug/LunaTranslator/blob/HEAD/src/LunaTranslator/gui/rendertext/textbrowser_imp/base.py)（`ea73ae1cfe2730220d4ab10ff0b79fb0a8bf7efa`）和 [textbrowser.py](https://github.com/erobug/LunaTranslator/blob/HEAD/src/LunaTranslator/gui/rendertext/textbrowser.py)（`92e590cb932b1d1832ff28b069e099f7d18ccaf0`）。参考其颜色、模糊范围和强度分开设置、内容未变时复用渲染结果的做法。Luna 的 Qt 阴影使用零偏移，LunaVita 另加有方向的投影。现有 SDL 版直接处理字形透明度，使用 [C++ 合成器](../emulator/vita3k/renderer/src/lunavita_effects.h)，窗口和旧字幕图片使用 [Pillow](../text_style.py)，两者的模糊边缘会有差异。

VitaPilot 实测 PCSG00611 开场自动定位字幕，第一句停留时从默认字体切到本机楷体并更改三层颜色，前三句隐字、第四句缺译保留原文。另验证 F8 能把游戏 ID 和模式传给编辑器。PCSG00481 默认姓名确认后，内嵌中文的 28×30 P8 字形按游戏提供的行距取样，启用和关闭效果时保留原生绘制。同一处的 QR 透明字幕也能不翻页切换自选字体与效果。PCSG01183 的 37 句测试库仅做离线图片生成、换效果失效和复用验证。未逐款测试全部字库、缩放、特效过场和快进。

## 无固定规则时的入口搜索

普通版也可[自动搜索 Hook](GUIDE.md#自动搜索-hook)。玩家在本机推进几句后，程序对采样记录分段、排列候选，允许用日文片段筛选各段留存的原文。筛选只处理这一轮已有的样本。保留 VitaPilot 的独立路线复测流程。PCSG00829 和 PCSG01183 的结果见[本机验证](DISCOVERY.md#本机验证)。

核对 fork 的 [hookfinder.cc](https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/hookfinder.cc#L269-L307)，默认分支文件与 0266c84 相同。Luna 的 JIT 搜索检查模拟器参数、记录地址和样本，并另有按已知文字搜索的路径。LunaVita 复用检查参数和对照文本的思路，利用自己的模拟器测试构建，在游戏主程序常见的函数入口检查 R0 至 R3。VitaPilot 提供按键前的画面边界，用来剔除预读、过时文本和高频杂项。详见[实现范围与验证结果](DISCOVERY.md)。

## 原字隐藏

复核 fork 默认分支的[覆盖绘制][paint]和[内嵌回调][embed]，Git blob 分别为 `4e8d3cae905ff793d2672a8038e5a315c484b860` 和 `0d9d8b329188637542802146ada3147fd9006b9f`。前者按文字块铺底，后者向支持内嵌的取词点回送译文。两者都没有 Vita 的绘制批次信息。LunaVita 沿用整句取词和译文回复，在固定版 Vita3K 070ebb2f 的 [scene.cpp](https://github.com/Vita3K/Vita3K/blob/070ebb2fcf1a4625f557e35760b0e17b8b1a1f7f/vita3k/renderer/src/scene.cpp) 利用现有的 `skip_color_output`，只抑制选中的图集四边形颜色写入。检测和回退见[使用说明](UNIVERSAL.md#优先隐藏原字)。

### 全屏自动定位

复查 fork 默认分支的[文字块绘制][paint]和[译文回送][embed]，两者的 Git blob 仍与上节相同。沿用按文字块排版和无译文时保留原文的做法。模拟器从 GXM 顶点直接获得字形坐标，复用现有三种顶点布局和成对绘制的解码，独立测量行、字间距和文本区域。自动模式不调用 OCR、不引用游戏排版预设。取词仍按游戏配置，验证范围见[显示盲测](PILOT.md#自动定位盲测)。

### 00648 的同页追加与快进

沿用上面核对的 fork 版本。Luna 的[多来源合句][multi]可以等待多条输入，[覆盖绘制][paint]按文字块排版。00648 每次取到的是当前完整段落，无法从时间间隔推断上一段还在不在屏幕上。因此沿用 [R2 取词点][tsuki] 和逐段精确查库，用 Vita3K 每帧的原始纹理坐标、字形序列和行距判断是否追加，未按时间拼接。普通对白的引号外伸、段间合批和注音插入都在原始绘制记录中复查。测试流程见 [VitaPilot](PILOT.md#00648-序章与第一章)。

R 跳读时，数个段落可能在同一帧连续到达。仅保留最新一句会让仍在同页的前几段失去译文。00648 的隐字模式随当前事件带上最多 11 个相邻段落，逐段查库。渲染器从最新段向上核对当前画面的段落边界与完整字形序列，遇到不符就停。这样不需要等待合句，也不会在快进结束后播放积压字幕。控制台仍然只报告观察到的最新事件。

## 候选保存和字幕显示

复核 fork 默认分支 [texthook.py](https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/LunaTranslator/textio/textsource/texthook.py#L449-L485) 的游戏配置与自动选取（blob `0d9d8b329188637542802146ada3147fd9006b9f`），以及 [ocrtranslationoverlay.py][receive] 的过期结果处理（blob `4e8d3cae905ff793d2672a8038e5a315c484b860`）。LunaVita 使用游戏 ID 和 APP_VER 索引本机配置。在模拟器内按选定入口读取客体参数。试跑候选时停用专用入口，手调偏好与复测记录分开保存，不引入外部注入或可执行脚本。

对白框定位复用 VitaPilot 原文画面。按文本和选区变化更新组号，拒绝旧回复。相邻重复事件只合并控制台输出，每组仍独立查库和回复。单独验证了 00829 和 00459 的[下方字幕](PILOT.md#直接取词字幕回归)。纯色遮罩无法还原有纹理的背景，00648 的全屏页和普通对白另见[成对字形与同页追加](UNIVERSAL.md#00648-的同页追加和普通对白)。

## PCSG00611 首次盲测

**当前入口**　首次独立复测通过后，已将第一处做成 [01.00 专用预设](../hook_profiles.py)。无需复制本机验证记录。再次使用 VitaPilot 关闭 OCR、跳过本机记录，固定同一入口和 CP932，手动指定 R3 时四句均通过原文摘要检查，改为 R2 后四句都没有有效文本。未纳入未经验证的 R5。其他游戏可通过[试跑窗口](DISCOVERY.md#在启动器里试跑)选择已登记入口或本机探测候选，调整 R0–R3 并对照原文。

复核 fork 默认分支 [Vita3K 表第一处](https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/emulators/vita3k_1.cpp#L1258-L1259)和[第二处](https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/emulators/vita3k_1.cpp#L1407-L1410)。表的 Git blob 为 `187123e23e6a3080d0fe237774da9c49b546af1a`，[读取参数][select]与[地址换算][jit]所在文件为 `a590b8335149f7cbe7409f071ef5f4cdf9448f4e`。两处都是默认 CP932 字符串，无自定义读取、过滤或偏移，也未标版本。第一处 0x800B9DEA、R3 对应本机 4558 的 0x810B5DEA。第二处 0x8003F554、R5 与前一行 PCSG01221 地址相同，本次 R0–R3 探测未验证 R5。按日文标题另查 fork，未找到可复用的跨平台规则。

日版 01.00 开场四句旁白盲排时，第一名和表中第一处均取得四句相同日文。第一名 0x81109530 在直接读取时还有文件名和空值，第一句停点已被覆盖。改选与 Luna 一致的候选后，独立进程四次取词均与画面核对通过，保存为本机配置。仅在探测时筛掉非日文字节会高估部分候选的实时可靠性。继续要求独立复测再保存。显示结果见[新游戏盲测](PILOT.md#pcsg00611-首次盲测)。

## 新增三款日版的取词实测

核对 fork 默认分支的 [Vita 表][table]，文件与 0266c84 的 Git blob 相同（187123e23e6a3080d0fe237774da9c49b546af1a）。下表为 APP_VER 01.00、Vita3K 4558、关闭 OCR 时的结果。规则中 PC 沿用 Luna 表的表示方式，编译时加 0xFFC000 得到本构建的客体 PC。下表记录只开观察模式时的取词结果。

| 游戏 | 取词依据 | 实测结果 |
|---|---|---|
| PCSG00648 | [表中对白入口][tsuki] 0x8002AEFA，R2，CP932，无自定义过滤器 | 从全屏序章到第一章普通对白仍用同一入口，角色名另绘。原文保留注音标记，只有显示校验去掉读音。 |
| PCSG00829 | [两个入口][kenka] 都取 R0 的 UTF-16LE。0x80009722 参考 [FPCSG00839][kenka-main] 去除等待、颜色和换行控制码，0x800086C0 参考 [PCSG00829][kenka-alt] 处理换行、标签和重复。 | 主入口还会读出系统和姓名提示，备用入口本轮仅见三句正文。两者正文均通过。同一时间只选一个，避免争用最新事件。Luna 已注明备用入口可能缺少部分文本。 |
| PCSG00459 | 表中没有该 ID。由本机画面核对找到居中独白 0x8000A33C（R3）、下方对白 0x8008ECCC（R1）。两者均按 CP932 读取。 | 第一处单独使用时，进入下方对白框仍保留上一条独白。加入第二处后，首条居中独白与对白框前三句逐屏核对通过。 |

00459 的半角片假名处理借鉴 [同表其他游戏的 remapkatakana 用法][kana]，只转换半角片假名及其标点，保留全角片假名。预读脚本时成批出现的后续台词未作为当前文本。独白入口还会产生空值及非文本参数，先检查字节边界和字符范围再发布。控制台合并 500 毫秒内的相邻相同文本。此项可能合并快进时原本重复的台词。其他场景、姓名、注音、历史回看及快进均待验证。

复现方法和按画面核对结果的方式见 [三款日版回归](PILOT.md#三款日版的直接取词回归)。现有证据能区分读取参数、编码与排版差异，尚不足以确认三款游戏全部使用互不相同的引擎。

[tsuki]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/emulators/vita3k_1.cpp#L1325-L1326
[kenka]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/emulators/vita3k_1.cpp#L1311-L1313
[kenka-main]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/emulators/vita3k_1.cpp#L223-L235
[kenka-alt]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/emulators/vita3k_1.cpp#L792-L803
[kana]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/emulators/vita3k_1.cpp#L859-L890

## 八款样本的 Vita3K 取词入口

[注册表][table] 的有效初始化行共 329 条，包含 189 个不同的游戏 ID，其中 188 个以 PCSG 开头，另有 PCSB00985。按源文件里的 ID 去重计数，含一行多 ID。**这些数字不能用作支持率。** 本项目八款样本中有七款登记，共十条规则。

| 样本 | fork 中的规则 | LunaVita 已有证据与缺口 |
|---|---|---|
| PCSG00614 Alice | [2 条][alice]，UTF-8，参数 1，整串及换行过滤，其中一条标注手动解压 | 曾做独立取词实验。原生回填、场景字幕、Universal 均有画面样本。两个地址需分开核实版本。 |
| PCSG00619 源氏恋絵巻 | [1 条][genji]，UTF-8，参数 1 | 原生、场景字幕和 Universal 已抽样。此 Hook 尚待单独对照。 |
| PCSG00481 Crimson Empire | [1 条][crimson]，UTF-8，参数 1，换行过滤 | 有原生会话与场景字幕回放。未验证该 Hook。 |
| PCSG00526 Peter Pan | [1 条][peter]，UTF-8，参数 1 | 有原生会话回放。未验证该 Hook。 |
| PCSG00561 十二点的钟与灰姑娘 | [1 条][twelve]，UTF-8，参数 1，换行过滤 | 有原生会话与场景字幕回放。选项缺译不能由正文 Hook 解决。 |
| PCSG00580 魔法使与主人 | [1 条][magic]，UTF-8，参数 1，换行过滤 | 有原生会话回放。未验证该 Hook。 |
| PCSG00696 アンジェリーク ルトゥール | [3 条][angel]，默认 CP932，正文参数 1、0，选项参数 0，共用[过滤器][angel-filter] | 独立版 `text1` 实机读到开场三句。`text2` 和选项未验证。画面 OCR 另有两句显示样本。 |
| PCSG01183 Memories Off | 表内未找到该 ID。[PC 版 MAGES][mages-pc] 在未测试注释中提到同名游戏。[Vita 版另一款游戏][mages-vita] 调用了 MAGES 解码器 | 保留 [MPK 与字库解析](MPK.md)、[标记字幕](SUBTITLES.md) 和 [Universal](UNIVERSAL.md)。其他游戏的字表和地址需另验。 |

**登记表的两个陷阱**

1. [地址换算][jit] 依赖模拟器版本和宿主环境。[参数读取][args] 使用模拟寄存器与客体地址。表中地址不可当成本机通用地址。六款 QR 共用 UTF-8 和参数 1 这一特征，但位置和过滤器各异。
2. 表内只有 326 个不同地址。[加载器][loader] 以地址为键执行 `emplace`，随后才[核对游戏 ID][select]。[一处跨游戏重址][collision]，另有[两处同游戏重址][versions]，后两处连编码或参数都不同。建立本地索引时应保留同址候选，按游戏、版本和规则筛选，歧义时停用该点。未在冲突游戏中实测影响。

## 数据从哪里来，怎么查库

| 功能 | LunaTranslator 的做法 | LunaVita 现状与决定 |
|---|---|---|
| 识别游戏与选择来源 | [按游戏切换配置][game]，支持[选择、排序及合并多个 Hook][multi] | [启动器](../launch_qr.py) 和 F8 按游戏保存配置。Universal 可按区域识别，或在 [Hook 试跑](DISCOVERY.md#在启动器里试跑) 中选入口、寄存器和解码方式。尚未提供正文、姓名、选项的独立分流设置。 |
| 直接取词 | [Vita3K 适配][select] 指定编码、参数、偏移、读取及过滤函数，部分标题逐字或自定义解码 | [通用取词](CAPTURE.md) 观察 HLE 字符串和 PGF 请求。常规启动器尚未接入该表。先验证完整字符串规则，再按需处理自定义解码器。 |
| 合句、去重与等待 | [LunaHost][threads] 按文本流缓冲，整串有快速提交条件。[选择多个来源时][multi] 另有收集窗口 | [Streams](../text_core.py) 按线程、接口及编码分组，默认等 220 ms，跨来源按文本去重 1.8 s。Universal 的 0–200 ms 控制画面稳定时间。已验证一次到齐的正文可以单独测试立即提交，快进时应防止误删相邻同文。 |
| 清洗与查找键 | [主流程][pipeline] 保存原文，再按[游戏设置与顺序][post] 执行去重、换行、替换与 Unicode 处理 | [Capture](../capture.py)、[QR](../translator/engine/ce_pretrans.py) 和 [Universal](../universal_match.py) 的空白与标点规则不同。应保留原文，先精确查找，再尝试有明确边界的归一化，冲突不猜。见下方回放。 |
| 采集建库 | [数据源基类][sql] 用队列维护 `artificialtrans`，区分 `origin`、`source` 及多引擎 `machineTrans` | [MAGES](../mages.py) 可建立同结构库，脚本位置和 OCR 观测分表。通用取词只留下本机记录。将来可复用这一分层，把未确认的 OCR 留在观测表。 |
| 预翻译 | [premt.py][premt] 读取 SQLite，支持精确、相似度及引擎筛选。[rengong.py][json] 处理独立 JSON，支持分行查找 | Universal 支持 `machineTrans.rengong`、单一 `Flamecho` 及指定引擎。复核 fork 默认分支 premt.py（Git blob `e0e7522`）与 rengong.py（`223382b`），沿用优先整段、分句必须全部有译文的策略。实时画面按半句建立索引，避免逐帧扫描整库。QR 有姓名与变量处理，GXM 有字形重复规律及次优候选检查。保留这些限制，尤其是短句及遮字场景。 |
| 缺译补全 | [翻译服务][api] 接受 `text` 和可选 `id`，等待结果。另有 [OCR][ocr-api]、[文本输入和输出][io-api] | [QR 准备阶段](../translator/qr_runtime.py) 可选批量补译，Universal 可选实时补译。默认离线，优先人工译文，工作库独立。 |

## 如何识别、遮字与显示

| 功能 | LunaTranslator 的做法 | LunaVita 现状与决定 |
|---|---|---|
| OCR 选区与稳定性 | [可选周期或图像分析][stable]，分析模式分别比较前一帧、上次识别图像和文本变化，并支持[多个选区][regions] | [画面模式](../emulator/vita3k/renderer/src/lunavita_universal.h) 在叠字前采样，一个矩形，间隔至少 120 ms，比较灰度变化。可对照测试动态背景、逐字动画和整句快进。0 ms 仅取消稳定等待。 |
| 文字坐标 | [Windows OCR][winocr] 返回文本及边界，[区域处理][boxes] 可保留各块四角坐标 | [识别程序](../emulator/universal_ocr.cpp) 只输出拼接文本。要按文字块遮挡，应先保留坐标，并把缩放、白边和选区偏移换算回 960 × 544。GXM 已有字形坐标时直接沿用。 |
| 遮字与字幕布局 | [原地覆盖][paint] 可按块先画背景再绘字，适配字号，支持旋转。[显示选项][fonts] 区分原文和译文 | [F8](UNIVERSAL.md) 支持取色、拖动和缩放遮罩，字幕与遮罩独立。[字幕画布](../emulator/vita3k/renderer/src/lunavita_qr_canvas.h) 已按字宽分行。可借鉴按块适配，避免整框挡住姓名、头像及翻页符号。 |
| 防止旧译文和自识别 | [选区版本与块编号][revision] 绑定请求，[接收时检查版本][receive]，截图时[排除自身覆盖层][exclude] | Universal 已在叠加前读原画面，校验帧序号、绘制编号并超时恢复。若接入异步 Hook 或多选区，需另绑定游戏会话、区域及对白序号，换页或隐藏对话框立即失效。 |
| 原生回填 | [通用嵌入回调][embed] 有译文检查、换行等处理。[宿主入口][gate] 要求 `EMBED_ABLE`。本次 Vita 表中未见此标志 | [QR 虚拟会话](../translator/docs/RUNTIME.md) 和 [MAGES](MPK.md) 自行处理脚本、变长读取及字库。保留原路线。Hook 能读出字符串并不能证明有安全的回写空间或相应中文字形。 |
| 原文显隐和字体 | OCR 背景覆盖属于图像合成。通用字体选项作用于 Luna 自己绘制的文字 | [QR 场景标记](QR-SUBTITLES.md)、[MAGES 字槽标记](SUBTITLES.md)、GXM 指定绘制跳过都依赖模拟器。独立字体窗口可选本机路径，原生 QR 字库重启生效，透明字幕可即时切换预载字体。保留三者，未知绘制走手调遮罩。 |

## PCSG00696 回放

游戏 1.00，Vita3K 0.2.1 4558。通用 HLE 对照与临时专用版都关闭 OCR，不加载汉化会话。前者 140 次调用、0 条候选。后者按 `text1` 参数读取并以 CP932 解码，连续三条与画面对应，第三条包含三行。只验证了取词点，未验证专用过滤器的所有特殊符号，也未把它接入 Universal。

同一份私有日志与只含前两句的测试库，分别运行现有查找逻辑。第三句作为未收录对照。

| 比对方式 | 第一句（两行） | 第二句 | 第三句 |
|---|---|---|---|
| 原字符串逐字比较 | 未命中 | 未命中 | 未命中 |
| `Streams` → `Lookup.get` | 未命中 | 命中 | 未命中 |
| QR 的 `_norm_src` 比较 | 命中 | 命中 | 未命中 |
| Universal 的 `Index.exact.get(normalize(原文))` 或 `screen_key` 索引 | 命中 | 命中 | 未命中 |

原因是原文含行末全角空格。普通取词将连续空白合并为一个半角空格，第一句两行之间仍留空格。QR 和 Universal 会移除该处空白。这里仅比较查找键，未运行 OCR 或渲染器。复测时可用合成输入 `あいう\u3000\nえお\u3000` 与无空白键 `あいうえお`，再加一对去空白后同键但译文不同的记录检查歧义。

## 下次开发的核查顺序

1. 按 [开发流程](../AGENTS.md) 先定位 fork 的文件、函数和版本。新游戏在 [Vita 表][table] 搜索带引号的完整 ID，同时看函数定义和注册行。需要复核统计时，仅统计 `emfunctionhooks_1[]` 初始化体内以 `{0x` 开头的有效行，展开每行所有带引号的游戏 ID，地址按数值另行去重。
2. 决定复用哪一层。先看能否直接使用公开接口或文件格式，再考虑移植规则。只有取词点时，另找显示位置和清屏信号。没有登记时继续测试现有引擎入口、GXM 和画面 OCR。
3. 对照验证有库命中、未命中、重复句、快进、隐藏对话框与回看。记录首句到字幕的时间、错误遮挡和过期回复。对照样本和未确认项写到对应模式文档，不提交游戏原文。

**建议的下一次实验**

先把 00696 已验证的整句送入现有离线索引，以 F8 选区定位。优先验证关闭对话框时字幕能否及时消失，再比较同场景画面 OCR 的延迟。通过后再扩大到 QR 的 UTF-8 规则。这个实验尚未实施。

[fork]: https://github.com/erobug/LunaTranslator/tree/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b
[upstream]: https://github.com/HIllya51/LunaTranslator/tree/7f9a76feda9679c67e60897f713ada017d214dc9
[table]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/emulators/vita3k_1.cpp#L1173-L1706
[alice]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/emulators/vita3k_1.cpp#L1496-L1498
[genji]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/emulators/vita3k_1.cpp#L1448-L1449
[crimson]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/emulators/vita3k_1.cpp#L1676-L1677
[peter]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/emulators/vita3k_1.cpp#L1670-L1671
[twelve]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/emulators/vita3k_1.cpp#L1494-L1495
[magic]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/emulators/vita3k_1.cpp#L1499-L1500
[angel]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/emulators/vita3k_1.cpp#L1321-L1324
[angel-filter]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/emulators/vita3k_1.cpp#L364-L372
[mages-pc]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/engines/mages/mages.cpp#L128-L151
[mages-vita]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/emulators/vita3k_1.cpp#L1062-L1065
[jit]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/emulators/vita3k.cpp#L185-L221
[args]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/emulators/emujitarg.hpp#L409-L444
[loader]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/emulators/vita3k_1.cpp#L1701-L1707
[select]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/emulators/vita3k.cpp#L141-L164
[collision]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/emulators/vita3k_1.cpp#L1407-L1410
[versions]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/emulators/vita3k_1.cpp#L1458-L1475
[game]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/LunaTranslator/textio/textsource/texthook.py#L348-L358
[multi]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/LunaTranslator/textio/textsource/texthook.py#L827-L865
[threads]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHost/textthread.cpp#L104-L217
[pipeline]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/LunaTranslator/LunaTranslator.py#L647-L678
[post]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/LunaTranslator/myutils/post.py#L324-L379
[sql]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/LunaTranslator/textio/textsource/textsourcebase.py#L134-L187
[premt]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/LunaTranslator/translator/premt.py#L61-L110
[json]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/LunaTranslator/translator/rengong.py#L97-L139
[api]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/LunaTranslator/network/server/servicecollection.py#L190-L226
[ocr-api]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/LunaTranslator/network/server/servicecollection.py#L149-L165
[io-api]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/LunaTranslator/network/server/servicecollection.py#L346-L402
[stable]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/LunaTranslator/textio/textsource/ocrtext.py#L231-L291
[regions]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/LunaTranslator/textio/textsource/ocrtext.py#L418-L422
[winocr]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/LunaTranslator/ocrengines/windowsocr.py#L13-L44
[boxes]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/LunaTranslator/textio/textsource/ocrtext.py#L123-L144
[paint]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/LunaTranslator/gui/ocrtranslationoverlay.py#L696-L750
[fonts]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/LunaTranslator/gui/setting/display_text.py#L493-L606
[revision]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/LunaTranslator/gui/ocrtranslationoverlay.py#L29-L82
[receive]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/LunaTranslator/gui/ocrtranslationoverlay.py#L438-L471
[exclude]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/LunaTranslator/textio/textsource/ocrtext.py#L74-L110
[embed]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/LunaTranslator/textio/textsource/texthook.py#L622-L668
[gate]: https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHost/host.cpp#L125-L143
