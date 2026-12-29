# Vita3K 接入 LunaTranslator 的可行性评估

**建议立项验证 Alice（PCSG00614）的主线对白。** 将取句与回填放进 Vita3K，优先使用 Alice 已有译文。LunaTranslator 独立运行，负责缓存未命中的翻译。先用 2–5 人日验证一条等长短句能否在原生对话框中稳定显示。若游戏只提供逐字输出，或完整字符串仅用于历史记录，应转向更早的脚本加载或解析阶段。

本次检查了源码、原版备份及本地补丁产物，未启动游戏、注入进程或测试翻译服务。文中的覆盖率来自离线资源，工期是以一名熟悉 C++、Python 和 Vita3K 的开发者在 Windows x64 上工作的工程估计。

## 现有项目能提供什么

| 项目及核对版本 | 可以直接利用的部分 | 尚需验证的部分 |
|---|---|---|
| [erobug/LunaTranslator 0266c84](https://github.com/erobug/LunaTranslator/tree/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b) | Alice 取句规则、HTTP 翻译接口、已有翻译器配置 | 取句点是否在主对话框排版之前，返回的是否为完整、可修改的字符串 |
| [erobug/Vita3K master 1cc3d4b1a](https://github.com/erobug/Vita3K/tree/1cc3d4b1a40b53f163f4c6537cdce3c8b868d44b) | 按游戏、版本及模块识别，编译时插入运行时回调，检查和访问客体内存 | 游戏实际加载位置、缓冲区容量及存活时间、重定向参数的时机 |
| [Alice_PSV_CN_Patch a6d14ee](https://github.com/erobug/Alice_PSV_CN_Patch/tree/a6d14ee7ac575b99eaf85c32dd7f920faed3b0a0) | 预翻译匹配、宏与断行、字形、脚本容量表、资源校验 | 在线译文的缺字、主角改名、选项和历史记录的独立路径 |

Vita3K 本地当前分支是 `pr1-own@070ebb2fc`，和 fork 的远端 master 不同。建议从能稳定运行原版 Alice 的版本开独立分支。下文的内存接口以 fork 的 master 为准。先测原版对照组，避免把已有游戏回归计为翻译故障。

### Luna 已经能定位到哪一层

- [vita3k_1.cpp 第 1496–1498 行](https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/emulators/vita3k_1.cpp#L1496-L1498) 有两条 PCSG00614 记录，表内地址为 `0x8100F0CA`（注释为“手动解压”）与 `0x8001290A`，均为 `FULL_STRING | CODEC_UTF8`、参数索引 1，带换行过滤。两条都未启用嵌入标记。[地址匹配代码](https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/emulators/vita3k.cpp#L185-L221) 依赖宿主 JIT 特征与版本偏移。表内地址只能用于定位，不能当成当前版本的写入地址。
- [emujitarg.hpp](https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/emulators/emujitarg.hpp#L409-L444) 从模拟寄存器数组取值再换算地址。可优先检查客体 R1 所指内容，确认实际寄存器语义、原始换行、长度单位及调用方。源码里的 UTF-8 标记和磁盘 KS 的 CP932 可以同时成立。
- [texthook.cc 第 278–282 行](https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/texthook.cc#L278-L282) 让地址变量指向局部副本。[通用新建与覆盖逻辑](https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/texthook.cc#L394-L425) 分配的是宿主内存或按原长度处理。仅打开嵌入标志无法把新字符串有效传回模拟的 ARM 程序。
- [服务接口](https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/LunaTranslator/network/server/servicecollection.py#L190-L226) 提供 `/api/translate`，查询参数为 `text` 和可选翻译器 `id`。它会等待翻译完成，调用端必须处理超时、空结果和错误。现有 [TCP 服务](https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/LunaTranslator/network/server/tcpservice.py#L401-L405) 绑定全部 IPv4 接口。本机集成建议仅监听回环地址，限制请求并发，关闭包含原文的访问日志，在线翻译由用户主动启用。

### Vita3K 中的接入位置

1. 在 [interface.cpp](https://github.com/erobug/Vita3K/blob/1cc3d4b1a40b53f163f4c6537cdce3c8b868d44b/vita3k/interface.cpp#L578-L596) 取得游戏 ID、版本、模块 NID，绑定验证过的段偏移、ARM/Thumb 模式和文本规则。版本不符时关闭替换。现有 XML 补丁在加载时写入固定数据，不能按句处理。
2. 在 [dynarmic_cpu.cpp](https://github.com/erobug/Vita3K/blob/1cc3d4b1a40b53f163f4c6537cdce3c8b868d44b/vita3k/cpu/src/dynarmic_cpu.cpp#L117-L131) 参考已有跟踪实现。`PreCodeTranslationHook` 在编译阶段执行，只为目标指令生成运行时回调。在回调里取得所需参数，避免给所有指令和所有读写增加开销。翻译功能初版在启动前选择，避免运行时切换后旧编译块失效问题。
3. 在模拟游戏线程确认该对象仍属于本句、没有共享写入风险，检查对象容量、终止符和整段可写性，再用 [客体内存接口](https://github.com/erobug/Vita3K/blob/1cc3d4b1a40b53f163f4c6537cdce3c8b868d44b/vita3k/mem/include/mem/functions.h#L60-L79) 操作。页面可写不代表字符串有足够容量，`copy_to_guest` 还可能部分写入。容量未知就保留原文。
4. 长句优先复用游戏自身的字符串构造或复制流程。若需另分配客体缓冲区，必须同步更新长度、容量和引用寿命，并验证保存、回看和释放行为。Dynarmic 的 `CallHostFunction` 没有返回值，不能假定回调里写寄存器就会改变优化后代码的输入。可选择更早的对象构造点，或在明确退出编译块后恢复执行。

## 本地数据能说明什么

读取 Alice 的 `backup_original` 与 `DATA`，按 QPI 索引及正文序号对齐 654 个脚本。对照 `reports/transport-map.json` 还原借位字形后，646 个有预期结果的脚本逐一符合 `expected-translations.json`。本地生成物和原版资源不随 Git 仓库分发。

| 检查 | 结果 | 对设计的影响 |
|---|---:|---|
| 既有预翻译报告中的正文匹配 | 88,809 / 88,824 | 可优先本地查表，在线请求用于缺失内容或新译文 |
| 同一报告中的选择项匹配 | 701 / 758 | 选项单独处理，只替换显示词，保持跳转和条件原样 |
| 含标签、换行的 CP932 正文变长 | 4,958 / 88,824 | 修改脚本层时不能一律覆盖原位置 |
| 排除姓名宏并按补丁规则清理后的 UTF-8 正文变长 | 5,612 / 86,734 | 即使运行时持有纯 UTF-8 正文，也必须为长句设计方案。这是离线估算 |
| 本次所需字符在原版 28px 和 42px 正文字库中的覆盖 | 2,066 / 3,233 | 即使 UTF-8 编码正确，也可能缺字 |
| 补丁 GOF 字库实际覆盖 | 18 套各 3,233 / 3,233 | 1,167 个借位与对应 Unicode 字形一致，未涵盖任意在线新字 |

首轮本地短句候选索引（未随仓库分发） 包含 447 个脚本中的 1,506 个位置，均为不同于原文的译文。去除首尾空白后正文为 4–14 个字符，无脚本标签，原译字符数和 UTF-8 字节数均相同，译文所用字符在原版四个系列的 28px 和 42px 字库均有记录。索引不含台词。按 `qpi_index` 和从 0 开始的 `message_ordinal_0based` 查找，脚本名供辅助识别。未验证位置是否在当前路线可达。运行时要重新核对真实文本和长度。

## 最小验证和迭代顺序

**第一步，证明回填能影响当前主对话框。** 保留原版 KS 和 GOF，关闭联网。选一个现有存档附近的候选位置，先只读比较该句在取词点、首次显示和历史记录出现的顺序。再尝试等长替换。验证同一句在正常播放、读档重进、快进、回看时的行为，关掉功能后恢复原文。若只改到日志或历史文本，追溯更早的处理点。若无法在同一帧排版前截获完整文本，暂停扩大适配范围。

**第二步，验证字体与长句。** 保留日文 KS，通过只读资源覆盖提供配套 GOF.QPI 和 GOF.QPK。测试一个原版缺字和一条明显变长的译文。若是解码后的 Unicode 文本，直接使用对应中文字形。若是 CP932 输入层，采用相同构建的借位表。复用 [ce_pretrans.py](../translator/engine/ce_pretrans.py)、[ce_layout.py](../translator/engine/ce_layout.py) 和 [ce_gof.py](../translator/engine/ce_gof.py) 的离线处理。普通正文以 640px、4 行为基准，强调正文 3 行。按真实接入层决定输出换行符还是脚本标签。测试主角改名、分支选项、重复句、切场景和语音同步。

**第三步，接入 Luna。** 在场景加载时预取可能出现的对白，用版本、脚本、序号及原文做校验。若运行时缺少序号，先仅使用能唯一确定译文的文本及说话人组合。游戏线程只查本地缓存，后台任务只处理文本副本。未命中时保留原文，迟到的结果只更新缓存。切换存档、游戏和语言后作废旧请求。完全未知的新句若要求首见即显译文，需要在展示前等待或支持当前句重排。

**备选路线。** 若始终找不到可靠的显示前对象，改为按场景预处理，向 Vita3K 提供成对的虚拟 KS.QPI 和 KS.QPK，按 [ce_akb.py](../translator/engine/ce_akb.py) 重建索引和容量。打开、文件大小、偏移和分块读取须一致。这能保留原文件并在场景加载时生效，不能立刻修改已排版的一句。TGA 图片文字仍按原补丁单独处理。

## 工期与发布边界

以下为累计人日，包含基本回归测试，假设定位成功、有可重复存档和可构建版本。

| 目标 | 累计投入 | 主要不确定性 |
|---|---:|---|
| 原版游戏内显示一条等长替换 | 2–5 人日 | 取词点能否影响本句 |
| Alice 主对白可用，配套字库、预翻译查表、长句与回退 | 10–20 人日 | 对象所有权、排版和扩容 |
| 可日常使用，含 Luna 预取、姓名、选项、回看和读档验证 | 20–40 人日 | 不同显示路径与缓存一致性 |

若首周仍只能取词，先重新评估接入层。对同类 QuinRose 游戏可复用框架，每个游戏仍要验证文本位置、编码、字库和版本。没有足够证据估算跨引擎的通用实现。

发布前核对授权。Luna 仓库附 GPLv3，Vita3K 核心文件声明 GPLv2 或更高版本，Alice 项目使用 NCRSL 1.0。建议分开维护与分发，Alice 工具负责用户本地生成数据，避免把受非商业限制的源码直接合入 GPL 构建。若复用源码，需另行确认权利和许可。
