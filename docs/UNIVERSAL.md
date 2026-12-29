# Universal 实验

这个入口在 Windows 便携版 Vita3K 中观察 GXM 绘制。它不加载翻译会话，不往游戏文件或脚本中写入标记，也不解析游戏字库。请在便携环境中安装日版原作，启动器校验游戏 ID 和便携路径，不负责恢复或鉴别被替换过的资源。

## 快速开始

按照 [README 的编译说明](../README.md#编译与验证)准备相邻 Vita3K 的固定版本、Release 对象树、Python 和 Pillow。在 Visual Studio x64 开发者命令行执行 `python -B build_capture.py --universal`。需要带 C++/WinRT 头文件的 Windows SDK 和本机日语 OCR 语言包。程序输出到 `local/bin/Vita3K-Universal.exe` 和 `local/bin/LunaVita-OCR.exe`。

1. 运行 [Run-Universal-Inspect.cmd](../Run-Universal-Inspect.cmd)，选择游戏并进入对白。绿色框显示按字数排序的候选区域，原日文照常显示。切回控制台按 1 至 9 可切换区域。控制台会输出坐标、识别文本和可用译文。
2. 将译文库的绝对路径写入 `local/<游戏ID>.db.txt`，或用 `--db` 指定。读取 SQLite 的 `artificialtrans.source` 和 `machineTrans` 中的 `rengong`。兼容本机 Alice 的 `local/alice-db.txt` 和 `local/mpk/<游戏ID>/captured.sqlite`。没找到译文库时自动进入观察模式。
3. 关闭观察实例，运行 [Run-Universal.cmd](../Run-Universal.cmd)。默认选择字数最多的一组。使用 `--region 2` 可指定第二组，编号随画面内容排序，不会锁定坐标。当前编号不存在时不替换。
4. 在游戏中按 F8，拖动字幕或用方向键调位置，用滚轮调整字号，点击字体两侧的按钮切换。全屏独白与角色对白按原文起点所在的上下半屏分别保存偏移。可用 `--font` 指定本地自选字体。

~~~powershell
.\Run-Universal-Inspect.cmd PCSG01183
.\Run-Universal.cmd PCSG00619 --db "D:\Translations\example.sqlite" --font "D:\Fonts\example.ttf"
python -B -X utf8 -m unittest test_universal
~~~

## 识别流程

- 渲染线程检查纹理槽 0 的小型线性纹理和四边形绘制。字形掩模、着色器、屏幕坐标和顺序用于判断画面变化。候选序列稳定约 110 毫秒后输出最新一帧，单帧超过 256 个候选就放弃。开发参数 `--probe` 仅输出帧，不启动识别。
- Python 从顶点着色器参数中的像素矩形或归一化顶点坐标恢复位置。沿基线排序，合并相同字形的阴影，区分正文、注音和姓名。将字形排成白底黑字的图像交给 Windows 本机日语 OCR。
- 用字数、重复字形的排列和已确认的字形约束 SQLite 查找。短句只做归一化精确匹配。较长的句子允许有限的 OCR 纠错，接近的多个候选会被拒绝。只在当前进程中缓存精确命中的字形。整段查不到时尝试逐行查找，所有行均有译文才替换。
- 模拟器验证帧序号和绘制编号，下一帧仅跳过选中的绘制，在透明画布上绘制中文。回复每 450 毫秒刷新，持续渲染时超过 1.8 秒没有新回复会恢复日文。渲染线程不等待 OCR。
- 最新的 `frame.bin`、`reply.txt`、字体路径及菜单设置保存在本机 `local/universal/<游戏ID>/`。这些文件可能含游戏字形和文字，请勿分享。程序不需要联网翻译。

## 在日版便携环境中的抽样结果

| 游戏 | 验证内容 |
|---|---|
| PCSG00614 Alice | 按坐标还原逆序提交的 8 个字形，命名提示实机显示中文。 |
| PCSG00619 源氏恋絵巻 | 观察框、超时恢复和连续四句实机字幕通过，包含混合尺寸、两行对白。另有带姓名牌场景的离线回放。 |
| PCSG01183 Memories Off | 本机 41 条样例库。实机验证全屏独白、带注音的对白、姓名牌保留、F8 字体预览与取消。三行独白样本中 71 个字形对应 142 次绘制。 |

以上仅覆盖开场片段。逐字显示或追加新行期间可能暂时看到日文，换页时遇到相同的绘制前缀可能有短暂缺字。译文按字幕画布重新换行，不保留原文的行距和逐字动画。当前每次处理一个区域，最多显示 96 个译文字符。图像独白、整页预渲染、共享大图集、批量绘制、竖排、历史记录和自定义姓名尚无通用保证。遇到不识别的游戏可先用观察模式检查是否存在稳定的候选区域。
