# 通用取词与新游戏检测

三个入口分开运行。它们都不会把游戏文本发给在线翻译器。关闭一个测试窗口后再打开另一个。

## 新的 QuinRose 游戏

把日版游戏目录或 DATA 文件夹拖到 [Probe-QR.cmd](../Probe-QR.cmd) 上。也可双击，再把路径拖入命令窗口，回车。脚本只取 KS 和 GOF 两对 QPI/QPK 的副本，不需要安装游戏或提供翻译库。

1. 从容器结构、脚本目录、CP932 解码和字库头部检查格式，核对 AKB 文件数和有效 QPI 记录。测试流程不读取标题 ID、游戏配置表、存档或授权。
2. 对每个符合条件的脚本，在第一条可用正文前插入一段变长测试标记。计算脚本容量和索引，再用临时编号 LVTEST000 生成只供回放的会话。临时目录在测试后清理。
3. 由 C++ 回放器验证场景首次组装、校验和、解压和随机分段读取。输出中 native_replay 的 composed 应与 test_scenes 一致，并出现 split_reads=OK。

运行 `python -B -X utf8 translator/probe_qr.py "游戏目录" --inspect-only` 可跳过重建及原生回放。当前只测试可直接读取的本机资源，缺文件、版本差异或超过探测器容量限制都可能导致检测失败。工具不检查游戏是否之前打过补丁。为了避免误判，请用日版原始资源。

### 已有样本的匿名回归

| 样本 | AKB 脚本 | 正文标签 | 变长回放场景 |
|---|---:|---:|---:|
| Alice | 654 | 88,824 | 647 |
| Crimson Empire | 219 | 55,564 | 215 |
| Peter Pan | 241 | 49,492 | 236 |
| 12ji | 316 | 70,233 | 305 |
| 魔法使 | 173 | 53,540 | 169 |
| 合计 | 1,603 | 317,653 | 1,572 |

五款均通过。匿名回放使用合成标记，所以场景数与真实译文的 1,562 个变更场景不同。测试只验证资源结构和回放。后续新增的[源氏恋絵巻盲测](GENJI.md)另行记录了真实译文和原生画面验证。

## 跨引擎取词

[Run-Capture.cmd](../Run-Capture.cmd) 只观察模拟器高层实现的字符串调用和部分 PGF 字形请求。[Run-OCR.cmd](../Run-OCR.cmd) 另启用本机 Windows 日语 OCR。两个入口均从便携环境现有安装中选择游戏，关闭 QR 会话，原文和匹配到的中文会显示在启动窗口。要测试新游戏的实时取词，需要先在便携环境准备好可正常启动的游戏。无库时只显示原文。

- 默认 OCR 每约 1.5 秒读取一帧模拟器画面，取底部三分之一，适合深色背景上的浅色对白。可选 full 模式处理整个游戏画面。帧在内存中处理，不访问 Windows 桌面，不保存截图。GPU 回读会有开销，短暂显示的文本可能漏掉。需要系统日语 OCR 语言包。
- 取词程序按线程、API 和编码分组，处理 UTF-8、CP932、逐字 PGF 请求以及递增字符串，过滤短串与重复文本。候选文本可能包含菜单、文件名和其他非对白数据。字形代码可能只是字体缓存请求，无法保证顺序和可见性。
- 译文库仅以只读方式打开，只查 artificialtrans 表的 rengong 译文，优先精确匹配，其次兼容部分全半角标点。有多个不同的译文时禁用该标点回退。分行、说话人前缀、错字会影响查库。不会写回游戏或刷新原生文字。
- 通过 `--db` 指定 SQLite，或把数据库完整路径单独写在 `local/<游戏ID>.db.txt`。Alice 的默认路径来自 `local/alice-db.txt`。其他四款已在本机配置与原会话摘要相符的译文快照。
- `local/traces/` 每次保留一份本地 TSV 记录。原始十六进制内容可还原，可能包含用户输入及剧情，请勿上传。每次约 8 MiB 上限，队列最多 1,024 项，达到上限或来不及处理时丢弃并在退出时统计。可用 `--stats-only` 隐藏终端原文，记录仍保留。

~~~powershell
python -B -X utf8 capture.py --title PCSG00614 --ocr dialogue
python -B -X utf8 capture.py --title PCSG00614 --ocr full --stats-only
python -B -X utf8 capture.py --replay local/opening.tsv --db (Get-Content local/alice-db.txt) --stats-only
~~~

## 实机结果和边界

PCSG00696 的通用系统取词与专用 Hook 结果不同。关闭 OCR 后，前者记录到 140 次调用、0 条候选，独立测试版按 Luna 表的 `text1` 规则读出开场三句。使用专用点请运行 [Universal 直接取词](UNIVERSAL.md#直接取词实验)。本页的 Run-Capture.cmd 继续只观察系统接口。查库差异和复测方法见[功能对照](LUNA-COMPARISON.md#pcsg00696-回放)。

Alice 日版测试到命名界面。单独观察系统 API 记录到 9 次调用、0 条候选。日志确认游戏加载了自带的 libc.suprx。当前 Vita3K 的 ScePgf 和 ScePvf 多个字形接口为未实现状态，PGF 观察点只读参数，不改变返回值。另用此前 Alice 专用取词日志回放，15 条事件产生 13 条候选，其中 4 条命中译文库，不能据此推断其他引擎的覆盖率。

启用对白区 OCR 后，日文问号与译文库的全半角差异导致首次查库未命中。增加标点兼容后重新启动实测，得到 1 条候选并命中本地中文，过滤 19 次重复，队列丢弃 0 条。该结果限命名界面的一句对白。没有测量整部游戏的识别率，也未验证其他引擎的原生回填。

LunaTranslator 的 [Vita3K 适配代码](https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook/emulators/vita3k.cpp) 使用游戏信息和已注册的客体地址，宿主侧 [host.cpp](https://github.com/erobug/LunaTranslator/blob/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHost/host.cpp) 按上下文组织文本流。LunaVita 的系统取词与 OCR 实验独立于该地址表。

## 构建与回归

运行 `python -B prepare_emulator.py` 会在独立编译树中应用 capture.patch 和 ocr.patch。Windows x64 使用 Visual Studio 2026 和 Windows 11 SDK。若已有匹配版本的 pr1-own Release 构建对象，在 x64 开发者命令行运行 `python -B build_capture.py`，可生成单独的 `local/bin/Vita3K-Capture.exe`。本机采用该增量方式，链接仍有 LNK4098 警告。未做全新模拟器构建。

执行 `python -B -m unittest test_capture test_launcher -v` 验证取词、标点回退、去重、异常输入和隔离启动器。运行 `Build-Replay.cmd` 可生成匿名测试使用的回放器。
