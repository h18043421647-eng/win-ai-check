"""Win AI Check 0.1 — local Windows command discovery."""
import argparse
import concurrent.futures
import json
import shutil
import ssl
import sys
import http.client
from pathlib import Path

TOOLS = {
    "node": "安装 Node.js LTS，重开终端后执行 node --version。",
    "npm": "检查 Node.js 安装组件是否包含 npm，重开终端。",
    "python": "检查 Python 安装与 PATH，或运行 py -V。",
    "git": "安装 Git for Windows，重开终端后执行 git --version。",
    "codex": "可选。使用 Codex CLI 时再按官方安装说明配置。",
    "claude": "可选。使用 Claude Code 时再检查安装和 PATH。",
    "gemini": "可选。使用 Gemini CLI 时再检查安装和 PATH。",
}
HOSTS = ("api.openai.com", "api.deepseek.com")

def discover(which=shutil.which):
    result = {}
    for name, tip in TOOLS.items():
        path = which(name)
        if not path:
            result[name] = "PATH 未找到。" + tip
        elif name == "python" and "windowsapps" in path.lower():
            result[name] = "可能是应用执行别名，请运行 python -V 确认。"
        else:
            result[name] = "已找到命令"
    return result

def probe(host, connect=http.client.HTTPSConnection):
    try:
        conn = connect(host, timeout=5, context=ssl.create_default_context())
        try:
            conn.request("GET", "/v1/models")
            code = conn.getresponse().status
            return f"HTTP {code}，收到响应，未验证密钥或额度"
        finally:
            conn.close()
    except ssl.SSLError:
        return "TLS 失败，请检查系统时间和证书。"
    except TimeoutError:
        return "连接超时，请检查网络。"
    except (OSError, http.client.HTTPException):
        return "请求失败，请检查 DNS、网络及服务可用地区。"

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--network", action="store_true", help="匿名请求两个 API 的模型列表")
    parser.add_argument("--report", action="store_true", help="保存一份新 JSON 报告")
    args = parser.parse_args()
    data = {"运行时 Python": sys.version.split()[0], **discover()}
    if args.network:
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            data.update(zip(HOSTS, pool.map(probe, HOSTS)))
    for key, value in data.items():
        print(key, "·", value)
    if args.report:
        try:
            with Path("diagnosis.json").open("x", encoding="utf8") as file:
                json.dump(data, file, ensure_ascii=False, indent=2)
            print("已保存 diagnosis.json")
        except FileExistsError:
            print("旧报告已保留。请先移走旧报告再生成。")
        except OSError:
            parser.error("无法保存，请检查目录写入权限。")

if __name__ == "__main__":
    main()
