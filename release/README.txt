LunaVita  |  Windows x64  |  0.1.0-preview.7

【适用平台】仅适用于 Windows x64 版 Vita3K 模拟器，不支持 PS Vita 实机。

【游戏内菜单】在游戏窗口按 F8 呼出 LunaVita 菜单。
外挂字幕可拖动位置、滚轮调字号，再按 F8 保存并返回。遮罩模式可取色和框选。
QuinRose 原生内嵌换字体后按 Enter 保存，回到游戏存档并重启后生效。

已经能用原版 Vita3K 玩游戏？退出原版后，双击 LunaVita.cmd 即可。
首次使用请完整解压到新的可写目录，保留 app 文件夹，不要覆盖旧版。

1. 用原版 Vita3K 安装固件、字体包、游戏和许可，建立用户并确认能进游戏。
2. 退出原版。打开 LunaVita.cmd，核对游戏库位置和存档用户。
   默认数据目录是 %APPDATA%\Vita3K\Vita3K。自定义位置请点「选择目录…」，
   选择原版程序目录、含 ux0 的目录或 ux0 本身。旧便携版可选 portable\fs。
3. 重要：共用原版存档，Hook 试跑也可能自动保存。
   点「打开存档目录」，把 savedata 复制到另一处备份后再继续。
   切勿同时运行原版和翻译版。切换游戏库或存档用户用 Change-Library.cmd。
4. 点「使用此游戏库」，选择游戏。模式按兼容范围从广到窄排列。
   默认是手动 / OCR。想直接取词，点「Hook 试跑」。有预翻译库可先点
   「选预翻译库…」，对照原文和译文。先试已有入口或「Luna 登记」。
   登记参数已固定，请逐条核对是否能跟上对白。没有合适入口也能点
   「自动搜索 Hook」，推进 3–6 句后关闭游戏，输入日文片段筛选候选。
   试跑核对原文后点「保存用于启动」。请保留 app/local/pilot/runs 下的
   对应记录，含游戏原文，不要上传。下次使用请选 Hook 纯色遮罩或自动定位。
5. 点「保存并启动游戏」。有 SQLite 译文库就点「浏览」选自己的文件。
   人工库和单一 Flamecho 译文可留空翻译器 ID。误配时可关闭辅助匹配。
   没有译文库时，需另外配置并启动 LunaTranslator 的本机翻译服务。

游戏、固件和存档保留在所选库。LunaVita 自带翻译所需的模拟器程序和 Python，
单独保存配置和日志。翻译功能不覆盖游戏包。卸载新包前请保留自己的设置和译文。
中文字体来自 Windows，画面 OCR 需要日语 OCR 组件。
更详细的说明见 GUIDE.md，其中的命令从 app 目录运行。
源码和更新  https://github.com/erobug/LunaVita
LunaVita 代码许可为 GNU GPL 第 3 版，详见 LICENSE。另有标注的文件沿用各自许可。
第三方软件及对应源码见 THIRD_PARTY_NOTICES.md 和 licenses\SOURCES.txt。
反馈游戏兼容性  https://github.com/erobug/LunaVita/issues/new?template=compatibility.md
