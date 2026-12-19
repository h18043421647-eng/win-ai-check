"""Win AI Check desktop. All Tk operations stay on the main thread."""
from datetime import datetime
from pathlib import Path
from queue import Empty, Queue
import sys
from threading import Thread
import tkinter as tk
from tkinter import filedialog, messagebox

from check import BASIC, DEVELOPMENT, HOSTS, LABELS, VERSION, Finding, save_report, scan
import hardware

TABS = ("开发工具", "DeepSeek Harness", "本地模型", "API 延迟")
FIELDS = ("版本", "版本 / 结果", "容量 / 版本", "响应 / 耗时")
ALERT = {"review", "missing", "error"}
INTRO = (
    "点击「开始检测」查找命令。选择检测项可查看建议，或复制下方命令到终端手动验证。",
    "分别检查 Windows 安装记录和 dsh 命令。桌面版自带运行环境，可以不注册命令。",
    "检测可用物理内存。勾选「显卡与 CUDA」可额外检查 NVIDIA 显卡、驱动和编译器。",
    "勾选「API 连接」后重新检测，会向两个服务各发送一次匿名请求。请仅在服务支持地区启用。",
)
LIGHT = dict(bg="#f2f5fb", card="#ffffff", text="#142441", muted="#576883",
             line="#dee5f1", blue="#3553d5", pale="#eaf0ff", head="#f8faff",
             green="#067758", red="#b72a4a", amber="#985207", purple="#7243bd",
             brand="#17284c", dim="#8593ae")
DARK = dict(bg="#0d1424", card="#172238", text="#edf3ff", muted="#b0bfd6",
            line="#2a3954", blue="#94b3ff", pale="#243962", head="#1c2a44",
            green="#59dcaf", red="#ff91a4", amber="#ffbf6c", purple="#c3a2ff",
            brand="#1b2e53", dim="#8497b8")
STATE_COLOR = {"found": "green", "ok": "green", "http": "green", "missing": "red",
               "error": "red", "review": "amber"}
SYMBOLS = {
    "node": ("JS", "green"), "npm": ("n", "red"), "python": ("Py", "blue"),
    "git": ("G", "amber"), "codex": (">_", "text"), "claude": ("C", "amber"),
    "gemini": ("G", "purple"), "dsh": (">_", "blue"), "desktop": ("D", "blue"),
    "engine": ("JS", "green"), "ram": ("M", "blue"), "smi": ("G", "green"),
    "cuda": ("C", "green"), "nvcc": ("CC", "purple"),
    HOSTS[0]: ("O", "text"), HOSTS[1]: ("D", "blue"),
}


def placeholders():
    keys = [*DEVELOPMENT, "desktop", "dsh", "engine", "ram", "smi", "cuda", "nvcc", *HOSTS]
    return [Finding(key, "idle", "") for key in keys]


def overview(rows):
    count = sum(r.state == "found" for r in rows if r.key in BASIC)
    attention = sum(r.state in ALERT for r in rows)
    focus = next((i for i, r in enumerate(rows) if r.state in ALERT), 0)
    return count, attention, focus


def run_scan(outbox, versions, network, gpu):
    try:
        outbox.put(scan(versions, network, gpu=gpu))
    except Exception:
        # Do not display arbitrary exception text or local paths.
        outbox.put(None)


def blend(a, b, fraction):
    return "#" + "".join(f"{round(int(a[i:i+2], 16) * fraction + int(b[i:i+2], 16) * (1-fraction)):02x}"
                         for i in (1, 3, 5))


def pill(canvas, x, y, w, h, color):
    """Draw a capsule without relying on emoji or platform-specific symbols."""
    r = h / 2
    canvas.create_line(x + r, y + r, x + w - r, y + r, width=h, fill=color, capstyle="round")


