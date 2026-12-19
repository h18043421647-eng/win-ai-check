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
from time import perf_counter
from typing import Optional

import hardware
import harness

VERSION = "1.0.0"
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
DEVELOPMENT = tuple(TOOLS)
TOOLS["dsh"] = Tool("dsh CLI", "Desktop 用户可在应用内管理 dsh 命令。", "@deepseek-ai/dsh", True)
NAMES = {"desktop": "DSH Desktop", "ram": "系统内存", "smi": "NVIDIA GPU",
         "cuda": "CUDA 驱动支持", "nvcc": "CUDA Toolkit", "engine": "Node.js 兼容性"}
BASIC = tuple(key for key, tool in TOOLS.items() if not tool.optional)
LABELS = {
    "found": "已找到", "missing": "未找到", "optional": "可选",
    "review": "待确认", "http": "有响应", "error": "连接失败",
    "skip": "未启用", "ok": "已检测", "idle": "待检测", "unknown": "未知",
}


@dataclass(frozen=True)
class Finding:
    key: str
    state: str
    advice: str
    version: str = ""
    free_gib: Optional[float] = None
    latency_ms: Optional[int] = None

    @property
    def group(self):
        if self.key in DEVELOPMENT:
            return 0
        if self.key in ("desktop", "dsh", "engine"):
            return 1
        return 3 if self.key in HOSTS else 2

    @property
    def value(self):
        if self.latency_ms is not None:
            return f"{self.version} · {self.latency_ms} ms"
        return self.version

    @property
    def title(self):
        if self.key.startswith("gpu:"):
            return "GPU " + self.key.split(":")[1]
        return TOOLS[self.key].title if self.key in TOOLS else NAMES.get(self.key, self.key)

    @property
    def command(self):
        if self.key.startswith("gpu:") or self.key == "smi":
            return "nvidia-smi"
        if self.key == "nvcc":
            return "nvcc --version"
        if self.key == "engine":
            return "node --version"
        if self.key not in TOOLS:
            return ""
        if self.key == "python" and self.state != "found":
            return "py -V"
        return self.key + " --version"

    def summary(self):
        return " · ".join(filter(None, (LABELS[self.state], self.value, self.advice)))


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
    r"(?:(?:git version|python|codex-cli|codex|dsh|claude|gemini|npm|node)\s+)?v?"
    r"(" + _NUMBER + r")(?:\.windows\.\d+)?(?:[-+][\w.-]+)?(?: \(Claude Code\))?",
    re.I | re.ASCII,
)


def package_info(name, path):
    """Read metadata beside a Windows npm shim without executing batch or PowerShell."""
    package = TOOLS[name].package
    if not package:
        return {}
    manifest = Path(path).parent / "node_modules" / package / "package.json"
    try:
        with manifest.open("rb") as stream:
            info = json.loads(stream.read(256 * 1024))
        if isinstance(info, dict) and info.get("name") == package:
            return info
    except (OSError, ValueError, RecursionError):
        pass
    return {}


def package_version(name, path):
    version = package_info(name, path).get("version")
    if isinstance(version, str) and re.fullmatch(harness.VERSION, version):
        return version
    return ""


