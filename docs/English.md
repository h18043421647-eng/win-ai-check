# Win AI Check 1.0.0

[中文说明](../README.md) · [Windows x64 downloads](https://github.com/h18043421647-eng/win-ai-check/releases/latest) · [MIT](../LICENSE)

A portable, Chinese-language Windows desktop tool for diagnosing local AI development environments. No installation or API key is required. The executable is unsigned. Verify its source and compare the SHA-256 with the accompanying checksum before opening it.

    Get-FileHash .\WinAICheck-1.0.0.exe -Algorithm SHA256
    Get-Content .\WinAICheck-1.0.0.exe.sha256

## Using the app

Click **开始检测** to inspect local commands, Windows installation records for DeepSeek Harness, and available physical memory. The ring tracks Node.js, npm, Python and Git. Codex, Claude Code and Gemini CLI are optional. Select a row for guidance and use **导出报告** to save a local JSON report. Review it before sharing. Switch tabs with Ctrl+1 through Ctrl+4.

- **读取版本** runs installed executables with --version or reads matching npm package metadata beside Windows shims. DeepSeek Harness Desktop bundles its runtime. The independent npm launcher is checked against its own engines.node range where supported.
- **显卡与 CUDA** checks nvidia-smi, the system NVIDIA driver and nvcc. Only enable external commands on a trusted PATH. Third-party programs run with your user permissions.
- **API 连接** makes one unauthenticated GET /v1/models request per provider, to api.openai.com and api.deepseek.com. Only enable it in supported regions. Providers can see your IP address. The timing includes DNS, connection, TLS and HTTP response headers. HTTP 401 means the endpoint responded. No inference, account or quota check is performed.

The sizing panel estimates 1.5B to 70B models at 0.62, 1.1 or 2 bytes per parameter for Q4, Q8 or FP16 plus 1.5 GiB of overhead. It compares that estimate against 85% of available physical memory and 85% of the most free memory on a single NVIDIA GPU separately. Long contexts and runtime differences may increase usage. No models are downloaded or benchmarked.

## Development

Use Python 3.12 x64 with Tk on Windows. Run the following from the repository root. The CLI also accepts --versions, --gpu, --network and --report.

    py check.py
    py gui.py
    py -3.12 -m venv .venv
    .\.venv\Scripts\python.exe -m unittest -v
    .\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
    .\.venv\Scripts\python.exe build_windows.py

The build script tests the bundled EXE and writes its digest under dist. To remove the app, close it and delete the executable. Reports are stored separately.
