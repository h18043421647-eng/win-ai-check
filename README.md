# Win AI Check

Windows AI Development Environment Diagnostic Tool

Windows AI 开发环境自检工具 · 0.1 预览版

只需 Python 3.9+ 标准库。在解压目录打开 PowerShell，先执行前两行进行检查。第三行可选，用于保存报告，第四行运行测试。

    py -V
    py check.py
    py check.py --report
    py -m unittest -v

没有 py 时可用 python 代替。两者都没有时先从 https://www.python.org/downloads/windows/ 安装 Python。无需管理员权限或 pip。

默认离线。检查 Node.js、npm、Python、Git、Codex、Claude、Gemini 命令是否可找到，不运行这些命令。命令存在不保证版本兼容或已登录。桌面应用可以独立于 CLI 安装。输出中的 Python 版本是实际运行脚本的版本。

--report 在当前目录新建 diagnosis.json，不覆盖旧报告。报告不包含用户名、安装路径或密钥。反馈问题时请注明 Windows 版本、执行命令和预期结果，分享前检查隐私。

## 可选网络检查

仅在服务支持的地区和网络中使用。执行 py check.py --network 会直接向 api.openai.com 和 api.deepseek.com 的 /v1/models 各发送一个无密钥 HTTPS GET 请求。对方可见来源 IP。不会读取 API 密钥、调用推理或跟随重定向。401 等状态表示收到了 HTTP 响应，无法据此确认账号权限或可用余额。此检查不自动使用 HTTP 代理设置。

## 开发与卸载

测试使用模拟网络。欢迎提交可复现的问题。当前版本尚待 Windows 实机验证。删除解压目录和自行保存的报告即可移除工具，无系统配置改动。

## 许可证

[MIT](LICENSE)
