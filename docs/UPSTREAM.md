# Universal 的两个 Windows 构建

| 用途 | 基底 | 参数 |
| --- | --- | --- |
| 主测试包 | [Vita3K 官方 master，482b41a79](https://github.com/Vita3K/Vita3K/tree/482b41a791e384e49c85821ba73c93fe9b040382) | `--upstream` |
| PCSG00921 兼容包 | [erobug/v6-baseline，efdcfb317](https://github.com/erobug/Vita3K/tree/efdcfb317b44ff9f5cb85ea8b8967ab5365a6635) | `--v6` |

基底选择影响 Universal 的 Hook 和 OCR。旧的引擎特化程序保留 preview.6 的 pr1-own 基底。两个包请分开解压，都能在启动器选择已有的游戏库。先备份存档。包内不含游戏、字体、固件或 SQLite。

## PCSG00921 日版 01.00

用 v6 包打开 `LunaVita.cmd`，选游戏后进入 **Hook 试跑**，选 **下天の華 本篇**（`0x80129BE0`），选本地 SQLite，对照正文后保存。启动时选 **Hook 纯色遮罩**。按 F8 可修正位置和颜色。该入口直接启动本篇，跳过合集菜单。另一个入口 `0x8014C56C` 对应「夢灯り」，尚未验证该篇正文。两个入口共用游戏 ID，切换时需重新选择并保存。

基于 [Luna 登记表和读取函数](LUNA-COMPARISON.md) 的 PCSG01124 读取和 FPCSG01124 过滤，两个入口都是 R0、CP932。按主程序标志绑定 app0 的第 0 段，兼容独立 SELF。登记地址相对 `0x80004000` 取偏移，按实际段基址定位。已保存候选仍要求段大小相同，只额外允许 `0x81000000` 和 `0x81001000` 间的已知变化。

### 隔离库实测

- v6 开启 NGS，通过[本篇路线](../pilot/profiles/PCSG00921.json)从默认姓名到第三句。关闭 OCR，完整预翻译库建立 22,978 条索引，提示及三句正文精确命中。另用仅含前两句的库检查字幕像素和换页，第三句恢复原文。自动隐字首句未显示。日志有 NGS 未实现项，未验证全程声音和长时游玩。
- 上游在本篇标题前出现无效读取，关闭 Hook 后同样复现。关掉 NGS 也没能进入标题。尚未定位根因。
- 上游 PCSG00611 日版 01.00 使用 Luna `0x800B9DEA`、R3，在实际基址 `0x81001000` 核对四句，前三句自动隐字、定位、字幕及第四句无译文回退通过，退出码 0。测试库仅含三句。

## 复编

沿用[构建环境](BUILD.md)，保留相邻 Vita3K 的 `build/ci-windows-msvc` 依赖缓存和原有特化程序。在 x64 VS 开发环境执行。`--source` 指向具备所选提交及递归子模块的独立源码仓库。官方要求 Qt 6.11.2，设 `QTDIR` 为对应 MSVC 目录。此次 Windows 本机包使用 Qt 6.11.0 和 `build_base.py --windows-qt6110`，仅调整导出树的版本检查，参见[上游 macOS 修复说明](https://github.com/Vita3K/Vita3K/commit/c67de0c9d)。

~~~powershell
python -B build_base.py --source $OfficialRepo
python -B build_capture.py --universal --upstream
python -B package_release.py --crt $Crt --version 0.1.0-preview.7 --universal-base official

python -B build_base.py --source $ForkRepo --v6
python -B build_capture.py --universal --v6
python -B package_release.py --crt $Crt --version 0.1.0-preview.7 --universal-base v6
~~~

普通版在 `build/official/universal` 或 `build/v6/universal`，不覆盖已安装的程序。仅开发测试时，设置 `$env:LUNAVITA_VITA_SOURCE` 为对应 Git 源码路径，在第二步追加 `--pilot`。将对应 `pilot` 目录的测试 EXE 放入独立测试环境的 `local/bin`，使用[隔离测试流程](PILOT.md)。PCSG00921 取词测试使用 `--hook --inspect --luna-site luna-21d775c4ddb385aa --to third --check-hooks --db <本地库>`。正式包不含输入桥。
