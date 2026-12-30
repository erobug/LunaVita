# 在 Windows 上构建 LunaVita

新版 Universal 请先看[官方上游主包与 v6 兼容包](UPSTREAM.md)。下面保留 preview.6 基底和引擎特化程序的构建步骤。

本页按首次配置一套独立便携环境的顺序编写。所有命令在 **x64 版 Visual Studio 开发者 PowerShell** 的 `LunaVita` 根目录运行。示例构建 Universal，其他入口替换最后的构建参数即可。

## 1. 工具与目录

- Windows x64、Git、Visual Studio 的「使用 C++ 的桌面开发」、MSVC x64、含 C++/WinRT 的 Windows SDK、CMake 3.22+、Ninja、vcpkg。下文沿用开发环境的 `x64-windows-static-md` 配置。首次拉取子模块和安装构建依赖需要网络。
- [固定版本的 Vita3K 构建说明](https://github.com/erobug/Vita3K/blob/070ebb2fcf1a4625f557e35760b0e17b8b1a1f7f/building.md)要求 Qt 6.11 或更新版本，选择 **MSVC 2022 64-bit** 组件。确认 Qt 安装目录中有 `bin/windeployqt.exe`。
- 推荐 64 位 Python 3.11+，包含 Tcl/Tk、`python.exe`、`pythonw.exe`。启动器可用 3.10，完整测试使用 3.11 引入的 `unittest.TestCase.enterContext`。安装 [Pillow](../requirements.txt)。使用虚拟环境时从已激活的终端运行脚本，保证两个 Python 程序来自同一环境。
- Windows 需具备简体中文字体，检查 `C:\Windows\Fonts` 下的 `msyh.ttc` 或 `simhei.ttf`。F8 菜单和默认字幕也会用到它们。GXM 字形识别、画面识别和独立 OCR 还需 Windows 日语 OCR 语言包，直接 Hook 无需启动 OCR。

建议使用较短且不含空格的项目路径。当前增量脚本依赖 Ninja 命令中的源文件路径和 MSVC 参数格式。同级目录示例为 `D:\src\LunaVita`、`D:\src\Vita3K`。仅开发后台测试需要第三个同级目录 [VitaPilot](PILOT.md#搭建测试版)。

~~~powershell
Get-Command git, cl.exe, link.exe, cmake, ninja, python.exe, pythonw.exe
python -m pip install -r requirements.txt
~~~

## 2. 准备固定版本

[构建脚本](../build_capture.py)使用 [erobug/Vita3K 的 pr1-own 分支](https://github.com/erobug/Vita3K/tree/070ebb2fcf1a4625f557e35760b0e17b8b1a1f7f)中的 4558 版。以下命令适用于全新的工作目录。已有个人开发副本时，保留其工作状态，另选空目录准备这一对项目。若同级副本已经是下列版本并且子模块齐全，可跳过克隆和切换。

~~~powershell
git clone --branch pr1-own https://github.com/erobug/Vita3K.git ..\Vita3K
git -C ..\Vita3K switch --detach 070ebb2fcf1a4625f557e35760b0e17b8b1a1f7f
git -C ..\Vita3K submodule update --init --recursive
git -C ..\Vita3K rev-parse HEAD
~~~

## 3. 编译一次原版，保留对象文件

把 Qt 示例路径替换为实际路径。`VCPKG_ROOT` 应指向已安装 vcpkg 的根目录，含 `scripts/buildsystems/vcpkg.cmake`。若开发者环境尚未设置该变量，先按实际位置设置，例如 `$env:VCPKG_ROOT = 'C:\vcpkg'`。

~~~powershell
$qt = 'C:\Qt\6.11.0\msvc2022_64'
$env:Path = "$qt\bin;$env:Path"
$toolchain = Join-Path $env:VCPKG_ROOT 'scripts/buildsystems/vcpkg.cmake'
$build = '..\Vita3K\build\pr1-own'
cmake -S ..\Vita3K -B $build -G "Ninja Multi-Config" `
  "-DCMAKE_PREFIX_PATH=$qt" "-DCMAKE_TOOLCHAIN_FILE=$toolchain" `
  -DVCPKG_TARGET_TRIPLET=x64-windows-static-md
cmake --build $build --config Release --target vita3k
~~~

检查 `$build` 下是否同时存在 `build-Release.ninja`、`CMakeFiles/impl-Release.ninja`、`bin/Release/Vita3K.exe` 和本次编译的对象与库。默认的 `windows-vs2022` 预设产生另一种工程格式，无法供此脚本复用。请保留同级源码与构建目录，后续增量构建沿用相同的编译器和环境。

## 4. 准备便携环境

以下复制命令仅用于首次初始化空的 `local/bin`。请关闭模拟器。只复制本次构建的运行文件和资源，不要混入其他安装的配置、存档或缓存。

~~~powershell
$release = '..\Vita3K\build\pr1-own\bin\Release'
New-Item -ItemType Directory -Force .\local\bin\portable
foreach ($item in 'Vita3K.exe','*.dll','data','icons','plugins','shaders-builtin','translations','COPYING.txt') {
    Copy-Item -Path (Join-Path $release $item) -Destination .\local\bin -Recurse
}
.\local\bin\Vita3K.exe
~~~

1. 先建 `portable` 目录再启动，Vita3K 会以此作为配置和存储位置。使用自己的固件、日版原作及相应许可，完成初始设置。先用未改动的 `Vita3K.exe` 确认游戏可正常进入，随后完全退出。
2. 检查 `local/bin/portable/config.yml` 中只有一行顶层的 `pref-path`，指向该便携目录下 `fs` 的绝对路径。例如 `pref-path: D:/src/LunaVita/local/bin/portable/fs`。换目录后重新检查。
3. 游戏应在 `local/bin/portable/fs/ux0/app/<游戏ID>/`，包含 `eboot.bin` 和 `sce_sys/param.sfo`。启动器检查 ID、目录重定向和 `ux0/patch/<游戏ID>`。遇到独立更新目录会退出。请为目标版本准备独立副本，保留日常环境和存档。
4. 若缺 Qt 平台插件，先检查 `plugins/platforms` 和构建时的 `windeployqt.exe`。原版能运行后，再处理翻译入口问题。

## 5. 构建所需入口

~~~powershell
python -B build_capture.py --universal
~~~

此命令自动调用 [prepare_emulator.py](../prepare_emulator.py)。首次通过 `git archive` 导出固定版本和依赖至 `build/Vita3K`，然后应用 [emulator](../emulator) 中的文件和补丁。后续重用本项目的生成树。需要单独检查导出和补丁时运行 `python -B prepare_emulator.py ..\Vita3K`。修改源码应在 LunaVita 的 `emulator/` 或 `translator/` 内进行，生成树中的修改可能被覆盖。相邻 Vita3K 与 QRpatch 不接收 LunaVita 补丁。

| 附加参数 | `local/bin/` 中的输出 | 适用入口 |
|---|---|---|
| `--universal` | `Vita3K-Universal.exe`、`LunaVita-OCR.exe` | [Universal](UNIVERSAL.md) 和[玩家搜索](GUIDE.md#自动搜索-hook) |
| `--universal --pilot` | `Vita3K-Universal-Pilot.exe`，缺少 OCR 时补齐 | [后台测试](PILOT.md) |
| `--menu` | `Vita3K-Luna.exe` | [QR 原生回填](../translator/docs/RUNTIME.md) |
| `--qr-subtitles` | `Vita3K-QR-Subtitles.exe` | [QR 字幕](QR-SUBTITLES.md) |
| `--mpk` | `Vita3K-MPK.exe` | [MAGES 原生样例](MPK.md) |
| `--subtitles` | `Vita3K-Subtitles.exe` | [MAGES 开场字幕](SUBTITLES.md) |
| 不加参数 | `Vita3K-Capture.exe` | [早期取词与 OCR](CAPTURE.md) |

每次选表中一行。准备多个入口时分次构建。启动器和 C++ 端需要使用同一版协议，更新源码后重新构建会用到的入口。上游完整工程可参考 `build/Vita3K/building.md`，请使用独立构建目录。日常启动器查找的是表中的文件名。

现在可以回到[首次启动](GUIDE.md#首次启动)。若出现 `StopIteration`，先核对工作路径中是否有空格、编译器是否为 `cl.exe`、构建目录和生成器是否与第 3 步一致。

## 6. 组装 Windows x64 预览包

此步骤供维护者使用。先按上表分别构建 `--universal`、`--menu`、`--qr-subtitles`、`--subtitles`、`--mpk` 和无参数的采集入口。使用标准安装的 64 位 CPython、Tcl/Tk 和 Pillow。当前打包验证环境为 Python 3.15.2、Tk 9.0、Pillow 13.0.0、Qt 6.11.0 和 VC145 x64 CRT。打包器用 `hashlib.file_digest`，需要 Python 3.11 或更新版。

~~~powershell
$crt = Get-ChildItem "$env:VSINSTALLDIR\VC\Redist\MSVC\*\x64\Microsoft.VC*.CRT" -Directory |
    Sort-Object FullName -Descending | Select-Object -First 1
python -B -X utf8 package_release.py --crt $crt.FullName --version 0.1.0-preview.6 --universal-base pr1-own
~~~

[打包脚本](../package_release.py)从固定版本的 Release 目录取运行资源，从 `local/bin` 仅取指定的七个程序，另外写入 [启动入口](../release/portable_start.py)、当前 Git 版本的源码链接和依赖声明。请在已提交的干净源码树中打包。脚本使用项目根目录的已跟踪运行脚本，更新运行文件清单后要复查压缩包内容。

请保留 `build/Vita3K` 及所选 `build/official/src` 或 `build/v6/src` 导出树。打包器从固定版本的 `external/` 提取许可和版权声明。包根目录包含 [LICENSE](../LICENSE) 和 [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md)，`licenses/` 下包含 GPL、LGPL、移植说明、依赖声明和源码索引。Qt/FFmpeg 的版本说明对应本次验证的 Windows SDK，切换 SDK 时请重新核对实际部署的 DLL、许可和源码链接。系统组件 `icuuc.dll` 由 Windows 提供。请勿手动将系统目录的 DLL 复制进包。

产物为 `build/release/*.zip` 与 `.zip.sha256`。源码开发环境的 `local/bin/portable` 仍供独立测试使用。**发布包不能带这个目录。** Windows 版 Vita3K 4558 在检测到它时会强制覆盖 `pref-path`。发布包将游戏库选择保存在 `app/local/library.json`，只在自己的 `app/local/bin/config.yml` 写路径和用户设置，不把原版安装程序或原版配置复制进来。

将 ZIP 解压到新目录，从 `app` 执行 `.\python\python.exe -B -X utf8 portable_start.py --check`，再用 `LunaVita.cmd` 确认游戏库。使用独立测试库验证启动、用户选择和切换，核对 `local/bin/vita3k.log` 中的 `VitaFS path`。分发前确认包内无 `portable`、个人配置、存档、游戏许可、固件、字体、数据库或日志。核对相应版本的源码可获取性、第三方分发条款和许可文件后再公开发布。
