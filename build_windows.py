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
    subprocess.run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--noupx",
        "--windowed", "--onefile", "--name", name, "gui.py",
    ], cwd=root, check=True)
    exe = root / "dist" / (name + ".exe")
    subprocess.run([str(exe), "--smoke-test"], cwd=exe.parent, check=True, timeout=60)
    digest = sha256(exe.read_bytes()).hexdigest()
    exe.with_suffix(".exe.sha256").write_text(f"{digest}  {exe.name}\n", encoding="ascii")
    print(f"Verified {exe.name}  SHA-256 {digest}")


if __name__ == "__main__":
    main()
