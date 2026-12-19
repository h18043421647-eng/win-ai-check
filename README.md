# Win AI Check

**Windows x64 开发环境自检工具** · [下载 v1.0.0](https://github.com/h18043421647-eng/win-ai-check/releases/tag/v1.0.0) · [English guide](docs/English.md) · [MIT](LICENSE)

想知道终端为什么找不到 Git，桌面版 DeepSeek Harness 是否需要另装 Node.js，或者电脑能否装下一个 7B 模型？打开 Win AI Check，点击「开始检测」即可查看本机信息。界面支持浅色和深色模式，默认离线，免安装，无需管理员权限或 API 密钥。

![开发工具页，选中未找到的 Git 后显示排查建议和验证命令](docs/preview.png)

## 第一次使用

1. 从 [GitHub Releases](https://github.com/h18043421647-eng/win-ai-check/releases/latest) 下载 **WinAICheck-1.0.0.exe** 和同名 .sha256 文件，无需安装 Python。
2. 此版本未签名。请核对下载来源和 SHA-256，保留系统安全防护。在下载目录打开 PowerShell，比较下面两条命令输出的 64 位十六进制摘要，忽略字母大小写。如果不一致，请勿运行。
3. 双击 EXE，先不勾选可选检查。选择有提示的条目，按右侧建议排查。修改 PATH 后需重启工具和终端。

    Get-FileHash .\WinAICheck-1.0.0.exe -Algorithm SHA256
    Get-Content .\WinAICheck-1.0.0.exe.sha256

## 检测范围

| 页面 | 能检查什么 | 如何理解结果 |
| --- | --- | --- |
| 开发工具 | Node.js、npm、Python、Git，以及可选的 Codex CLI、Claude Code、Gemini CLI | 圆环只统计前四项。命令可见不能证明已登录。未安装可选 CLI 不算异常。 |
| DeepSeek Harness | Windows 安装记录、dsh 启动命令、本地 npm 包声明的 Node.js 要求 | 桌面版自带运行环境，CLI 注册可选。可能无法识别便携版、npx 缓存或非标准目录。 |
| 本地模型 | 物理内存、NVIDIA 显存、驱动支持的 CUDA 版本、nvcc 版本 | 驱动与 Toolkit 分开检测。缺少编译器不代表不能运行预编译应用。 |
| API 延迟 | OpenAI 和 DeepSeek 的匿名 HTTPS 响应码与单次耗时 | 401 表示收到身份验证提示。此结果不能说明账户权限、额度、推理性能或长期网络质量。 |

### 估算本地模型容量

![深色模式下的 7B Q4 容量估算面板](docs/models.png)

*两张截图均在 Linux 图形测试环境中使用模拟数据生成，展示界面与排查流程。实际检测结果取决于本机。*

拖动滑块选择 1.5B、3B、7B、8B、14B、32B 或 70B，然后切换 Q4、Q8、FP16。左侧选中 GPU 可看显卡名称、驱动和可用容量。

**计算方法**　用参数量分别乘以 0.62、1.1 或 2 字节，换算成 GiB 后加 1.5 GiB 固定开销。比较当前可用内存和空闲显存各自的 85%。例如 7B Q4 约需 5.5 GiB，建议至少有约 6.5 GiB 可用空间。多卡取空闲容量最高的一张，不跨卡或跨内存池相加。

这是短上下文、单路推理的粗略初筛。上下文长度、KV 缓存、架构、量化格式和运行后端都会影响实际占用。工具不会下载或加载模型，也不会测量每秒生成速度。AMD 和 Intel 显存暂不纳入估算。

### 三项可选检查

- **读取版本**会在临时工作目录调用找到的 EXE 的 --version。**显卡与 CUDA**会查询 nvidia-smi、系统 CUDA 驱动接口和 nvcc。外部命令超时设为 5 秒，仅在信任本机 PATH 时开启。这些进程能以当前用户权限运行，行为由其自身决定。Windows 批处理与 PowerShell 启动脚本不会自动执行。
- **DSH 兼容性**随「读取版本」启用。仅读取启动脚本旁 node_modules 中匹配的 @deepseek-ai/dsh/package.json。支持含完整三段版本号的比较符、^、空格交集及 || 并集。无法解释的范围或版本会显示未知。没有固定的通用 Node.js 门槛。参考 [DSH 桌面端](https://github.com/deepseek-ai/deepseek-harness/blob/master/apps/desktop/README.zh.md) 与 [CLI 清单](https://github.com/deepseek-ai/deepseek-harness/blob/master/apps/cli/package.json)。
- **API 连接**仅在服务支持地区开启。向 api.openai.com 和 api.deepseek.com 各发送一次无密钥的 HTTPS GET /v1/models 请求，服务可见来源 IP。不调用推理、不跟随重定向、不自动套用浏览器 HTTP 代理。耗时包括 DNS、连接、TLS 和等待响应头。网络检查不自动重试。

### 隐私和报告

默认检查 PATH 中的绝对目录、Windows 卸载列表中的 DSH 注册信息和物理内存。跳过显式 UNC 路径及相对目录。程序不修改系统 PATH、注册表或 DSH 配置，不索取密钥。报告是保存在本机的新 JSON 文件，包含时间、运行时 Python、结果、版本、容量与建议，可能包括 GPU 型号及 API 响应信息，不包含安装路径、密钥或原始命令日志。分享前请自行检查。

快捷键为 F5 重新检测、Ctrl+S 导出、Ctrl+1 至 Ctrl+4 切换页面。在列表中可用上下方向键选择条目。

## 从源码运行与构建

只运行源码时使用 Python 3.9+ 标准库，GUI 需要 Tk。推荐 [Windows Python 3.12 x64](https://www.python.org/downloads/windows/)。在项目根目录运行，Tk 测试窗口出现后先关闭它。

    py -V
    py -m tkinter
    py gui.py

命令行支持单独或组合使用 --versions、--gpu、--network 和 --report。最后一项在当前目录新建 diagnosis.json，已有文件会保留。打包 EXE 中的 Python 仅供应用运行。

    py check.py
    py check.py --report
    py check.py --versions --gpu

在独立环境中测试并构建，需要联网下载构建依赖。

    py -3.12 -m venv .venv
    .\.venv\Scripts\python.exe -m unittest -v
    .\.venv\Scripts\python.exe gui.py --smoke-test
    .\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
    .\.venv\Scripts\python.exe build_windows.py

构建生成 dist 目录下的单文件 EXE，经离线启动检测后生成 SHA-256。每次 main 推送和拉取请求均运行 Windows 测试与打包。只有本仓库指定的 v1.0.0 发布提交在通过后才发布附件。

**卸载和回退**　退出程序，删除已下载的 EXE 或自行构建的目录，无需卸载驱动或修改注册表。报告可单独保留。需要旧版时可取回 [v0.2.0 源码](https://github.com/h18043421647-eng/win-ai-check/tree/397ceae0948e6f840ed489be9bd26a9f8f9424bf)。

欢迎在 [Issues](https://github.com/h18043421647-eng/win-ai-check/issues) 提供 Windows 版本、复现步骤和预期结果，请勿上传个人路径、密钥或未检查的报告。
