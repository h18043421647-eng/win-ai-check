# Win AI Check

**Windows AI 开发环境自检工具 · v0.2.0 预览版**

想知道为什么终端找不到某个命令？点击「开始检测」，查看本机有哪些开发工具、哪里需要排查。选择一行，可以复制对应的终端验证命令。默认离线，无需管理员权限、API 密钥或额外的 Python 运行依赖。

![Win AI Check 检测清单与 Git 缺失排查示例](docs/preview.png)

*界面截图来自 Linux 图形测试环境，使用模拟数据演示缺少 Git 的情况。Windows 字体和控件外观可能略有不同。*

## 在 Windows 上运行

**已有 Python** · 下载仓库的 [ZIP 源码](https://github.com/h18043421647-eng/win-ai-check/archive/refs/heads/main.zip)，解压后在包含 gui.py 的文件夹中打开 PowerShell。

    py -V
    py -m tkinter
    py gui.py

第二条命令应打开 Tk 示例窗口，关掉它再运行第三条。需要 Python 3.9+ 和 Tk，推荐使用带 Tcl/Tk 的 [Python 官方 Windows 安装包](https://www.python.org/downloads/windows/)。如果只有 python 命令，把上面的 py 换成 python。

**使用打包版** · 在 [GitHub Actions](https://github.com/h18043421647-eng/win-ai-check/actions) 中打开 main 分支成功完成的 Windows 构建。若有 WinAICheck-Windows-x64 产物，登录 GitHub 下载，解压后检查同目录的 SHA-256 文件和 EXE，再双击 EXE。构建产物保留 14 天。预览版没有代码签名，请核实来源并保留系统安全防护。

## 读懂结果

| 检测对象 | 结果说明 |
| --- | --- |
| Node.js、npm、Python、Git | 环形数字只统计这四项中状态为「已找到」的数量。缺少其中一项不一定影响你的项目。 |
| Codex CLI、Claude Code、Gemini CLI | 未找到时标为「可选」。桌面应用、网页版、WSL 环境与 Windows CLI 分开安装。 |
| 「待确认」 | 例如只找到 npm、遇到 Python 应用执行别名、版本无法解析或 API 拒绝访问。查看右侧说明。 |
| 「有响应」 | 收到 HTTP 2xx 或匿名请求常见的 401。无法判断用户登录、账户权限、可用额度或模型可用性。 |

- **默认**只搜索环境变量 PATH 中的绝对目录，不执行被检测的命令。跳过相对路径和直接写出的 UNC 路径。修改 PATH 后请重新打开终端和本程序。
- **读取版本**仅在信任本机 PATH 时启用。程序会在临时目录运行找到的 EXE 的 --version，单个命令限时 5 秒。外部程序自行决定是否联网或读写本地配置。对 Windows 的 cmd、bat、ps1 启动脚本，仅读取相邻 node_modules 下匹配的 package.json，其他布局可能无法识别。报告只保留数字版本。
- **检查 API 连接**仅在服务支持地区启用。分别向 api.openai.com 和 api.deepseek.com 的 /v1/models 发送一次无密钥 HTTPS GET 请求。对方可见来源 IP。不会跟随重定向或调用模型，未使用系统 HTTP 代理。网络测试可能与浏览器结果不同。
- **导出报告**将本次结果写入新 JSON 文件，保留已有文件。包括时间、运行时 Python 版本、工具状态、版本及建议，不写入安装路径、原始终端输出或 API 密钥。打包版的运行时 Python 属于应用本身。分享前请检查内容。
- 快捷键：F5 重新检测，Ctrl+S 导出报告，选中列表后用上下方向键切换行。

## 命令行

    py check.py
    py check.py --versions
    py check.py --network
    py check.py --report

可组合使用。--report 在当前目录创建 diagnosis.json。GUI 和命令行使用同一套检测逻辑。

## 测试与构建

在 Windows x64 上准备 Python 3.12，先确认 py -3.12 -V 可用。以下命令在项目目录建立独立构建环境。安装打包工具需要联网。

    py -3.12 -m venv .venv
    .\.venv\Scripts\python.exe -m unittest -v
    .\.venv\Scripts\python.exe gui.py --smoke-test
    .\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
    .\.venv\Scripts\python.exe build_windows.py

构建脚本使用 PyInstaller 生成 dist\WinAICheck-0.2.0.exe，启动 EXE 自动执行一次离线检测，成功后写入同名 .exe.sha256 文件。可用下面的命令核对摘要。

    Get-FileHash .\dist\WinAICheck-0.2.0.exe -Algorithm SHA256
    Get-Content .\dist\WinAICheck-0.2.0.exe.sha256

不修改系统 PATH 或注册表。关闭程序后删除下载、解压或构建的项目目录即可卸载，另存的报告自行保留。反馈问题时请附 Windows 版本、复现步骤和期望结果，避免提交个人路径或凭据。

[MIT License](LICENSE)
