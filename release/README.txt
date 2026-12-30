LunaVita  |  Windows x64  |  预览版

请先完整解压，建议放在 D:\Games\LunaVita 这样的可写目录。
保留两个入口和 app 文件夹的相对位置。无需安装 Python、Qt 或编译工具。

01-Setup-Vita3K.cmd   首次设置和安装游戏
  在此便携版中安装自己取得的 Vita 固件和字体包。保留默认的存储位置。
  安装自己的日版游戏和相应许可，确认能进入对白，然后完全退出模拟器。
  不要用上游自动更新覆盖本包。

02-LunaVita.cmd       日常游玩
  选择游戏 ID。先选「外挂 · 自动定位」→「Hook 试跑」核对原文。
  退出试跑，点「保存并启动游戏」。离线时浏览自己的 SQLite 译文库。
  没有译文库时，需另外配置并启动 LunaTranslator 的本机翻译服务。
  取词正确但日文还在？切换到「外挂 · Hook 纯色遮罩」。
  在游戏设置里调低对话框透明度，让底色更实。按 F8 选「随字幕」，
  在没有文字处取色，再调整范围。没有可用 Hook 时可试手动 / OCR。
  OCR 需要安装 Windows 日语 OCR 组件。QuinRose 内嵌需对应的预翻译库。

本包不含游戏、固件、许可、字库、译文库或 LunaTranslator。
请安装 Windows 简体中文字体。找不到游戏时先核对 01 中的安装位置。
配置和存档在 app\local\bin\portable。升级前请关闭程序并备份 app\local。
详细说明见 GUIDE.md，命令示例在 app 目录运行。
源码和更新  https://github.com/erobug/LunaVita
第三方软件说明见 licenses\SOURCES.txt。
