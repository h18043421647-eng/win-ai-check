"""Desktop, bundled launcher and npm are distinct DeepSeek Harness installs."""
from pathlib import Path
import re
import sys

SEMVER = r"[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}"
VERSION = SEMVER + r"(?:-(?:rc|beta|alpha|preview)(?:\.[0-9]{1,5})?)?"


def desktop():
    """Return a numeric display version, '' for detected, or None for unknown."""
    if sys.platform != "win32":
        return None
    import winreg
    subpath = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(hive, subpath, 0, winreg.KEY_READ | view) as root:
                    for i in range(winreg.QueryInfoKey(root)[0]):
                        try:
                            with winreg.OpenKey(root, winreg.EnumKey(root, i)) as key:
                                name = winreg.QueryValueEx(key, "DisplayName")[0]
                                if name != "DeepSeek Harness":
                                    continue
                                try:
                                    v = str(winreg.QueryValueEx(key, "DisplayVersion")[0])
                                except OSError:
                                    return ""
                                return v if re.fullmatch(VERSION, v) else ""
                        except OSError:
                            continue
            except OSError:
                continue
    return None


def bundled(path):
    parts = Path(path).parts
    return tuple(p.lower() for p in parts[-5:]) == ("resources", "runtime", "cli", "bin", "dsh.cmd")


def node_range(spec, version):
    """Small, conservative subset of npm engines.node. None means unsupported."""
    if not isinstance(spec, str) or len(spec) > 100 or not re.fullmatch(SEMVER, version):
        return None
    current = tuple(map(int, version.split(".")))
    matches = False
    for part in spec.split("||"):
        terms = part.strip().split()
        if not terms:
            return None
        ok = True
        for term in terms:
            match = re.fullmatch(r"(\^|>=|>|<=|<|=)?(" + SEMVER + ")", term)
            if not match:
                return None
            op, value = match.groups()
            target = tuple(map(int, value.split(".")))
            if op == "^":
                # npm caret ranges on zero-major releases have narrower bounds.
                index = next((i for i, n in enumerate(target) if n), 2)
                ok &= current >= target and current[:index + 1] == target[:index + 1]
            else:
                ok &= {">=": current >= target, ">": current > target, "<": current < target,
                       "<=": current <= target, "=": current == target}[op or "="]
        matches |= ok
    return matches
