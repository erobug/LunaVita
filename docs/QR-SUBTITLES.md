# QuinRose 按场景加载透明字幕

双击下表中的启动脚本即可使用。默认扫描整个剧本库，首次运行会准备本机字幕索引。重新启动会校验并复用缓存。按 F8 即可即时调整字体、字号和位置。支持将本机 TTF、OTF、TTC 拖到启动脚本，自选字体只记录路径。使用可信的字体文件，TTC 使用第一个字面。按 Esc 可取消预览。

F8 点「字体效果与自选」可以直接浏览字体文件，调整描边、阴影和外发光。保存后更新字幕画布，无需重新生成剧本或重启游戏。自选位与同游戏的内嵌字库、Universal 分开保存。参见[独立字体窗口](../README.md#独立字体窗口)。

## 验证范围

| 游戏及启动入口 | 有字幕的正文 / 全部 message 标签 | 有字幕的场景 | 最大场景句数 | 最大单场景文本缓冲区 | 便携版画面 |
|---|---:|---:|---:|---:|---|
| [Alice](../Run-Subtitles-Alice.cmd) · PCSG00614 | 85,752 / 88,824 | 646 | 806 | 59,092 B | 命名、显隐、跨场景预览后恢复 |
| [源氏恋絵巻](../Run-Subtitles-Genji.cmd) · PCSG00619 | 35,885 / 36,502 | 120 | 548 | 43,540 B | 命名、正篇、变量回退、F8 换字体与字号 |
| [Crimson Empire](../Run-Subtitles-CrimsonEmpire.cmd) · PCSG00481 | 54,830 / 55,564 | 212 | 661 | 53,392 B | 签署完成后同句切换自选字体和字效 |
| [12ji](../Run-Subtitles-12ji.cmd) · PCSG00561 | 65,953 / 70,233 | 302 | 629 | 60,668 B | 仅离线 |

全部 1,280 个变更场景通过 C++ 虚拟资源回放与分段读取。另用字幕读取器遍历全部 242,420 条字幕，再逆序逐句核对。分母含注释和开发测试标签。统计是按本机数据库匹配到的剧本位置，同一译文可能出现多次。未逐条检查翻译质量或游玩所有路线。

实机记录中，源氏先绘制第 20,963 至 20,966 条，随后遇到带姓名变量的原文，下一句跳到第 19,006 条，字幕块从场景 80 切换到 73。切到思源黑体并调整字号后取消，恢复原有字体。Alice 隐藏对话框后打开 F8，预览切换到场景 7，关闭并重现对话框后回到场景 423 的第 49,487 条。

## 工作原理

1. [启动器](../qr_subtitles.py) 在本机读取 SQLite 的 rengong 字段，按剧本匹配正文，依据库中出现的前缀、实际台词和标点命中率推断查找方式。游戏运行时不联网，不直接轮询数据库。修改工作库后请重新启动。Alice 默认使用 local/alice-db.txt，其余使用 local/游戏ID.db.txt。也可用 `--db` 指定人工库或已转换的离线工作库。
2. 从 KS 与 CSV 未用的 CP932 字符中选择代号，在四组 28 号 GOF 字体中加入 24×4 标记。每句的两个代号分别表示高位和低位，最多可区分 262,144 句。保留说话人、语音、换行标签及单句字数，只有单字句需要补到两枚标记。改动只应用于本机虚拟会话。
3. [标记识别](../emulator/vita3k/renderer/src/lunavita_qr_marker.h) 在 P8 ARGB 单字纹理内查找四行相同的签名，只跳过标记字形。等待一对标记出现后确定全局编号，不依赖游戏的内存地址、当前文件读取顺序或台词顺序。标记消失时隐藏字幕。逐字显示时可能需要等第二个字出现。
4. [字幕读取器](../emulator/vita3k/renderer/src/lunavita_qr_lines.h) 从 qr-lines.bin 读取场景目录，再按编号定位一个 UTF-32LE 文本块。成功切换后释放上一块。旧版开场样例 PNG 不再读取。[字幕画布](../emulator/vita3k/renderer/src/lunavita_qr_canvas.h) 使用 Vita3K 已有的 stb_truetype 绘制当前一句，复用同一幅纹理。字体切换时加载新的本机文件。字体和字号调整无需重编译剧本。
5. 表中缓冲区只计算单个场景的文字与句子偏移。切换瞬间新旧两块会短暂共存。画布和两张掩模合计 1,581,120 字节，实测默认字体占 16,883,552 字节。另有目录、游戏会话、模拟器及 GPU 开销。这些数字不代表整个进程的峰值。

## 当前限制

- 带改名变量、其他特殊行内命令、未命中或超过 96 个字符的正文保留原文。选项、姓名牌、图片和系统界面沿用游戏资源。Alice 开场的 8 张 eff_text 图片仍为日文。
- 仅验证了单个普通对话框。历史记录等多句同时绘制时无法同时重建所有文本，可能空白或显示占位字形。未全面验证快进、回想、存读档、换路线和其他字体大小。建议使用便携版新游戏测试，避免把带标记的历史文本保存到常用进度。
- 原生回填可继续使用 [Run-QR-Alice.cmd](../Run-QR-Alice.cmd) 或 [Run-QR-Genji.cmd](../Run-QR-Genji.cmd)。两种方式共用便携存档和运行锁。字幕设置独立保存在 local/subtitles/游戏ID 下。请勿分发本机的 local、build 或字体文件。

## 构建与复测

在 LunaVita 根目录的 Visual Studio x64 开发者命令行运行。增量编译使用现有 Release 对象，输出独立的 Vita3K-QR-Subtitles.exe。

~~~powershell
python -B -X utf8 build_capture.py --qr-subtitles
python -B -X utf8 -m unittest test_qr_subtitles test_subtitles test_mages test_launcher test_font_menu test_capture
.\Run-Subtitles-Alice.cmd --prepare
.\Run-Subtitles-Genji.cmd --prepare
.\build\qr_replay.exe local/subtitles/PCSG00619 local/bin/portable/fs/ux0/app/PCSG00619/DATA PCSG00619
cl.exe /nologo /std:c++20 /EHsc /Fo:build\qr-subtitles\marker_test.obj /Fe:build\qr-subtitles\marker_test.exe emulator\vita3k\renderer\tests\qr_marker.cpp
.\build\qr-subtitles\marker_test.exe local/subtitles/PCSG00614/qr-lines.bin local/subtitles/PCSG00619/qr-lines.bin
~~~

去掉 `--prepare` 即启动游戏。可用 `python -B -X utf8 qr_subtitles.py PCSG00619 --scene op01` 仅匹配指定剧本，其余场景保持原文。下一次正常启动会自动重新准备全库。
