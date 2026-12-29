# 在 Vita3K 中按场景加载中文

这个实验功能需要带有 qr_session.h 的 Vita3K 构建。普通版 Vita3K 不会识别会话。原有 QRpatch 补丁安装流程可以继续独立使用。

## 本地启动

使用含有日版 KS 和 GOF 的原版游戏目录、SQLite 预翻译库、Python 3.10 或更新版本和 Pillow。Windows x64 已实测。首次准备会从数据库计算断行、姓名、字符映射及 18 套位图字库，并用 QRpatch 的独立回读逻辑验证。此过程需要一些时间。后续启动复用校验过的缓存。建议首次测试使用单独的 Vita3K 便携目录。

在 LunaVita 的 translator 目录中运行下列 PowerShell 命令，按实际情况调整三个路径。

~~~powershell
$exe = 'D:\Vita3K\Vita3K-QR.exe'
$psv = 'D:\Vita3K\portable\fs\ux0\app\PCSG00614'
$db = 'D:\translations\alice.sqlite'
python -B -X utf8 qr_runtime.py run --exe $exe --psv $psv --pretrans $db --cache "$env:LOCALAPPDATA\QR-runtime"
~~~

- 只做准备时改用 prepare 并去掉 --exe。单独的原版备份文件夹可作为 --psv 输入，此时用 --title 指定游戏 ID。
- 快速启动已生成的会话可用 python qr_runtime.py launch --session 会话目录 --exe 模拟器路径。此命令不重读原库。正常使用 run 可自动响应译文更新。--font 可指定本地字体文件。默认字体由 QRpatch 选择，系统字体改变后请另选缓存目录或显式指定字体。
- 看日志中是否出现 QR session active 和 QR scene ... composed。会话和游戏版本不匹配时，模拟器会记录错误并保留日版。正常关闭游戏，再直接启动原模拟器即可回到日版。不要把会话里的 KS.QPK 手动覆盖到游戏目录。
- 缓存和日志仅供个人本机使用。缓存包含译文、字形与原游戏数据，不随代码分发。不要把缓存放入仓库、游戏 DATA 目录或公开网盘。
- 每个进程只运行一种游戏、一个会话。请勿在运行时编辑会话文件或同时对同一缓存启动多个准备任务。

## 预翻译和补译

默认完全离线。输入数据库按只读模式打开，在私有工作库中保留人工译文。--engine 可指定 machineTrans 中的一个备用机翻键，也用于选择 Luna 翻译器。人工译文优先。同一游戏、输入库路径及引擎下，成功的请求会持久化。

若需要补译，先在本机 LunaTranslator 开启 HTTP 翻译服务，使用自己的端口及翻译器 ID。下面的示例只允许为指定场景发起最多 8 次新请求。

~~~powershell
python -B -X utf8 qr_runtime.py prepare --psv $psv --pretrans $db --cache "$env:LOCALAPPDATA\QR-runtime" --endpoint http://127.0.0.1:12345/api/translate --engine ENGINE_ID --scene 320 --limit 8 --timeout 5
~~~

使用相同 --engine 启动 run 可复用缓存，无需重复传入 --endpoint。服务只接受本机回环地址，Luna 自己选用的翻译器仍可能向外部发送原文。仅在你接受该行为时启用。请求失败会停止该批预取，保留可用的本地译文。--scene 可重复使用，接受 AKB 场景名或 QPI 索引。它只限制新请求，不限制预翻译库覆盖范围。跳过注释、开发测试场景、带姓名宏或不可安全还原说话人前缀的缺句。选项仍使用预翻译库。未命中保留日文。

当前补译发生在准备阶段，启动后固定本次会话。没有逐句联网等待或刷新已显示对白。图片化字幕、菜单 TGA 和系统 CSV 不在此次覆盖范围内。

## 数据流和保护

1. 根据 profiles/index.json 选择 Alice、Crimson Empire、魔法使、Peter Pan 或 12ji 配置。保留各自的说话人、标点、姓名和宏规则。
2. 以 QPI 索引标识脚本。QRpatch 对日文脚本的正文、姓名和选项生成有序的原文字节范围与译文字节，重新计算 AKB 容量、QPI 偏移及 GOF 字形。生成参考包后逐一比对重建结果。参考包位于临时工作目录。
3. 会话内的 KS.QPK 为预留空间的原文模板。scenes.bin 储存原文字节范围、译文及校验信息。QRL1 使用小端整数。会话编译时逐项校验，启动器验证 SHA-256，模拟器核对原版和会话资源的 CRC32。只使用可信本地生成的会话。
4. Vita3K 启动器只在子进程设置 VITA3K_QR_SESSION。只读打开和文件长度查询共同使用四个虚拟资源。游戏首次读取场景时，模拟器解压原脚本、合并替换、检查目标 CRC、重新压缩并按实际读取区间拷入缓冲区。重复和分块读取复用同一结果。加载失败时不会退回拼接不兼容的原始片段。
5. 测试可运行 python -B -m unittest discover -s runtime -v，使用虚构数据和 127.0.0.1 测试服务。Vita3K 仓库的 vita3k/io/tests/qr_replay.cpp 可链接 miniz 做离线回放，参数依次为会话目录、原版 DATA 路径和游戏 ID。

12ji 预翻译库仅覆盖部分路线，缺失选项和分支属于预期情况。五个配置均验证了离线构建和原生读取回放，实际游玩验证限 Alice 的序章及开场。
