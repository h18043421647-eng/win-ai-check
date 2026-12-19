"""Win AI Check — Windows AI 开发环境自检"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
import http.client
import json
import os
from pathlib import Path
import re
import socket
import ssl
import subprocess
import sys
import tempfile
from typing import Optional

VERSION = "0.2.0"
HOSTS = ("api.openai.com", "api.deepseek.com")


@dataclass(frozen=True)
class Tool:
    title: str
    missing: str
    package: Optional[str] = None
    optional: bool = False


TOOLS = {
    "node": Tool("Node.js", "安装 Node.js LTS，或把安装目录加入 PATH。"),
    "npm": Tool("npm", "先安装 Node.js LTS，安装时保留 npm 组件。", "npm"),
    "python": Tool("Python", "运行 py -V。若能看到版本，请检查 Python 安装目录是否已加入 PATH。"),
    "git": Tool("Git", "安装 Git for Windows，或检查 Git 的 cmd 目录是否已加入 PATH。"),
    "codex": Tool("Codex CLI", "使用 Codex 命令行时才需要安装。", "@openai/codex", True),
    "claude": Tool("Claude Code", "仅使用 Claude 桌面版时可跳过。", "@anthropic-ai/claude-code", True),
    "gemini": Tool("Gemini CLI", "仅使用 Gemini 网页版时可跳过。", "@google/gemini-cli", True),
}
BASIC = tuple(key for key, tool in TOOLS.items() if not tool.optional)
LABELS = {
    "found": "已找到", "missing": "未找到", "optional": "可选",
    "review": "待确认", "http": "有响应", "error": "连接失败",
}


@dataclass(frozen=True)
class Finding:
    key: str
    state: str
    advice: str
    version: str = ""

    @property
    def title(self):
        return TOOLS[self.key].title if self.key in TOOLS else self.key

    @property
    def command(self):
        if self.key not in TOOLS:
            return ""
        if self.key == "python" and self.state != "found":
            return "py -V"
        return self.key + " --version"

    def summary(self):
        return " · ".join(filter(None, (LABELS[self.state], self.version, self.advice)))


def find_command(name, path=None):
    """Search explicit local PATH entries only, never implicitly search the working directory."""
    entries = os.environ.get("PATH", "") if path is None else path
    suffixes = (".exe", ".cmd", ".bat", ".ps1") if os.name == "nt" else ("",)
    for raw in entries.split(os.pathsep):
        folder = Path(raw.strip('"'))
        if not folder.is_absolute() or str(folder).startswith(("\\\\", "//")):
            continue
        for ext in suffixes:
            candidate = folder / (name + ext)
            try:
                if candidate.is_file() and os.access(candidate, os.X_OK):
                    return str(candidate)
            except OSError:
                continue
    return None


# Retain only a numeric version, never arbitrary output, paths or stack traces.
_NUMBER = r"\d{1,5}\.\d{1,5}(?:\.\d{1,6})?"
_LINE = re.compile(
    r"(?:(?:git version|python|codex-cli|codex|claude|gemini|npm|node)\s+)?v?"
    r"(" + _NUMBER + r")(?:\.windows\.\d+)?(?:[-+][\w.-]+)?(?: \(Claude Code\))?",
    re.I | re.ASCII,
)


def package_version(name, path):
    """Read metadata beside a Windows npm shim without executing batch or PowerShell."""
    package = TOOLS[name].package
    if not package:
        return ""
    manifest = Path(path).parent / "node_modules" / package / "package.json"
    try:
        with manifest.open("rb") as stream:
            info = json.loads(stream.read(256 * 1024))
        if isinstance(info, dict) and info.get("name") == package:
            version = info.get("version")
            if isinstance(version, str) and re.fullmatch(_NUMBER, version, re.ASCII):
                return version
    except (OSError, ValueError, RecursionError):
        pass
    return ""


def read_version(name, path):
    # Do not pass .cmd/.bat paths to CreateProcess (which may invoke cmd.exe).
    if Path(path).suffix.lower() in (".cmd", ".bat", ".ps1"):
        return package_version(name, path)
    if os.name == "nt" and Path(path).suffix.lower() != ".exe":
        return ""
    allowed = ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "LOCALAPPDATA",
               "USERPROFILE", "APPDATA", "PROGRAMFILES", "PATHEXT", "HOME")
    env = {k: os.environ[k] for k in allowed if k in os.environ}
    env.update(NO_COLOR="1", DO_NOT_TRACK="1")
    try:
        with tempfile.TemporaryDirectory() as cwd:
            proc = subprocess.run(
                [path, "--version"], cwd=cwd, env=env, timeout=5, check=False,
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        if proc.returncode == 0:
            for line in proc.stdout[:2048].decode("utf-8", "replace").splitlines():
                match = _LINE.fullmatch(line.strip())
                if match:
                    return match.group(1)
    except (OSError, subprocess.SubprocessError):
        pass
    return ""


def inspect_tool(name, paths, versions):
    tool, path = TOOLS[name], paths[name]
    if not path:
        advice = tool.missing
        if name == "npm" and paths["node"]:
            advice = "已找到 Node.js。请检查安装程序中的 npm 组件和 PATH，必要时修复安装。"
        if name == "node" and paths["npm"]:
            advice = "检测到 npm，但缺少 Node.js。请先修复 Node.js 的 PATH，再验证 npm。"
        if tool.optional:
            return Finding(name, "optional", advice + "若已安装，请检查 PATH 后重启本程序。")
        return Finding(name, "missing", advice + " 修改后请重启本程序。")
    if name == "python" and "windowsapps" in path.lower().replace("\\", "/").split("/"):
        return Finding(name, "review", "可能是 Windows 应用执行别名。请用 Python 启动器核实，避免误开商店。")
    if name == "npm" and not paths["node"]:
        return Finding(name, "review", "已找到 npm，但没有找到 Node.js。请先修复 Node.js 环境。")
    if not versions:
        return Finding(name, "found", "命令在 PATH 中。可勾选「读取版本」重新检测，或在终端运行验证命令。")
    version = read_version(name, path)
    if not version:
        return Finding(name, "review", "已找到命令，但未能读取版本。可能是启动脚本、超时或输出格式不同。请在终端核实。")
    return Finding(name, "found", "已读取版本。命令可见不代表已登录或符合特定项目的版本要求。", version)


def network_result(host, connect=http.client.HTTPSConnection):
    try:
        conn = connect(host, timeout=5, context=ssl.create_default_context())
        try:
            conn.request("GET", "/v1/models")
            code = conn.getresponse().status
        finally:
            conn.close()
        advice = {
            401: "匿名请求收到身份验证提示。这是常见响应，无需输入 API 密钥。",
            403: "请求被拒绝。请检查服务支持地区、网络策略和访问权限。",
            429: "请求受限。请稍后再试，无法据此判断账户余额。",
        }.get(code, "已收到 HTTP 响应。此检查无法确认账户权限、额度或推理服务是否可用。")
        state = "http" if 200 <= code < 300 or code == 401 else "review"
        return Finding(host, state, advice, f"HTTP {code}")
    except ssl.SSLError:
        advice = "TLS 验证失败，请检查系统时间与证书。"
    except socket.gaierror:
        advice = "域名解析失败，请检查 DNS 设置和网络连接。"
    except TimeoutError:
        advice = "请求超时，请检查网络。此测试不使用系统 HTTP 代理。"
    except (OSError, http.client.HTTPException):
        advice = "请求失败，请检查网络、服务支持地区及防火墙设置。"
    return Finding(host, "error", advice)


def scan(versions=False, network=False, which=find_command):
    paths = {key: which(key) for key in TOOLS}
    with ThreadPoolExecutor(max_workers=5) as pool:
        jobs = [pool.submit(inspect_tool, key, paths, versions) for key in TOOLS]
        if network:
            jobs.extend(pool.submit(network_result, host) for host in HOSTS)
        return [job.result() for job in jobs]


def discover(which=find_command):
    return {row.key: row.summary() for row in scan(which=which)}


def probe(host, connect=http.client.HTTPSConnection):
    return network_result(host, connect).summary()


def save_report(path, rows, completed_at=None):
    data = {
        "Win AI Check": VERSION,
        "检测时间": (completed_at or datetime.now()).astimezone().isoformat(timespec="seconds"),
        "运行时 Python": sys.version.split()[0],
        **{row.key: row.summary() for row in rows},
    }
    with Path(path).open("x", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--versions", action="store_true", help="只在信任 PATH 时使用，会运行工具的 --version")
    parser.add_argument("--network", action="store_true", help="匿名请求两个 API 的模型列表")
    parser.add_argument("--report", action="store_true", help="新建 diagnosis.json，保留已有文件")
    args = parser.parse_args()
    rows = scan(args.versions, args.network)
    print("运行时 Python", sys.version.split()[0])
    for row in rows:
        print(row.key, "·", row.summary())
    if args.report:
        try:
            save_report("diagnosis.json", rows)
            print("已保存 diagnosis.json")
        except FileExistsError:
            print("旧报告已保留。请先移走旧报告再生成。")
        except OSError:
            parser.error("无法保存，请检查目录写入权限。")


if __name__ == "__main__":
    main()
