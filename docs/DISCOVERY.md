# Hook 试跑与 VitaPilot 取词探测

## 在启动器里试跑

已知入口只需要日常版 `--universal`。例如 PCSG00611 日版 01.00 无需本机采样、译文库或 LunaTranslator，即可试用内置的 Luna R3。

1. 运行 [Run-LunaVita.cmd](../Run-LunaVita.cmd)，选「外挂 · 自动定位」和游戏，点击「Hook 试跑」。检查窗口上方的游戏 ID 和版本。
2. 先用「内置与本机验证记录」。PCSG00611 选「Luna 推荐 · R3」，保留 CP932 和「不处理」。PCSG00829 还可单独试备用入口。有下文的探测记录时，可切换「来源」查看不同批次的盲排候选与采样时的原文。
3. 点击「只看原文试跑」，进入游戏正文。对照窗口里新出现的原文，看是否连续几句都能跟上画面，留意系统提示、姓名、选项和预读。试跑期间原文照常绘制，不启动 OCR 或实时服务。游戏仍可能自动存档。
4. 关闭游戏后可以换参数再试。建议每次只改一项，先试寄存器，再看是否需要修正乱码或过滤控制码。入口在游戏启动时加载，F8 不切换 Hook。
5. 点击「保存用于启动」，回到主窗选「保存并启动游戏」。手调参数和盲排候选均可选离线、混合或纯实时翻译。首次在线启动时核对入口和参数，确认后才会提交正文。取消会留在翻译窗口。手调缓存与默认缓存分开，详见[在线使用说明](UNIVERSAL.md#手调入口的在线翻译)。
6. 点「恢复自动」清除本版本的启动偏好，恢复优先使用本机验证记录，其次使用内置入口。两种操作都不覆盖 VitaPilot 的验证记录。

偏好按版本保存在 `local/auto-layout/<游戏ID>/hook-<APP_VER>.json`，不含样本文本。命令行默认忽略该偏好。要加载保存的手调参数或盲排候选，请加 `--manual-hook`。盲排候选每次从原始采样重算，采样被移走、编号所指的入口改变或本机验证记录已更新时，请重新选择。没有可用入口时，先探测或用 [Universal 画面识别](UNIVERSAL.md#快速开始)。

### 等效命令

~~~powershell
.\Run-Universal-Hook.cmd PCSG00611 --builtin --inspect
.\Run-Universal-Hook.cmd PCSG00611 --builtin --register R3 --codec cp932 --filter plain --inspect
.\Run-Universal-Hook.cmd PCSG00611 --builtin --register R2 --inspect
.\Run-Universal-Hook.cmd PCSG00829 --hook-alt --inspect
~~~

每次只跑一行。第二行显式选择推荐参数，第三行用于对照。日版 01.00 开场四个停点实测 R3 全部匹配，R2 无有效原文。入口编号和寄存器编号不是同一概念。R3 表示读取该入口的第四个参数寄存器。

| 来源 | 可以修改的参数 |
|---|---|
| 游戏专用规则 `--builtin` 或备用 `--hook-alt` | 保留专用解码、过滤和合句，可用 `--register R0` 到 `R3` 同时改变启用的入口 |
| Luna R3 预设、单入口验证记录 `--saved-hook`、单个探测候选 | 可换寄存器、编码和过滤方式。CP932 有 `plain`、`kana`、`symbols`，UTF-8 与 UTF-16LE 有 `plain`、`format`、`brackets` |
| 双入口验证记录 | 窗口只提供统一寄存器覆盖。命令行显式覆盖编码、过滤时会同时作用于两个入口 |

直接传入 `--register`、`--codec`、`--filter` 或 `--candidate` 仍是临时试跑，只能离线。手调覆盖参数不能连用 `--use-samples` 或 `--save-hook`。要在命令行使用手调入口在线翻译，请先在启动器保存参数并确认原文，再单独使用 `--manual-hook`。它不能和其他入口参数混用。内置推荐入口和 VitaPilot 验证记录仍按原流程加载。取词成功后还要分别验证查库、定位和隐字。

## 需要新入口时

遇到 LunaTranslator 未登记的游戏、版本差异或漏句，先按[开发流程](../AGENTS.md)查表，再按[路线手册](PILOT.md)准备可重复进入的场景。这个入口只在独立 Pilot 构建中启用，不要求游戏 ID 已登记。探测时关闭固定 Hook、OCR 和字幕，不修改游戏脚本或注册表。

## 运行

在 LunaVita 目录使用已更新的 `--universal --pilot` 构建。下面三款均有内置路线。每行独立执行，结束自动关闭本轮窗口。00829 采用默认姓名，00459 等待居中独白演出完成。使用便携测试存档，游戏自身可能自动保存。

~~~powershell
.\Run-Pilot.cmd PCSG00648 --discover --blind --to third
.\Run-Pilot.cmd PCSG00829 --discover --blind --to third
.\Run-Pilot.cmd PCSG00459 --discover --blind --to third
~~~

1. 新游戏先使用 `--route-only` 校准。建议在本地路线连续选三句以上的正文，用 `"dialogue": true` 标记每个要观察的步骤。每一步都应有可区分的画面特征。没有标记或参考时默认取最后三个停点，可能包含菜单。默认目标 open 仅作首屏采样，不能证明换页同步。
2. 用 `--discover --blind --to 目标名` 运行。盲排使用路线的停点和画面特征，不使用原文摘要、已有取词地址或译文库。打开控制台打印的 `blind.html`，逐列比较截图和候选文本。点击截图看原图，展开同文项查看不同位置。
3. 人工核对后，可按[参考文本说明](PILOT.md#三款日版的直接取词回归)在路线加入 `text_sha256`。去掉 `--blind` 后生成 `candidates.html` 和 `candidates.json`，先按当前文本与参考一致的数量排序。绿色表示归一化后相同。没有参考时不会把时序上的相关性标为验证通过。
4. 再用不同场景检查候选。留意姓名、选项、旁白、上一句滞留和整段剧本预读。候选不会自动成为固定 Hook。选定后仍需按版本核对，并用普通 `--hook --check-hooks` 独立回归。

## 在本机重放

下列命令只读取最近一轮 00648 的探测记录。支持离线切换排序模式和指定停点。需要补充参考时可编辑该轮的 `route.json`，保留原来的步骤顺序和名称。

~~~powershell
$run = Get-ChildItem local/pilot/runs/PCSG00648*/route.json | Where-Object { Test-Path (Join-Path $_.DirectoryName 'work/samples.tsv') } | Sort-Object LastWriteTime -Descending | Select-Object -First 1
python -B -X utf8 discover.py $run.DirectoryName
python -B -X utf8 discover.py $run.DirectoryName --blind --at story second third
~~~

只分析部分停点时，文件名额外带 `-selection`。报告和截图都在 `local/pilot/runs/<ID>-<时间>/`，HTML 依赖同目录的截图。包括 `work/samples.tsv` 在内的记录可能含游戏原文、误识别的非文本字节或自定义姓名，均留本机，不要提交或上传。完成分析后可清理对应本地运行目录。

## 试跑和保存

日常版与测试版都支持启动时读取一到两个候选。更新这两个版本后，切换入口无需重新编译。只在测试版运行探测和保存。报告里的编号按 JSON 数组顺序从 1 开始，展开同文行可看到其余编号。以下示例先探测，再在新进程里核对候选。

~~~powershell
.\Run-Pilot.cmd PCSG00829 --discover --to third
$run = (Get-ChildItem local/pilot/runs/PCSG00829-*/candidates.json | Sort-Object LastWriteTime -Descending | Select-Object -First 1).Directory.Name
.\Run-Pilot.cmd PCSG00829 --hook --inspect --from-run $run --candidate 1 --check-hooks --to third
.\Run-Pilot.cmd PCSG00829 --hook --inspect --from-run $run --candidate 1 --check-hooks --to third --save-hook
.\Run-Universal-Hook.cmd PCSG00829 --inspect
.\Run-Universal-Hook.cmd PCSG00829 --builtin --inspect
~~~

- 核对同一轮的 HTML 和截图后指定目录名，避免选错报告。程序从原始采样重新排名，不读取报告中可编辑的地址。盲排试跑也要带 `--blind`。`--at` 生成的局部排名不能直接用于试跑。FLOWERS 本轮用 `--candidate 1,10` 分别接下方对白和居中独白，其他轮次排序可能不同。
- 普通试跑不会保存。带 `--save-hook` 时，需要独立启动后按画面顺序核对全部参考、至少三条不同原文、事件序号递增、每个入口都被验证且正常退出。建议优先用路线中的人工原文摘要。没有摘要时，先对照截图确认候选正文，在对应路线步骤标记 `"dialogue": true`，显式加 `--use-samples`。它只补充缺失的参考，多个候选互相矛盾或缺句时停止。这只能验证复现性，不能代替目视核对。
- 保存位置为 `local/hooks/<ID>-<APP_VER>.json`，只含游戏、版本、区段和取词参数。再次保存成功时替换同版本本机配置。试跑和自动加载都停用内置入口，避免同一句被不同入口重复提交。加 `--builtin` 可临时回到内置规则，移走对应 JSON 后即恢复默认。版本不符时不加载该文件。没有可用规则时退出。
- 每次启动按主程序第 0 段范围和函数入口指令重新检查。没有匹配就不会发出该候选的文字。段位置和大小一致不能证明游戏文件相同，修改过的游戏或其他模拟器构建应重新探测。当前只接收直接字符串参数，过滤器和探测共用，包括半角假名、特定符号及控制码处理。

## 怎样看结果

- 候选按客体 PC、参数寄存器和编码区分。JSON 的 `guest_pc` 为本次游戏执行位置，`luna_pc` 是固定 Vita3K 4558 换算值。它不表示 Luna 已收录该位置。
- 每次 VitaPilot 确认画面后，在按键前记录采样文件边界。每个位置只看上一个停点之后的新文本，采用其中最后一条。若较早的样本命中过参考、后面已换成别的内容，记在 `overwritten` 中，不记为当前命中。没有新记录时保持空白。
- 无参考时，优先考虑多次换页都给出不同文本、单页变化少、菜单噪声少的候选。相同位置还会比较半角假名和控制码处理方式。自动处理可能误改刻意保留的半角文字。请结合截图判断。重复内容、多个位置得到相同句子或某一位置只负责独白都很常见。
- 文件内保留 `matches`、`samples`、`changes` 和 `other_events`。退出成功表示路线和处理完成，可能没有候选。若出现 `limited`，说明本轮达到上限，之后的空白不宜解释成游戏不支持直接取词。

## 本机验证

日版 1.00、Vita3K 4558。先用盲排跑到 third，再离线将候选与事先人工核对过的原文摘要比较。表中数量按位置、寄存器、编码组合统计，多个候选可以来自同一次文本传递。

| 游戏 | 盲排首位 | 前三段正文都匹配的组合 | 观察 |
|---|---|---:|---|
| PCSG00648 | 0x81018E48，R2，CP932 | 7 | 追加式独白，找到的候选与原有 Luna 登记位置不同 |
| PCSG00829 | 0x81008E48，R1，UTF-8 | 2 | 另有 UTF-16LE 候选，去掉换行控制码后都一致。位置与 Luna 登记值不同 |
| PCSG00459 | 0x810AE938，R3，CP932 | 6 | 已有下方对白入口排第 3，居中独白入口也在结果内，只对应 intro |

三款的盲排首位均与前三段正文一致。00459 的居中独白另有对应位置。另测没有文本摘要的 00481，首位能读到签名完成和操作提示，已登记位置排第 4。均为开场片段，不代表整部游戏或其他版本的覆盖率。独立试跑验证了三款的首位候选、00459 的双入口组合和 00829 的另一 UTF-16LE 候选。00829 保存后自动加载成功，也可用 `--builtin` 回退。两款底部对白的实机字幕见[显示回归](PILOT.md#直接取词字幕回归)。

## 范围与限制

依据 [Luna 搜索功能对照](LUNA-COMPARISON.md#无固定规则时的入口搜索)。仅在本次加载的游戏主程序第 0 段，观察部分常见保存 LR 的 ARM 和 Thumb 函数入口。只看 R0 至 R3 的直接参数，使用模拟器已有的受检读取，单次最多读取 384 字节并要求终止符。支持 CP932、UTF-8 和 UTF-16LE 的日文候选。UTF-16LE 额外检查假名或标点，避免把地址数据误当汉字。每轮最多记录 40,000 条，另有限频和去重。

非常短的单字、纯汉字、嵌套指针、非连续字串、其他寄存器、函数中途的入口或专用编码可能漏掉。密集推进时也可能丢失中间文本。此模式有额外开销，延迟测试和日常运行请使用已验证的固定规则。
