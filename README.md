# LunaVita

| **● 项目简介** | [使用说明](docs/GUIDE.md) | [开发与实验](docs/DEVELOPMENT.md) | [Motivation](docs/MOTIVATION.md) |
|:---:|:---:|:---:|:---:|

**让中文字幕出现在 Vita 游戏原来的对白框里。** LunaVita 基于 Windows 版 Vita3K，支持本地译文库，也能在游玩时调用 [LunaTranslator](https://github.com/erobug/LunaTranslator) 补译。

**[下载 Windows x64 测试版](https://github.com/erobug/LunaVita/releases/tag/v0.1.0-preview.7)** · [首次使用](docs/GUIDE.md#准备环境) · [反馈游戏兼容性](https://github.com/erobug/LunaVita/issues/new?template=compatibility.md)

通常先选 `official` 包。《下天の華》PCSG00921 本篇请选 `v6` 包和 Hook 纯色遮罩。两个包分开解压，运行前请备份存档。欢迎反馈成功配置和失败案例，尤其是原版 Vita3K 搭配 LunaTranslator 能取词的游戏。

## 和普通 Vita3K 接 LunaTranslator 有什么区别？

常见的用法是让 LunaHook 从模拟器里读出一句日文，交给 LunaTranslator 翻译，再用翻译窗口显示。LunaVita 还会在模拟器绘制这一帧时找出**哪一组字对应刚才那句话**。匹配成功后，可以只隐藏日文正文，把中文画在原位，保留姓名牌、半透明底框和翻页图标。

| | 普通 Vita3K ＋ LunaHook 的常见用法 | LunaVita |
|---|---|---|
| 运行环境 | 已安装的 Vita3K，外部运行 LunaTranslator | 启动器直接使用原版游戏库和存档，由包内带翻译功能的 Vita3K 运行游戏 |
| 怎样取词 | LunaHook 使用游戏规则或搜索文本入口 | 在模拟器内读取已知入口，也能从绘制字形或框选画面识别 |
| 在哪里看译文 | 外部翻译窗口或覆盖层，游戏照常绘制日文 | 模拟器内定位、隐字、绘制字幕。部分作品还可由游戏自己的字库显示中文 |
| 翻译由谁完成 | 使用 LunaTranslator 配置的翻译器或预翻译库 | 离线可直接查 SQLite。在线仍由本机 LunaTranslator 调用翻译器 |
| 新游戏的难点 | 找到稳定的原文，排除预读和重复 | 还要判断屏幕上的字能否单独隐藏。无法识别时可手动框选或用遮罩 |

这里比较的是 **Vita3K 取词场景**。LunaTranslator 本身也有 OCR、覆盖翻译和部分游戏的嵌入功能。[对照过的 Vita3K 规则](docs/LUNA-COMPARISON.md#如何识别遮字与显示)没有给出通用的译文回写入口。LunaVita 的 Universal 字幕在绘制阶段生效，游戏脚本和存档中的原句仍可能是日文。

**已经在原版 Vita3K 里装好游戏？** 退出原版，将 Windows x64 预览包完整解压到新目录，双击 `LunaVita.cmd`。首次确认游戏库和用户后，以后直接选游戏。无需重新安装固件或复制游戏。

**请先备份存档。** LunaVita 不用译文覆盖原游戏包，但与原版共用存档，Hook 试跑也可能触发自动保存。[选择游戏库和备份存档 →](docs/GUIDE.md#准备环境)

## 三条显示路径

| 路径 | 适用情况 | 打开游戏内 LOG 看历史对白时 |
|---|---|---|
| **引擎特化内嵌** | 已适配的游戏有对应译文库，想保留原生排版和逐字效果 | 若历史记录沿用已替换的脚本和字库，有机会一起显示中文。独立历史文本、不同字库和旧存档需另测 |
| **通用阻挡生成型透明外挂** | 有稳定 Hook，希望保留底框纹理、头像和装饰 | 游戏仍记录原文。通常看到日文，当前字幕不会自动变成多条中文历史 |
| **遮罩型兜底外挂** | 能拿到译文，但日文隐藏不干净或定位失败 | 历史通常也是日文。遮罩可能挡住列表，回看前可在 F8 里关掉 |

这里的“阻挡生成”指**拦截日文字形的绘制**。游戏仍可生成并保存日文字符串。两种外挂都可以用同一份译文库，差别在于怎样处理画面上的原字。[回看限制和实测范围](docs/GUIDE.md#游戏内-log-回看)

**维护范围**　只有作者本人特别想玩的游戏，才会考虑单独做引擎特化。其他作品欢迎自行开发并[提交 PR](https://github.com/erobug/LunaVita/compare)，可以直接把[开发建议里的任务说明](docs/DEVELOPMENT.md#开发建议)交给 Agent。Hook 抓不到当前对白、通用隐字漏字或误删界面时，欢迎[提 Issue](https://github.com/erobug/LunaVita/issues/new)，也鼓励自己尝试修复并提交 PR。

## 功能展示

### ① 引擎特化内嵌 · 交给游戏排版

| 日版原画面 | QuinRose 原生内嵌 |
|:---:|:---:|
| [![Crimson Empire 日版，签名后显示「署名完了」](docs/images/native-crimson-ja.png)](docs/images/native-crimson-ja.png) | [![Crimson Empire 中文内嵌，同一处显示「签署完成了」](docs/images/native-crimson-zh.png)](docs/images/native-crimson-zh.png) |

《Crimson Empire》（PCSG00481）开场签名后的同一句对白。LunaVita 根据本地译文库准备脚本和字库，游戏在本次会话中读取这些资源，自行排版并绘制中文。原安装文件保持不变，换字库后需要重新启动。[查看 QuinRose 各作的适配与实测范围](docs/DEVELOPMENT.md#原生回填测试记录)

### ② 通用阻挡生成型透明外挂 · 保留原来的画框

| 日版原画面 | Universal 自动定位 |
|:---:|:---:|
| [![日文旁白占两行，底框带斜纹和半透明花饰](docs/images/dialogue-ja.png)](docs/images/dialogue-ja.png) | [![中文旁白从原文左上角起排，日文姓名牌与底框仍在](docs/images/dialogue-zh.png)](docs/images/dialogue-zh.png) |

《絶対迷宮 秘密のおやゆび姫》日版 01.00 的同一开场停点。右图用本机模拟翻译服务返回样例译文。可以看到原来第二行的日文也已消失，底框的斜纹仍在。等待翻译时先显示原文，缺译时仍可继续读日文。

### ③ 遮罩型兜底外挂 · 手动盖住日文

[![PCSG00829 实机，橙色矩形覆盖正文区域，姓名牌和翻页符保留](docs/images/mask-829.png)](docs/images/mask-829.png)

PCSG00829 使用 Hook 取词，实色矩形盖住原字，再在上面写中文。没有可靠 Hook 时也可改用画面 OCR。**先在游戏设置里调低对话框透明度，让底色更实，再按 F8 从空白处取色**，通常能大幅减轻色块感。花纹和渐变仍可能露出边界。[取色与框选步骤](docs/GUIDE.md#取色和框选)

### 同一页可以保留多段译文

| [![月に寄りそう乙女の作法序章，同屏五段中文和右下角翻页符](docs/images/novel.png)](docs/images/novel.png) | [![独立字体窗口中的楷体预览、描边、阴影和外发光](docs/images/launcher.png)](docs/images/launcher.png) |
|:---:|:---:|
| **逐段追加** · PCSG00648 序章同屏五段中文，翻页时一起清除 | **调整字幕** · 按 F8 拖位置、改字号，打开独立窗口选字体和字效 |

### 先看抓到的原文，再决定怎样翻译

| [![Hook 试跑窗口选择 Luna 推荐的 R3 和 CP932](docs/images/hook.png)](docs/images/hook.png) | [![混合翻译设置，包含预翻译库、翻译器、本机接口与超时](docs/images/translation.png)](docs/images/translation.png) |
|:---:|:---:|
| **Hook 试跑** · 没有预设也能[自动搜索 Hook](docs/GUIDE.md#自动搜索-hook)。选[预翻译库](docs/GUIDE.md#用预翻译库找-hook)可按连续命中排序并对照日文和译文 | **三种翻译模式** · 有库就查库，缺句可补译，无库可直接实时翻译 |

点击图片可查看原图。截图来自本机实测，游戏画面归各自权利人所有。预览包不含游戏、固件、游戏许可、字体或译文库。在线翻译需要自行配置 LunaTranslator。

## 哪些能力可以跨游戏复用？

**以前用 LunaTranslator 直接 Hook 过 Vita3K？** 先在「Hook 试跑」里找[同一条 Luna 登记入口](docs/GUIDE.md#优先试-luna-登记入口)。当前收录对应版本表中的 189 个游戏 ID。登记数只说明有规则可试，实际表现请看[测试范围与差异](docs/DISCOVERY.md#luna-登记表)。

| 通用性 | 模块 | 换一款游戏时会遇到什么 |
|---|---|---|
| 高 | SQLite 查库、Luna 请求、翻译缓存、外挂字体和字效 | 取得干净原文后即可共用。译文库的说话人前缀、断句和原文仍要对应 |
| 高，需手调 | 框选画面 OCR、纯色遮罩 | 不要求游戏有已知 Hook。需框选正文和取色，复杂背景、注音会影响效果 |
| 有条件 | 自动定位、原字隐藏、同页追加 | 复用绘制规律。字形能逐个辨认时更有机会成功，整页图片、竖排和未知顶点格式可能失败 |
| 有条件 | Hook 候选探测 | 普通版可在游戏中推进几句后搜索，无需 VitaPilot。请先试跑核对，排名第一也可能抓到预读 |
| 低 | 固定 Hook 入口、专用过滤器 | 同引擎不同游戏，甚至同一游戏的不同版本，都可能要重新确认地址、寄存器和编码 |
| 低 | QuinRose 原生回填与场景字幕、MAGES 样例 | 依赖脚本格式、字库和资源布局。支持范围见[分游戏记录](docs/DEVELOPMENT.md#兼容性与实测范围) |

**判断新游戏能否使用，先分开问两件事。** 能否稳定读到当前对白？译文到达后，能否只隐藏对应的日文字形？PCSG00611 初测时四句都能读到，第一版渲染器却一条也没显示。后来补上逐字增长的识别逻辑，才得到上面的效果。[查看这次盲测](docs/DEVELOPMENT.md#一次取词成功但显示失败的盲测)

---

**下一页**　[使用说明 · 从选择游戏库到显示第一句中文 →](docs/GUIDE.md)
