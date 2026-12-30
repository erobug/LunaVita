<div align="center">

# LunaVita

[![代码许可 GPL-3.0-only](https://img.shields.io/badge/license-GPL--3.0--only-276749)](LICENSE) · [第三方声明与对应源码](THIRD_PARTY_NOTICES.md)

**让中文字幕直接出现在 Vita3K 模拟游戏原本的对白框里。**

**仅适用于 Windows x64 版 Vita3K 模拟器，不支持 PS Vita 实机。**

### 游戏中按 <kbd>F8</kbd> 呼出 LunaVita 菜单

[调整字幕位置和字号](docs/GUIDE.md#调整字幕) · [更换字体与字效](docs/GUIDE.md#独立字体窗口) · [遮罩取色与框选](docs/GUIDE.md#取色和框选)

支持本地 SQLite 译文库与本机 [LunaTranslator](https://github.com/erobug/LunaTranslator) 实时补译

**[下载 Windows x64 测试版（v0.1.0-preview.7）](https://github.com/erobug/LunaVita/releases/tag/v0.1.0-preview.7)** · [使用说明](docs/GUIDE.md) · [开发与实验](docs/DEVELOPMENT.md) · [Motivation](docs/MOTIVATION.md) · [反馈游戏兼容性](https://github.com/erobug/LunaVita/issues/new?template=compatibility.md)

</div>

---

## 快速开始

> [!WARNING]
> **运行前请先备份存档，且切勿与原版 Vita3K 同时运行。**
> LunaVita 不会用译文覆盖原游戏文件，但与原版共用存档目录，Hook 试跑也可能触发自动保存。[查看备份方法 →](docs/GUIDE.md#准备环境)

已经在原版 Vita3K 里装好游戏？只需 3 步，无需重新安装固件或复制游戏：

1. **下载并解压到新目录**：通常下载 `official` 主包；游玩《下天の華》`PCSG00921` 本篇请下载 `v6` 包（搭配 Hook 纯色遮罩）。两个包请分开解压，勿覆盖原版或旧版。
2. **退出原版并关联游戏库**：双击 `LunaVita.cmd`，核对自动识别的游戏库与存档用户，点击「打开存档目录」，手动把整个 `savedata` 文件夹复制到安全位置，再点「使用此游戏库」。
3. **选择游戏与译文来源**：在 Universal 模式下先用「Hook 试跑」核对原文，找不到稳定入口可试画面 OCR。点「保存并启动游戏」，选择本地 SQLite 译文库离线查库，或连接本机 LunaTranslator 实时翻译。[专用模式另有要求](docs/GUIDE.md#专用模式)。

> [!TIP]
> 欢迎[反馈游戏兼容性](https://github.com/erobug/LunaVita/issues/new?template=compatibility.md)（成功配置与失败案例均可），尤其是**原版 Vita3K 搭配 LunaTranslator 已经能取词**的作品。

---

## 和普通 Vita3K + LunaTranslator 有什么区别？

常见方案是让 LunaHook 从模拟器读出日文，交给 LunaTranslator 翻译并在外部窗口或悬浮层显示；游戏画面仍照常绘制日文。

LunaVita 的「自动定位」会在模拟器绘制当前帧时尝试**定位哪一组字形对应刚才那句话**。匹配成功后，只隐藏日文正文并把中文画回原位，保留姓名牌、半透明底框与翻页图标。

| 对比维度 | 普通 Vita3K + LunaHook | LunaVita |
|---|---|---|
| **运行方式** | 原版 Vita3K + 外部运行 LunaTranslator | 直接复用原版游戏库与存档，由内置翻译功能的 Vita3K 启动 |
| **取词来源** | 依赖游戏规则或手动搜索文本入口 | 内置规则 + Luna 登记表（189 个游戏 ID，330 个入口） + 离线自动搜索，无 Hook 时可走字形 / 画面 OCR |
| **译文呈现** | 外部翻译窗口或悬浮覆盖，游戏仍画日文 | 模拟器内定位、隐字、原位绘制字幕；部分适配作品支持原生字库内嵌 |
| **翻译方式** | 通过 LunaTranslator 查库或调用翻译器 | Universal 离线直查本地 SQLite，在线由本机 LunaTranslator 调用翻译器，LunaVita 缓存结果 |
| **新游戏难点** | 找到稳定原文，排除预读与重复 | 除稳定取词外，还需确认屏幕字形能否单独隐藏；失败时可退回手动框选遮罩 |

> [!NOTE]
> 上表比较的是 **Vita3K 取词场景**（LunaTranslator 本身也具备 OCR、覆盖翻译与部分游戏嵌入能力）。[对照过的 Vita3K 规则](docs/LUNA-COMPARISON.md#如何识别遮字与显示)未提供通用译文回写入口；LunaVita 的 Universal 外挂作用于绘制阶段，游戏脚本和存档中的原句仍可能是日文。

---

## 三条显示路径

不知道怎么选？优先看**是否有现成引擎特化**，其次试**通用透明外挂**，隐字不干净时用**遮罩兜底**。

| 显示路径 | 核心特点 | 适用场景 | 打开游戏内 LOG 回看时 |
|---|---|---|---|
| **① 引擎特化内嵌** | 交给游戏自己的脚本与字库排版 | 已适配作品 + 对应译文库，想保留原生排版与逐字效果 | 若历史沿用同一套脚本与字库，有机会显示中文；独立历史、异字库或旧存档需另测 |
| **② 通用透明外挂** | 拦截日文字形绘制，中文画回原位 | 有稳定 Hook，希望保留底框纹理、头像与装饰 | 游戏仍记录原文，回看通常为日文，当前字幕不会自动转为多条中文历史 |
| **③ 遮罩兜底外挂** | 实色块盖住原字区域，再绘制中文 | 能拿到译文，但原字隐藏不干净、定位失败或仅能 OCR | 历史通常为日文；固定遮罩可能挡住列表，回看前可在 F8 关闭遮罩 |

> 这里的“拦截日文字形绘制”（阻挡生成）只影响最终画面，游戏逻辑仍使用原文。两种通用外挂可共用同一份译文库。自动定位依靠字形判断正文位置，纯色遮罩则由玩家按 F8 框选范围。详见[回看限制与实测范围](docs/GUIDE.md#游戏内-log-回看)。

---

## 功能展示

> 点击任意截图可查看原图。截图均来自本机实测，游戏画面归各自权利人所有。

### ① 引擎特化内嵌 · 交给游戏原生排版

| 日版原画面 | QuinRose 原生内嵌 |
|:---:|:---:|
| [![Crimson Empire 日版，签名后显示「署名完了」](docs/images/native-crimson-ja.png)](docs/images/native-crimson-ja.png) | [![Crimson Empire 中文内嵌，同一处显示「签署完成了」](docs/images/native-crimson-zh.png)](docs/images/native-crimson-zh.png) |

《Crimson Empire》（`PCSG00481`）开场签名后的同一句对白。LunaVita 依据本地译文库准备会话脚本与字库，由游戏自行排版绘制中文；原安装文件保持不变，更换字库后需重启。[查看 QuinRose 各作适配与实测范围 →](docs/DEVELOPMENT.md#原生回填测试记录)

### ② 通用透明外挂 · 隐藏原字，保留底框

| 日版原画面 | Universal 自动定位 |
|:---:|:---:|
| [![日文旁白占两行，底框带斜纹和半透明花饰](docs/images/dialogue-ja.png)](docs/images/dialogue-ja.png) | [![中文旁白从原文左上角起排，日文姓名牌与底框仍在](docs/images/dialogue-zh.png)](docs/images/dialogue-zh.png) |

《絶対迷宮 秘密のおやゆび姫》日版 01.00 同一开场停点（右图由本机模拟翻译服务返回样例译文）。第二行日文已消失，底框斜纹、花饰与姓名牌完好保留；等待翻译或遇到缺译时自动保留原文，不中断阅读。

### ③ 遮罩兜底外挂 · 手动盖住日文区域

[![Vita3K 运行 PCSG00829，橙色矩形覆盖正文区域，保留右下角翻页符](docs/images/mask-829.png)](docs/images/mask-829.png)

`PCSG00829` 使用 Hook 取词并以纯色矩形覆盖正文，右下角的翻页符仍然可见。遇到带姓名牌的对白，框选时也要避开姓名牌。无可靠 Hook 时可切换画面 OCR。

> [!TIP]
> **减轻色块感的小技巧**：先在游戏设置里**调低对话框透明度**（让底色更实），再按 **F8** 从对话框空白处取色。花纹或渐变底框仍可能略有边界。[查看取色和框选步骤 →](docs/GUIDE.md#取色和框选)

### 同屏多段、字体字效与取词配置

| 同页多段追加 | F8 布局与独立字体窗口 |
|:---:|:---:|
| [![月に寄りそう乙女の作法序章，同屏五段中文和右下角翻页符](docs/images/novel.png)](docs/images/novel.png) | [![独立字体窗口中的楷体预览、描边、阴影和外发光](docs/images/launcher.png)](docs/images/launcher.png) |
| `PCSG00648` 序章同屏保留五段中文，翻页时统一清除 | 按 **F8** 拖动位置、调节字号，独立窗口自选字体与描边 / 阴影 / 外发光 |

| Hook 试跑与预翻译库对照 | 离线 / 混合 / 纯实时三种模式 |
|:---:|:---:|
| [![Hook 试跑窗口选择 Luna 推荐的 R3 和 CP932](docs/images/hook.png)](docs/images/hook.png) | [![混合翻译设置，包含预翻译库、翻译器、本机接口与超时](docs/images/translation.png)](docs/images/translation.png) |
| 无预设也可[自动搜索 Hook](docs/GUIDE.md#自动搜索-hook)；加载[预翻译库](docs/GUIDE.md#用预翻译库找-hook)按连续命中排序并逐句核对 | 有库直查、缺句补译、无库实时翻译，按需切换 |

> [!NOTE]
> 预览包**不包含**游戏本体、固件、许可、中文字体或译文库；在线翻译需自行在本机配置并启动 LunaTranslator。

---

## 换一款新游戏，哪些能力可以复用？

> [!TIP]
> **以前用 LunaTranslator 直接 Hook 过 Vita3K？** 先在「Hook 试跑」查找[同一条 Luna 登记入口](docs/GUIDE.md#优先试-luna-登记入口)。当前收录对应版本表中的 **189 个游戏 ID**——有登记仅代表有规则可试，实际表现见[测试范围与差异](docs/DISCOVERY.md#luna-登记表)。

| 复用度 | 能力模块 | 换游戏时的实际情况 |
|:---:|---|---|
| **高** | SQLite 查库、Luna 请求、翻译缓存、外挂字体与字效 | 通常可跨游戏复用，查库仍需核对原文、说话人前缀和断句 |
| **高（需手调）** | 框选画面 OCR、纯色遮罩 | 不依赖已知 Hook；需手动框选正文并取色，复杂背景或注音会影响识别 |
| **有条件** | 自动定位、原字隐藏、同页追加 | 依赖绘制规律；字形可逐个辨认时较易成功，整页图片、竖排或未知顶点格式可能失败 |
| **有条件** | Hook 候选自动探测 | 普通版推进几句即可离线搜索，无需 VitaPilot；务必试跑核对，排名第一也可能抓到预读 |
| **低** | 固定 Hook 入口、专用过滤器 | 同引擎不同游戏、甚至同游戏不同版本，地址、寄存器与编码都可能变化 |
| **低** | QuinRose 原生回填与场景字幕、MAGES 样例 | 强依赖特定脚本格式、字库与资源布局；覆盖范围见[分游戏实测记录](docs/DEVELOPMENT.md#兼容性与实测范围) |

**评估一款新游戏能否跑通，请分开问两件事：**

1. **能不能稳定读到当前对白？**（取词层）
2. **译文返回后，能不能只隐藏对应的日文字形？**（绘制层）

例如 `PCSG00611` 初测时四句原文全部读到，第一版渲染器却一条都没显示；补上逐字增长的识别逻辑后才稳定生效。[查看这次盲测记录 →](docs/DEVELOPMENT.md#一次取词成功但显示失败的盲测)

---

## 维护范围与参与贡献

- **引擎特化内嵌**：仅作者本人特别想玩的游戏会考虑单独适配。其他作品欢迎自行开发并[提交 PR](https://github.com/erobug/LunaVita/compare)——你可以直接把[开发建议里的任务说明](docs/DEVELOPMENT.md#开发建议)交给 Agent 起步。
- **通用取词与隐字**：遇到抓不到当前对白、通用隐字漏字或误删界面，欢迎[提交 Issue](https://github.com/erobug/LunaVita/issues/new)，也鼓励自行排查修复后提交 PR。

## 许可证与版权

LunaVita 的原创代码和文档采用 [GNU GPL 第 3 版（GPL-3.0-only）](LICENSE)，另有标注的文件按各自声明授权。再分发修改版时请保留版权和许可声明，并按 GPL 要求提供对应源码。

游戏画面、角色、文本、固件、外部字体和译文库等第三方内容由各自权利人授权。请参阅[第三方声明与对应源码](THIRD_PARTY_NOTICES.md)，其中也有 [preview.7 两个发行包的许可补充说明](THIRD_PARTY_NOTICES.md#preview7-发行包)。

---

<div align="right">

**下一步：** [使用说明 · 从准备环境到点亮第一句中文 →](docs/GUIDE.md)

</div>
