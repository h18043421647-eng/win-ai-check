"""Local memory and opt-in NVIDIA probes. No system changes or model downloads."""
import csv
import ctypes
from dataclasses import dataclass
import re
import sys
from typing import Optional


@dataclass(frozen=True)
class Card:
    name: str
    total: float  # GiB
    free: Optional[float]
    driver: str


class _MemoryStatus(ctypes.Structure):
    _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [
        (k, ctypes.c_uint64) for k in ("total", "free", "page", "avail_page",
                                     "virtual", "avail_virtual", "reserved")
    ]


def memory():
    """Return total and currently available physical memory in GiB, or None."""
    if sys.platform != "win32":
        return None
    status = _MemoryStatus()
    status.length = ctypes.sizeof(status)
    if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)) and status.total:
        return status.total / 2**30, status.free / 2**30
    return None


def driver_cuda():
    """Query the driver's CUDA API level, independently of the installed toolkit."""
    if sys.platform != "win32":
        return ""
    try:
        # LOAD_LIBRARY_SEARCH_SYSTEM32 only. Never load an adjacent or PATH DLL.
        lib = ctypes.WinDLL("nvcuda.dll", winmode=0x800)
        value = ctypes.c_int()
        if lib.cuDriverGetVersion(ctypes.byref(value)) == 0 and value.value >= 1000:
            return f"{value.value // 1000}.{value.value % 1000 // 10}"
    except (OSError, AttributeError):
        pass
    return ""


def parse_cards(output):
    cards = []
    for row in csv.reader(output.splitlines(), skipinitialspace=True):
        if len(row) != 4:
            continue
        name, total, free, driver = (s.strip() for s in row)
        if not re.fullmatch(r"\d{1,7}", total) or int(total) == 0:
            continue
        available = int(free) if re.fullmatch(r"\d{1,7}", free) else None
        if available is not None and available > int(total):
            available = None
        # Keep a device model and numeric driver version, never arbitrary CLI logs.
        if not re.fullmatch(r"(?:NVIDIA |Tesla |Quadro |GeForce )[a-zA-Z0-9 .()+/-]{1,64}", name):
            name = "NVIDIA GPU"
        if not re.fullmatch(r"\d{1,5}(?:\.\d{1,5}){1,3}", driver):
            driver = ""
        cards.append(Card(name, int(total) / 1024,
                          None if available is None else available / 1024, driver))
    return cards


def query_nvidia(which, run):
    smi = which("nvidia-smi")
    compiler = which("nvcc")
    cards, toolkit = [], ""
    if smi:
        cards = parse_cards(run(smi, "--query-gpu=name,memory.total,memory.free,driver_version",
                                "--format=csv,noheader,nounits"))
    if compiler:
        result = re.search(r"\brelease (\d{1,3}\.\d{1,3})\b", run(compiler, "--version"))
        if result:
            toolkit = result.group(1)
    return cards, driver_cuda(), toolkit, bool(smi), bool(compiler)


SIZES = (1.5, 3, 7, 8, 14, 32, 70)
BYTES = {"Q4": 0.62, "Q8": 1.1, "FP16": 2.0}


def required(size, precision):
    """Rough inference budget, short context. Not a performance benchmark."""
    return size * 1e9 * BYTES[precision] / 2**30 + 1.5


def largest(free, precision="Q4"):
    if free is None:
        return None
    return max((s for s in SIZES if required(s, precision) <= free * .85), default=0)


def budget_text(free):
    if free is None:
        return "未获取可用容量。"
    size = largest(free)
    return f"可用 {free:.1f} GiB。按 Q4 粗估，" + (
        f"可先试 {size:g}B 及以下档位。" if size else "建议先释放内存或显存。")