class App:
    def __init__(self, root):
        self.root = root
        root.title(f"Win AI Check   ·   v{VERSION}")
        icon = Path(__file__).with_name("assets") / "win-ai-check.ico"
        if sys.platform == "win32" and icon.is_file():
            root.iconbitmap(str(icon))
        dpi = root.winfo_fpixels("1i") / 96
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        self.scale = max(.65, min(dpi, (sw - 25) / 910, (sh - 92) / 675))
        root.minsize(self.p(898), self.p(658))
        root.geometry(f"{min(self.p(1070), sw-24)}x{min(self.p(754), sh-94)}")
        self.family = "Microsoft YaHei UI" if sys.platform == "win32" else "Noto Sans CJK SC"
        self.mono = "Consolas" if sys.platform == "win32" else "DejaVu Sans Mono"
        self.versions, self.network, self.gpu = (tk.BooleanVar(root) for _ in range(3))
        self.precision, self.size = "Q4", tk.IntVar(root, value=2)
        self.outbox = Queue()
        self.busy = self.complete = self.dark = self.failed = False
        self.page, self.selected = 0, 0
        self.rows = placeholders()
        self.build()
        root.bind("<F5>", self.start)
        root.bind("<Control-s>", self.export)
        for i in range(len(TABS)):
            root.bind(f"<Control-Key-{i+1}>", lambda e, j=i: self.switch(j))

    def p(self, size):
        return round(size * self.scale)

    def font(self, size, bold=False, mono=False):
        return (self.mono if mono else self.family, -self.p(size), "bold" if bold else "normal")

    def label(self, parent, text, size=14, color="text", bold=False, **kw):
        return tk.Label(parent, text=text, font=self.font(size, bold), fg=self.c.get(color, color),
                        bg=parent["bg"], bd=0, padx=0, pady=0, anchor="w", justify="left", **kw)

    def button(self, parent, text, action, primary=False, small=False):
        c, p = self.c, self.p
        bg, fg = ("#385ae8", "white") if primary else (c["pale"], c["blue"])
        b = tk.Button(parent, text=text, command=action, font=self.font(12 if small else 14, True),
                      bg=bg, fg=fg, relief="flat", overrelief="flat", cursor="hand2",
                      activebackground="#2845c4" if primary else c["line"],
                      activeforeground=fg, disabledforeground=c["dim"],
                      bd=0, padx=p(8 if small else 16), pady=p(4 if small else 8),
                      highlightthickness=1, highlightcolor="#829aff", highlightbackground=bg)
        b.bind("<Return>", lambda e: b.invoke())
        return b

    def build(self):
        self.c = DARK if self.dark else LIGHT
        self.root.configure(bg=self.c["bg"])
        self.toolbar()
        self.banner()
        self.tabs()
        self.footer = self.label(self.root, "", 12, "muted")
        self.footer.pack(side="bottom", anchor="w", padx=self.p(28), pady=self.p(12))
        self.content()
        self.show_options()
        self.refresh()
        self.choose(self.selected)

    def toggle(self):
        self.dark = not self.dark
        for child in self.root.winfo_children():
            child.destroy()
        self.build()

    def toolbar(self):
        p, c = self.p, self.c
        bar = tk.Frame(self.root, bg=c["bg"])
        bar.pack(fill="x", padx=p(28), pady=p(17))
        icon = tk.Canvas(bar, width=p(40), height=p(40), bg=c["bg"], highlightthickness=0)
        icon.pack(side="left", padx=(0, p(11)))
        for x in (10, 30):
            icon.create_line(p(x), p(10), p(x), p(30), width=p(20), capstyle="round", fill="#385ae8")
        icon.create_rectangle(p(10), 0, p(30), p(40), width=0, fill="#385ae8")
        icon.create_line(*map(p, (6, 21, 13, 21, 17, 11, 23, 29, 27, 19, 34, 19)),
                         width=p(3), fill="white", joinstyle="round", capstyle="round")
        self.label(bar, "Win AI Check", 22, bold=True).pack(side="left")
        self.label(bar, f"v{VERSION}", 12, "muted").pack(side="left", padx=p(10), pady=(p(5), 0))
        self.start_btn = self.button(bar, "开始检测", self.start, True)
        self.start_btn.pack(side="right")
        self.export_btn = self.button(bar, "导出报告", self.export)
        self.export_btn.pack(side="right", padx=p(12))
        mode = self.button(bar, "浅色模式" if self.dark else "深色模式", self.toggle)
        mode.configure(bg=c["bg"], highlightbackground=c["bg"], fg=c["muted"])
        mode.pack(side="right")

    def banner(self):
        p, bg = self.p, self.c["brand"]
        panel = tk.Frame(self.root, bg=bg)
        panel.pack(fill="x", padx=p(28))
        self.ring = tk.Canvas(panel, width=p(88), height=p(88), bg=bg, highlightthickness=0)
        self.ring.pack(side="left", padx=(p(22), p(20)), pady=p(15))
        opts = tk.Frame(panel, bg=bg)
        opts.pack(side="right", padx=p(20))
        self.label(opts, "可选检查", 12, "#b6c8eb").pack(anchor="w", padx=p(3))
        buttons = tk.Frame(opts, bg=bg)
        buttons.pack(anchor="w", pady=(p(9), 0))
        self.options = []
        for name, var in (("读取版本", self.versions), ("显卡与 CUDA", self.gpu), ("API 连接", self.network)):
            btn = tk.Checkbutton(buttons, text=name, variable=var, bg=bg, fg="white",
                                 activebackground=bg, activeforeground="white",
                                 selectcolor="#395be4", font=self.font(13, True), bd=0,
                                 highlightthickness=1, highlightbackground=bg,
                                 cursor="hand2", padx=p(4), command=self.show_options)
            btn.pack(side="left", padx=(0, p(9)))
            self.options.append(btn)
        tk.Frame(panel, bg="#40547a", width=1).pack(side="right", fill="y", pady=p(25))
        text = tk.Frame(panel, bg=bg)
        text.pack(side="left", fill="x", expand=True)
        self.heading = self.label(text, "", 22, "white", True)
        self.heading.pack(anchor="w")
        self.summary = self.label(text, "", 13, "#c4d3ef")
        self.summary.pack(anchor="w", pady=(p(6), 0))

    def tabs(self):
        p, c = self.p, self.c
        nav = tk.Frame(self.root, bg=c["bg"])
        nav.pack(fill="x", padx=p(28), pady=(p(10), p(8)))
        self.nav = []
        for i, text in enumerate(TABS):
            btn = self.button(nav, text, lambda idx=i: self.switch(idx))
            btn.configure(padx=p(13))
            btn.pack(side="left", padx=(0, p(6)))
            self.nav.append(btn)
        self.stamp = self.label(nav, "", 12, "muted")
        self.stamp.pack(side="right")

    def show_options(self):
        notes = []
        if self.versions.get() or self.gpu.get():
            notes.append("将调用本机工具，请确认 PATH 可信")
        if self.network.get():
            notes.append("向 OpenAI 和 DeepSeek 发送匿名请求，仅在支持地区使用")
        if not notes:
            notes.append("默认离线，仅读取本机信息")
        self.footer.configure(text="    ·    ".join(notes + ["无需 API 密钥"]))

    def refresh(self):
        count, attention, _ = overview(self.rows)
        lead, note = "开发环境自检", "查看工具、运行环境与本地模型容量"
        if self.failed:
            lead, note = "检测未完成", "请关闭可选检查后重试"
        if self.busy:
            lead, note = "正在检测环境…", "正在读取所选项目，请稍候"
        if self.complete:
            lead = "基础工具齐全" if count == len(BASIC) else "基础环境待确认"
            checked = sum(r.state != "skip" for r in self.rows)
            note = f"已检查 {checked} 项    /    待排查 {attention} 项"
        self.heading.configure(text=lead)
        self.summary.configure(text=note)
        self.stamp.configure(text=self.completed_at.strftime("%H:%M:%S 完成") if self.complete else "")
        self.start_btn.configure(text="检测中…" if self.busy else (
            "重新检测" if self.complete or self.failed else "开始检测"),
            state="disabled" if self.busy else "normal")
        self.export_btn.configure(state="normal" if self.complete else "disabled")
        for box in self.options:
            box.configure(state="disabled" if self.busy else "normal")
        p, ring = self.p, self.ring
        ring.delete("all")
        box = [p(i) for i in (5, 5, 83, 83)]
        ring.create_oval(*box, width=p(6), outline="#3b5076")
        if count:
            ring.create_arc(*box, start=90, extent=-359.9 * count / len(BASIC), width=p(6),
                            style="arc", outline="#65ebcc")
        value = f"{count}/{len(BASIC)}" if self.complete else ("…" if self.busy else "—")
        ring.create_text(p(44), p(35), text=value, font=self.font(21, True), fill="white")
        ring.create_text(p(44), p(59), text="基础工具", font=self.font(11), fill="#c4cfe7")

    def content(self):
        p, c = self.p, self.c
        body = tk.Frame(self.root, bg=c["bg"])
        body.pack(fill="both", expand=True, padx=p(28))
        side = tk.Frame(body, bg=c["card"], width=p(320), highlightthickness=1, highlightbackground=c["line"])
        side.pack(side="right", fill="y", padx=(p(17), 0))
        side.pack_propagate(False)
        self.inner = tk.Frame(side, bg=c["card"])
        self.inner.pack(fill="both", expand=True, padx=p(20), pady=p(17))
        self.advice_panel()
        self.model_panel()
        table = tk.Frame(body, bg=c["card"], highlightthickness=1, highlightbackground=c["line"])
        table.pack(fill="both", expand=True)
        self.header = tk.Canvas(table, height=p(42), bg=c["head"], highlightthickness=0)
        self.header.pack(fill="x")
        self.hint = self.label(table, "", 13, "muted", wraplength=p(475))
        self.hint.configure(bg=c["head"], padx=p(17), pady=p(11))
        area = tk.Frame(table, bg=c["card"])
        area.pack(fill="both", expand=True)
        self.scroll = tk.Scrollbar(area)
        self.table = tk.Canvas(area, bg=c["card"], highlightthickness=1, highlightcolor=c["blue"],
                               highlightbackground=c["card"], takefocus=True, bd=0,
                               yscrollcommand=self.scroll.set, cursor="hand2")
        self.table.pack(side="left", fill="both", expand=True)
        self.scroll.configure(command=self.table.yview)
        self.table.bind("<Configure>", self.render)
        self.table.bind("<Button-1>", self.click)
        self.table.bind("<Down>", lambda e: self.choose(self.selected + 1))
        self.table.bind("<Up>", lambda e: self.choose(self.selected - 1))
        self.table.bind("<MouseWheel>", lambda e: self.table.yview_scroll(-1 if e.delta > 0 else 1, "units"))
        for number, step in ((4, -1), (5, 1)):
            self.table.bind(f"<Button-{number}>", lambda e, s=step: self.table.yview_scroll(s, "units"))

    def advice_panel(self):
        p, c = self.p, self.c
        self.advice = parent = tk.Frame(self.inner, bg=c["card"])
        self.label(parent, "排查建议", 16, bold=True).pack(anchor="w")
        tk.Frame(parent, bg=c["line"], height=1).pack(fill="x", pady=p(14))
        self.group = self.label(parent, "", 12, "blue", True)
        self.group.pack(anchor="w")
        self.name = self.label(parent, "", 19, bold=True, wraplength=p(275))
        self.name.pack(anchor="w", pady=(p(3), p(9)))
        self.detail = self.label(parent, "", 14, "muted", wraplength=p(275))
        self.detail.pack(anchor="w")
        self.terminal = tk.Frame(parent, bg=c["card"])
        self.label(self.terminal, "终端验证", 12, "muted").pack(anchor="w", pady=(0, p(6)))
        strip = tk.Frame(self.terminal, bg="#15223f" if not self.dark else "#0e182a")
        strip.pack(fill="x")
        self.copy_btn = self.button(strip, "复制", self.copy, True, True)
        self.copy_btn.pack(side="right", padx=p(5), pady=p(5))
        self.command = tk.Label(strip, fg="#f1f7ff", bg=strip["bg"], font=self.font(14, mono=True),
                                anchor="w", padx=p(9))
        self.command.pack(side="left", fill="x", expand=True)

    def model_panel(self):
        p, c = self.p, self.c
        self.calculator = panel = tk.Frame(self.inner, bg=c["card"])
        top = tk.Frame(panel, bg=c["card"])
        top.pack(fill="x")
        self.label(top, "模型容量估算", 16, bold=True).pack(side="left")
        self.params = self.label(top, "", 17, "blue", True)
        self.params.pack(side="right")
        self.slider = tk.Scale(panel, orient="horizontal", from_=0, to=len(hardware.SIZES)-1,
                               variable=self.size, showvalue=False, command=self.estimate,
                               width=p(9), sliderlength=p(20), troughcolor=c["line"], bd=0,
                               bg=c["blue"], activebackground=c["blue"], highlightthickness=0,
                               relief="flat", sliderrelief="flat", cursor="hand2")
        self.slider.pack(fill="x", pady=(p(15), p(5)))
        ends = tk.Frame(panel, bg=c["card"])
        ends.pack(fill="x")
        self.label(ends, "1.5B", 11, "muted").pack(side="left")
        self.label(ends, "70B", 11, "muted").pack(side="right")
        choices = tk.Frame(panel, bg=c["card"])
        choices.pack(fill="x", pady=p(9))
        self.precisions = {}
        for key in hardware.BYTES:
            btn = self.button(choices, key, lambda q=key: self.estimate(precision=q), small=True)
            btn.pack(side="left", expand=True, fill="x", padx=p(2))
            self.precisions[key] = btn
        self.estimate_label = self.label(panel, "", 15, bold=True)
        self.estimate_label.pack(anchor="w", pady=(p(6), p(6)))
        self.bars = tk.Canvas(panel, height=p(100), bg=c["card"], highlightthickness=0)
        self.bars.pack(fill="x")
        self.bars.bind("<Configure>", self.estimate)
        self.label(panel, "预算为可用容量的 85%，显存取单卡最高值。长上下文可能需要更多空间。", 12,
                   "muted", wraplength=p(272)).pack(anchor="w")

    def estimate(self, event=None, precision=None):
        if precision:
            self.precision = precision
        c, p, chart = self.c, self.p, self.bars
        for key, btn in self.precisions.items():
            active = key == self.precision
            color = "#385ae8" if active else c["pale"]
            btn.configure(bg=color, fg="white" if active else c["blue"], highlightbackground=color)
        size = hardware.SIZES[self.size.get()]
        need = hardware.required(size, self.precision)
        self.params.configure(text=f"{size:g}B")
        self.estimate_label.configure(text=f"预计需要 {need:.1f} GiB")
        chart.delete("all")
        width = chart.winfo_width() - 2
        if width < 10:
            return
        ram = next((r.free_gib for r in self.rows if r.key == "ram"), None)
        vram = max((r.free_gib for r in self.rows if r.key.startswith("gpu:")
                    and r.free_gib is not None), default=None)
        for i, (label, free) in enumerate((("内存", ram), ("显存", vram))):
            y = p(i * 48)
            ok = free is not None and need <= free * .85
            color = c["green" if ok else "amber"] if free is not None else c["muted"]
            title = f"{label}预算 {free * .85:.1f} GiB" if free is not None else label
            info = ("可尝试" if ok else "偏紧") if free is not None else "暂无数据"
            chart.create_text(1, y+p(11), text=title, font=self.font(13), fill=c["text"], anchor="w")
            chart.create_text(width, y+p(11), text=info, font=self.font(12, True), fill=color, anchor="e")
            chart.create_rectangle(1, y+p(27), width, y+p(33), width=0, fill=c["line"])
            if free is not None:
                fill = width * min(1, need / (free * .85)) if free else width
                chart.create_rectangle(1, y+p(27), fill, y+p(33), width=0, fill=color)

    def items(self):
        rows = [r for r in self.rows if r.group == self.page]
        if not rows and self.page == 3:
            return [Finding(h, "skip", INTRO[3]) for h in HOSTS]
        return rows

    def switch(self, page):
        self.page = page
        rows = self.items()
        focus = next((i for i, r in enumerate(rows) if r.state in ALERT), 0)
        self.table.yview_moveto(0)
        self.choose(focus)

    def render(self, event=None):
        p, c, table = self.p, self.c, self.table
        width, height = table.winfo_width(), table.winfo_height()
        if width < 10:
            return
        items = self.items()
        self.pitch = min(p(78 if self.page == 2 else 64), max(p(45), (height - 2) // len(items)))
        full = self.pitch * len(items)
        if full > height - 2:
            self.scroll.pack(side="right", fill="y")
        else:
            self.scroll.pack_forget()
        table.configure(scrollregion=(0, 0, width, full))
        table.delete("all")
        value_x, status_x = round(width * .445), width - p(108)
        self.header.delete("all")
        for x, title in ((p(20), "检测项"), (value_x, FIELDS[self.page]), (status_x, "状态")):
            self.header.create_text(x, p(21), anchor="w", text=title, font=self.font(12, True), fill=c["muted"])
        for i, row in enumerate(items):
            y = i * self.pitch
            mid = y + self.pitch // 2
            if i == self.selected:
                table.create_rectangle(0, y, width, y+self.pitch, fill=c["pale"], width=0)
                table.create_rectangle(0, y, p(4), y+self.pitch, fill=c["blue"], width=0)
            table.create_line(0, y, width, y, fill=c["line"])
            mark, key = SYMBOLS.get(row.key, ("G", "green"))
            fg = c[key]
            table.create_oval(p(18), mid-p(15), p(48), mid+p(15), fill=blend(fg, c["card"], .12), outline="")
            table.create_text(p(33), mid, text=mark, fill=fg, font=self.font(13, True, True))
            size = 13 if row.key in HOSTS else 14
            extra = ""
            if self.pitch >= p(57) and row.free_gib is not None:
                extra = f"可用 {row.free_gib:.1f} GiB"
                if row.key.startswith("gpu:"):
                    extra = row.advice.split("。")[0].split(" · ")[0]
                    if len(extra) > 25:
                        extra = extra[:23] + "…"
            table.create_text(p(59), mid - (p(9) if extra else 0), text=row.title,
                              anchor="w", fill=c["text"], font=self.font(size, True))
            if extra:
                table.create_text(p(59), mid+p(12), text=extra, anchor="w",
                                  fill=c["muted"], font=self.font(11))
            value = row.value or "—"
            table.create_text(value_x, mid, text=value, anchor="w", fill=c["muted"],
                              font=self.font(12 if len(value) > 15 else 13, mono=value.isascii()))
            fg = c[STATE_COLOR.get(row.state, "muted")]
            status = "检测中" if self.busy else LABELS[row.state]
            pill(table, status_x-p(5), mid-p(13), p(93), p(26), blend(fg, c["card"], .11))
            table.create_oval(status_x+p(6), mid-p(4), status_x+p(14), mid+p(4), fill=fg, outline="")
            table.create_text(status_x+p(21), mid, text=status, anchor="w", fill=fg, font=self.font(12, True))
        if self.page == 3 and self.complete:
            self.latency_chart(items, full, width)

    def latency_chart(self, items, y, width):
        """Use the same scale for both HTTP timings. Never graph a timeout as zero."""
        p, c, table = self.p, self.c, self.table
        samples = [r for r in items if r.latency_ms is not None]
        if not samples:
            return
        maximum = max(1, max(r.latency_ms for r in samples))
        y += p(24)
        table.create_text(p(18), y, anchor="w", text="本次往返耗时", font=self.font(13, True), fill=c["text"])
        for i, row in enumerate(samples):
            mid = y + p(39 + i*38)
            x, w = p(104), width-p(206)
            label = "OpenAI" if row.key == HOSTS[0] else "DeepSeek"
            table.create_text(p(18), mid, text=label, font=self.font(12), fill=c["muted"], anchor="w")
            table.create_rectangle(x, mid-p(4), x+w, mid+p(4), fill=c["line"], width=0)
            table.create_rectangle(x, mid-p(4), x+w*row.latency_ms/maximum, mid+p(4),
                                   fill=c["blue" if row.key == HOSTS[0] else "green"], width=0)
            table.create_text(width-p(23), mid, text=f"{row.latency_ms} ms", anchor="e",
                              font=self.font(12, mono=True), fill=c["text"])

    def click(self, event):
        self.table.focus_set()
        index = int(self.table.canvasy(event.y) // self.pitch)
        if index < len(self.items()):
            self.choose(index)

    def choose(self, index):
        c, p = self.c, self.p
        for i, btn in enumerate(self.nav):
            color = c["pale" if i == self.page else "bg"]
            count = sum(r.state in ALERT and r.group == i for r in self.rows)
            btn.configure(bg=color, fg=c["blue" if i == self.page else "muted"],
                          highlightbackground=color, text=TABS[i] + (f"  ·  {count}" if count else ""))
        rows = self.items()
        self.selected = max(0, min(index, len(rows) - 1))
        row = rows[self.selected]
        detail = "正在检测，请稍候。" if self.busy else (row.advice or INTRO[self.page])
        if self.page != 0:
            hint = {
                1: "桌面版与 npm 版分开检查。只有独立安装且能读取版本时，才核对本地包的 Node.js 要求。",
                2: detail,
                3: "耗时包含域名解析、建连、TLS 与等待 HTTP 响应头。单次结果不代表模型生成速度。",
            }[self.page]
            self.hint.configure(text=hint)
            self.hint.pack(side="bottom", fill="x", before=self.table.master)
        else:
            self.hint.pack_forget()
        if self.page == 2:
            self.advice.pack_forget()
            self.calculator.pack(fill="both", expand=True)
            self.estimate()
        else:
            self.calculator.pack_forget()
            self.advice.pack(fill="both", expand=True)
            self.group.configure(text=TABS[self.page] + "   /   " + ("检测中" if self.busy else LABELS[row.state]))
            self.name.configure(text=row.title)
            self.detail.configure(text=detail)
            if row.command:
                self.terminal.pack(fill="x", pady=(p(12), 0))
                self.command.configure(text=row.command)
                self.copy_btn.configure(text="复制")
            else:
                self.terminal.pack_forget()
        self.render()
        if hasattr(self, "pitch"):
            y, top = self.selected * self.pitch, self.table.canvasy(0)
            height = self.table.winfo_height()
            if y < top or y + self.pitch > top + height:
                target = y if y < top else y + self.pitch - height + 2
                self.table.yview_moveto(target / (len(rows) * self.pitch))

    def copy(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.items()[self.selected].command)
        self.copy_btn.configure(text="已复制")

    def start(self, event=None):
        if self.busy:
            return
        self.busy, self.complete, self.failed = True, False, False
        self.rows = placeholders()
        self.refresh()
        self.switch(self.page)
        self.show_options()
        Thread(target=run_scan, args=(self.outbox, self.versions.get(), self.network.get(),
                                      self.gpu.get()), daemon=True).start()
        self.root.after(65, self.poll)

    def poll(self):
        try:
            rows = self.outbox.get_nowait()
        except Empty:
            self.root.after(65, self.poll)
            return
        self.busy = False
        self.failed, self.complete = rows is None, rows is not None
        self.rows = rows or placeholders()
        self.completed_at = datetime.now().astimezone()
        self.refresh()
        self.switch(self.page)

    def export(self, event=None):
        if not self.complete:
            return
        filename = filedialog.asksaveasfilename(
            parent=self.root, title="导出新报告", defaultextension=".json",
            initialfile=self.completed_at.strftime("diagnosis-%Y%m%d-%H%M%S.json"),
            filetypes=[("JSON", "*.json")])
        if not filename:
            return
        try:
            save_report(Path(filename), self.rows, self.completed_at)
        except FileExistsError:
            messagebox.showwarning("已保留原文件", "文件已存在，请换一个文件名。", parent=self.root)
        except OSError:
            messagebox.showerror("无法导出", "请选择有写入权限的文件夹。", parent=self.root)
        else:
            self.footer.configure(text="报告已保存到本机。分享前请检查报告内容。")


def main():
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.SetProcessDPIAware()
    root = tk.Tk()
    app = App(root)
    if "--smoke-test" in sys.argv:
        root.withdraw()
        root.update_idletasks()
        app.start()

        def finish():
            if app.busy:
                root.after(100, finish)
                return
            for i in range(len(TABS)):
                app.switch(i)
            app.toggle()
            root.quit()

        root.after(100, finish)
        root.after(15000, root.quit)
        root.mainloop()
        root.destroy()
        return 0 if app.complete and app.dark else 1
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
