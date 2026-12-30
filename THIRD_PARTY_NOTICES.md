# LunaVita 许可、第三方声明与对应源码

Copyright © 2026 erobug and LunaVita contributors.

LunaVita 原创代码及文档以 [GNU General Public License 第 3 版](LICENSE)（SPDX `GPL-3.0-only`）提供，另有声明的文件保留各自许可。可以按 GPL 使用、研究、修改和再分发，包括商业使用。程序按现状提供，不提供适销性或特定用途适用性等保证。具体权利与义务见许可全文。

This program is free software. You can redistribute it and/or modify it under the terms of version 3 of the GNU General Public License as published by the Free Software Foundation. It is distributed **without any warranty**, including the implied warranties of merchantability and fitness for a particular purpose. See the included [GNU GPL](LICENSE) for details. File-specific notices and third-party licenses remain in effect.

## preview.7 发行包

本节补充 [v0.1.0-preview.7](https://github.com/erobug/LunaVita/releases/tag/v0.1.0-preview.7) 的 official 和 v6 两个 Windows x64 包。**包含 Luna 登记表的 `Vita3K-Universal.exe` 整体按 GPL 第 3 版分发。** 旧包 `licenses/SOURCES.txt` 中的 “GPLv2 or later” 描述 Vita3K 上游代码。旧包 `QR-NOTICE.md` 中的学习研究用途表述不限制本项目作者在 LunaVita 中以 GPL 授权的工具代码。

| 下载或构建的内容 | 对应源码与构建方法 |
|---|---|
| 两个包的补丁、配套程序和构建脚本 | [发布标签源码](https://github.com/erobug/LunaVita/tree/v0.1.0-preview.7) · [下载源代码 ZIP](https://github.com/erobug/LunaVita/archive/refs/tags/v0.1.0-preview.7.zip) · [Windows 构建说明](https://github.com/erobug/LunaVita/blob/v0.1.0-preview.7/docs/BUILD.md) · [复编两种 Universal](https://github.com/erobug/LunaVita/blob/v0.1.0-preview.7/docs/UPSTREAM.md) |
| official 的 Universal | [Vita3K/Vita3K 482b41a79](https://github.com/Vita3K/Vita3K/tree/482b41a791e384e49c85821ba73c93fe9b040382) |
| v6 的 Universal | [erobug/Vita3K efdcfb317](https://github.com/erobug/Vita3K/tree/efdcfb317b44ff9f5cb85ea8b8967ab5365a6635) |
| 两包的引擎特化和旧入口 | [erobug/Vita3K 070ebb2fc](https://github.com/erobug/Vita3K/tree/070ebb2fcf1a4625f557e35760b0e17b8b1a1f7f) |

原包记录的 LunaVita 提交 `1d90a8b1` 和发布标签指向的 `e35f44de` 具有相同的 Git 文件树 `6e71cc653a2cbaf7638357067fe3f7323124bf7b`。复编时还需按上表取得对应的 Vita3K 源码和递归子模块。其他版本请以各自包内的 `licenses/SOURCES.txt` 为准。

## 上游代码与改动

- **Vita3K** © Vita3K team。相关上游源文件声明 GPL-2.0-or-later，保留原有文件头和 [GPLv2 全文](https://github.com/erobug/LunaVita/blob/universal/emulator/COPYING.txt)（包内 `app/local/bin/COPYING.txt`）。LunaVita 修改了取词、绘制、菜单和会话资源读取等部分。各版本改动和日期可在[补丁历史](https://github.com/erobug/LunaVita/commits/universal/emulator/)核对。
- **[LunaTranslator / LunaHook](https://github.com/HIllya51/LunaTranslator)** © LunaTranslator contributors。基于 [0266c840](https://github.com/erobug/LunaTranslator/tree/0266c8402cce6ea6d7e51d0398fb1cd1ddf9177b/src/NativeImpl/LunaHook/LunaHook) 适配 Vita3K 登记表、读取器、过滤器、字符映射等，相关移植文件标注 GPL-3.0-only。见[移植记录](https://github.com/erobug/LunaVita/blob/universal/emulator/LUNA-NOTICE.txt)（包内 `licenses/LunaTranslator.txt`）。实时翻译通过用户另行运行的 LunaTranslator 服务完成。
- **QuinRose 工具**。LunaVita 中由 erobug 提供的工具副本按 GPL-3.0-only 授权，详见[副本说明](https://github.com/erobug/LunaVita/blob/universal/translator/NOTICE.md)（包内 `licenses/QR-NOTICE.md`）。不涉及独立仓库中的其他文件。

## Windows 运行库

第三方库保留各自的版权与许可。下列路径相对于 Windows 包根目录。原 preview.7 包缺少的 LGPL 文本可直接从本页下载。

| 组件 | 许可及来源 |
|---|---|
| Qt 6.11.0 | © The Qt Company Ltd. and other contributors。动态链接 Qt Core、Gui、Widgets、Network、Multimedia、SVG 及插件，采用 [LGPLv3](licenses/LGPL-3.0.txt) 及其引用的 [GPLv3](LICENSE)。[对应源码与子模块](https://download.qt.io/archive/qt/6.11/6.11.0/submodules/) · [第三方声明](https://doc.qt.io/qt-6/licenses-used-in-qt.html) |
| FFmpeg 7.1.3 | © FFmpeg developers。随 Qt 部署的 avcodec、avformat、avutil、swresample 和 swscale 动态库采用 [LGPL-2.1-or-later](licenses/LGPL-2.1.txt)。[n7.1.3 源码](https://github.com/FFmpeg/FFmpeg/tree/n7.1.3) · [FFmpeg 许可说明](https://ffmpeg.org/legal.html) · [Vita3K 的 FFmpeg 构建依赖](https://github.com/Vita3K/ffmpeg-core) |
| CPython、Tcl/Tk 和 Pillow | [Python](https://www.python.org/downloads/source/) 及 Tcl/Tk 的声明见 `app/python/LICENSE.txt`。[Pillow](https://github.com/python-pillow/Pillow) 及所含第三方库见 `licenses/Pillow.txt` |
| Vita3K 构建依赖 | 固定基底的 `external/` 及递归子模块保留各自声明。vcpkg 安装的组件见 `licenses/vcpkg/`。补充声明包和新版打包器另收录 `licenses/Vita3K/` 下的许可文件 |
| Windows、Microsoft Visual C++ 运行库 | 适用 Microsoft 的相应条款。[Visual C++ Redistributable](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files) · [Windows ICU](https://learn.microsoft.com/en-us/windows/win32/intl/international-components-for-unicode--icu-) |
| Discord Game SDK | © Discord Inc.，适用 [Discord 开发者条款](https://support-dev.discord.com/hc/en-us/articles/8562894815383-Discord-Developer-Terms-of-Service) 和 [SDK 文档](https://discord.com/developers/docs/game-sdk/sdk-starter-guide) |

Qt、FFmpeg 的共享库可替换为接口兼容的修改版。请先退出程序，备份 `app/local/bin/`，再替换相应 DLL 及匹配的插件。允许为调试这些修改进行必要的逆向工程。再分发时应保留相关声明，按所用许可证提供对应源码和重新构建所需的材料。

## 游戏与翻译内容

游戏本体、截图中的游戏画面、角色、原文、固件、游戏许可、外部字体和译文库等权利归各自权利人。LunaVita 的软件许可不授予这些第三方内容的使用或再分发权。翻译服务另受所选服务商条款约束。
