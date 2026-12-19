"""Build on Windows and check the actual GUI executable before distributing it."""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

from check import VERSION


def main():
    if sys.platform != "win32":
        raise SystemExit("请在 Windows 上构建 Win AI Check。")
    root = Path(__file__).resolve().parent
    name = f"WinAICheck-{VERSION}"
    icon = "assets/win-ai-check.ico"
    info = root / "build" / "version.txt"
    info.parent.mkdir(exist_ok=True)
    version_tuple = tuple(map(int, VERSION.split("."))) + (0,)
    info.write_text(f"""
VSVersionInfo(
    ffi=FixedFileInfo(filevers={version_tuple}, prodvers={version_tuple}, fileType=1),
    kids=[
        StringFileInfo([StringTable('040904B0', [
            StringStruct('FileDescription', 'Win AI Check'),
            StringStruct('ProductName', 'Win AI Check'),
            StringStruct('FileVersion', '{VERSION}'),
            StringStruct('ProductVersion', '{VERSION}'),
            StringStruct('OriginalFilename', '{name}.exe')
        ])]),
        VarFileInfo([VarStruct('Translation', [1033, 1200])])
    ]
)
""", encoding="utf8")
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--noupx",
        "--icon", icon, "--add-data", icon + ":assets", "--version-file", str(info),
        "--windowed", "--onefile", "--name", name, "gui.py",
    ], cwd=root, check=True)
    exe = root / "dist" / (name + ".exe")
    subprocess.run([str(exe), "--smoke-test"], cwd=exe.parent, check=True, timeout=60)
    digest = sha256(exe.read_bytes()).hexdigest()
    exe.with_suffix(".exe.sha256").write_text(f"{digest}  {exe.name}\n", encoding="ascii")
    print(f"Verified {exe.name}  SHA-256 {digest}")


if __name__ == "__main__":
    main()