def run_tool(path, *args):
    # Never send scripts to CreateProcess, which may implicitly start cmd.exe.
    suffix = Path(path).suffix.lower()
    if suffix in (".cmd", ".bat", ".ps1") or (os.name == "nt" and suffix != ".exe"):
        return ""
    allowed = ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "LOCALAPPDATA",
               "USERPROFILE", "APPDATA", "PROGRAMFILES", "PATHEXT", "HOME")
    env = {k: os.environ[k] for k in allowed if k in os.environ}
    env.update(NO_COLOR="1", DO_NOT_TRACK="1")
    try:
        with tempfile.TemporaryDirectory() as cwd:
            proc = subprocess.run(
                [path, *args], cwd=cwd, env=env, timeout=5, check=False,
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        if proc.returncode == 0:
            return proc.stdout[:16384].decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        pass
    return ""


def read_version(name, path):
    if Path(path).suffix.lower() in (".cmd", ".bat", ".ps1"):
        return package_version(name, path)
    for line in run_tool(path, "--version").splitlines():
        # A Node prerelease must not be treated as a stable npm engine match.
        if name == "node" and not re.fullmatch(r"v?" + harness.SEMVER, line.strip()):
            continue
        match = _LINE.fullmatch(line.strip())
        if match:
            return match.group(1)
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
        context = ssl.create_default_context()
        started = perf_counter()
        conn = connect(host, timeout=5, context=context)
        try:
            conn.request("GET", "/v1/models")
            code = conn.getresponse().status
            elapsed = max(0, round(1000 * (perf_counter() - started)))
        finally:
            conn.close()
        advice = {
            401: "匿名请求收到身份验证提示。这是常见响应，无需输入 API 密钥。",
            403: "请求被拒绝。请检查服务支持地区、网络策略和访问权限。",
            429: "请求受限。请稍后再试，无法据此判断账户余额。",
        }.get(code, "已收到 HTTP 响应。此检查无法确认账户权限、额度或推理服务是否可用。")
        state = "http" if 200 <= code < 300 or code == 401 else "review"
        return Finding(host, state, advice, f"HTTP {code}", latency_ms=elapsed)
    except ssl.SSLError:
        advice = "TLS 验证失败，请检查系统时间与证书。"
    except socket.gaierror:
        advice = "域名解析失败，请检查 DNS 设置和网络连接。"
    except TimeoutError:
        advice = "请求超时，请检查网络。此测试不使用系统 HTTP 代理。"
    except (OSError, http.client.HTTPException):
        advice = "请求失败，请检查网络、服务支持地区及防火墙设置。"
    return Finding(host, "error", advice)


def dsh_rows(path, node, versions, installed):
    bundled = bool(path and harness.bundled(path))
    if installed is not None:
        desktop = Finding("desktop", "found", "检测到 Windows 安装记录。桌面版带内置运行环境，CLI 注册是可选操作。", installed)
    elif bundled:
        desktop = Finding("desktop", "review", "发现桌面版启动脚本，未能确认安装记录。请在应用的「关于」中核对版本。")
    else:
        desktop = Finding("desktop", "optional", "未发现标准安装记录。便携版、自定义名称或特殊安装方式可能无法识别。")

    if not path:
        cli = Finding("dsh", "optional", "PATH 中未找到 dsh。桌面版可通过「管理 dsh 命令」注册。只使用 npx 时可忽略。")
    elif bundled:
        cli = Finding("dsh", "found", "找到 Desktop 内置启动脚本，不运行批处理。请在终端手动确认实际版本。", "Desktop")
    else:
        cli = inspect_tool("dsh", {"dsh": path}, versions)

    if not path or bundled:
        engine = Finding("engine", "optional", "仅核对独立 npm 安装。桌面版使用内置运行环境，无需为它更改系统 Node.js。")
    elif not versions:
        engine = Finding("engine", "skip", "勾选「读取版本」后重新检测，可核对 npm 包的 Node.js 要求。")
    else:
        manifest = package_info("dsh", path)
        engines = manifest.get("engines")
        spec = engines.get("node") if isinstance(engines, dict) else None
        compatible = harness.node_range(spec, node.version)
        if manifest and node.state == "missing":
            engine = Finding("engine", "review", "找到 npm 版 DSH，但未找到 Node.js。请核对已安装包的 engines.node。")
        elif compatible is None:
            engine = Finding("engine", "unknown", "未读到 npm 包要求、Node.js 稳定版本，或版本范围暂不支持。请核对本机 engines.node。")
        else:
            result = "符合" if compatible else "不符合"
            engine = Finding("engine", "ok" if compatible else "review",
                             f"本机 Node.js {node.version} {result}已安装 npm 包的要求 {spec}。此项不检查插件。", result)
    return [desktop, cli, engine]


def hardware_rows(gpu, which):
    ram = hardware.memory()
    if ram:
        rows = [Finding("ram", "ok", hardware.budget_text(ram[1]) + "估计使用当前可用物理内存。", f"{ram[0]:.1f} GiB", ram[1])]
    else:
        rows = [Finding("ram", "unknown", "无法读取 Windows 物理内存，暂不估计 CPU 加载容量。")]
    if not gpu:
        return rows + [Finding(k, "skip", "勾选「显卡与 CUDA」并重新检测。只查询本机 NVIDIA 环境。")
                       for k in ("smi", "cuda", "nvcc")]
    cards, cuda, toolkit, smi, compiler = hardware.query_nvidia(which, run_tool)
    for i, card in enumerate(cards):
        driver = f" · 驱动 {card.driver}" if card.driver else ""
        rows.append(Finding(f"gpu:{i}", "ok", f"{card.name}{driver}。{hardware.budget_text(card.free)}",
                            f"{card.total:.1f} GiB", card.free))
    if not cards:
        rows.append(Finding("smi", "review" if smi else "optional",
                            "未读到显存数据，请检查驱动和 nvidia-smi 输出。" if smi else
                            "未在 PATH 找到 nvidia-smi。仅评估 NVIDIA 独显，无法据此判断是否有其他显卡。"))
    rows.append(Finding("cuda", "ok" if cuda else ("review" if cards else "optional"),
                        "驱动支持的 CUDA API 版本。安装 Toolkit 需另行确认。" if cuda else
                        "未读到 NVIDIA 驱动接口。请先确认显卡硬件和驱动。", cuda))
    if toolkit:
        advice = "来自 nvcc 的 Toolkit 版本，可能与驱动支持上限不同。"
        state = "ok"
        if cuda and int(toolkit.split(".")[0]) > int(cuda.split(".")[0]):
            state, advice = "review", "Toolkit 主版本高于驱动报告的 CUDA 版本，请核对驱动兼容性。"
    else:
        state = "review" if compiler else "optional"
        advice = "未读取到 nvcc 版本。仅运行预编译的模型软件时，通常无需单独安装编译器。"
    rows.append(Finding("nvcc", state, advice, toolkit))
    return rows


def scan(versions=False, network=False, which=find_command, *, gpu=False):
    paths = {key: which(key) for key in TOOLS}
    with ThreadPoolExecutor(max_workers=7) as pool:
        jobs = [pool.submit(inspect_tool, key, paths, versions) for key in DEVELOPMENT]
        desktop = pool.submit(harness.desktop)
        device = pool.submit(hardware_rows, gpu, which)
        requests = [pool.submit(network_result, h) for h in HOSTS] if network else []
        rows = [job.result() for job in jobs]
        rows.extend(dsh_rows(paths["dsh"], rows[DEVELOPMENT.index("node")], versions, desktop.result()))
        rows.extend(device.result())
        rows.extend(job.result() for job in requests)
    return rows


def discover(which=find_command):
    return {row.key: row.summary() for row in scan(which=which) if row.key in TOOLS}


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
    parser.add_argument("--version", action="version", version=f"Win AI Check {VERSION}")
    parser.add_argument("--versions", action="store_true", help="只在信任 PATH 时使用，会运行工具的 --version")
    parser.add_argument("--gpu", action="store_true", help="调用本机 nvidia-smi、CUDA 驱动及 nvcc")
    parser.add_argument("--network", action="store_true", help="匿名请求两个 API 的模型列表")
    parser.add_argument("--report", action="store_true", help="新建 diagnosis.json，保留已有文件")
    args = parser.parse_args()
    rows = scan(args.versions, args.network, gpu=args.gpu)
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
