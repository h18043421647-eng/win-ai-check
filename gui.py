"""Win AI Check desktop. All Tk operations stay on the main thread."""
from datetime import datetime
from pathlib import Path
from queue import Empty, Queue
import sys
from threading import Thread
import tkinter as tk
from tkinter import filedialog, messagebox

from check import BASIC, HOSTS, LABELS, TOOLS, VERSION, Finding, save_report, scan

BG, WHITE, INK, MUTED = "#f3f5fa", "#ffffff", "#182546", "#5e6d85"
NAVY, BLUE, PALE, LINE = "#172448", "#354edd", "#edf1ff", "#e1e6f0"
THEME = {
    "idle": ("#78859c", "#f1f4f8"),
    "found": ("#047455", "#def6ec"),
    "missing": ("#b52a48", "#ffe8ec"),
    "optional": ("#53647e", "#edf1f7"),
    "review": ("#94500c", "#fff1d9"),
    "http": ("#2456bd", "#e6f0ff"),
    "error": ("#b52a48", "#ffe8ec"),
}
SYMBOLS = {
    "node": ("JS", "#127054", "#def6ec"), "npm": ("n", "#bc3650", "#ffe9ed"),
    "python": ("Py", "#235999", "#e2efff"), "git": ("G", "#b5471c", "#ffebdf"),
    "codex": (">_", "#354854", "#e7eff1"), "claude": ("C", "#b54d28", "#ffeae2"),
    "gemini": ("G", "#6440c4", "#eee8ff"),
}
WAITING = "点击「开始检测」查找命令。选中一行即可查看建议，或复制下方命令到终端手动验证。"


def overview(rows):
    count = sum(r.state == "found" for r in rows if r.key in BASIC)
    attention = sum(r.state in ("review", "missing", "error") for r in rows)
    focus = next((i for i, r in enumerate(rows) if r.state in ("review", "missing", "error")), 0)
    return count, attention, focus


def run_scan(outbox, versions, network):
    try:
        outbox.put(scan(versions, network))
    except Exception:
        # Do not send system exception text (possibly containing local paths) to the UI.
        outbox.put(None)


class App:
    def __init__(self, root):
        self.root = root
        root.title(f"Win AI Check   ·   v{VERSION}")
        root.configure(bg=BG)
        dpi = root.winfo_fpixels("1i") / 96
        self.scale = max(.78, min(dpi, root.winfo_screenwidth() / 920, root.winfo_screenheight() / 705))
        p = self.p
        root.minsize(p(845), p(590))
        width = min(p(1000), root.winfo_screenwidth() - p(32))
        height = min(p(704), root.winfo_screenheight() - p(98))
        root.geometry(f"{width}x{height}")
        self.family = "Microsoft YaHei UI" if sys.platform == "win32" else "Noto Sans CJK SC"
        self.mono = "Consolas" if sys.platform == "win32" else "DejaVu Sans Mono"
        self.versions, self.network = tk.BooleanVar(root), tk.BooleanVar(root)
        self.outbox = Queue()
        self.busy = self.complete = False
        self.selected = 0
        self.rows = [Finding(key, "idle", WAITING) for key in TOOLS]
        self.toolbar()
        self.banner()
        self.footer = self.label(root, "默认离线  ·  不收集 API 密钥", 12, MUTED, BG)
        self.footer.pack(side="bottom", anchor="w", padx=p(28), pady=p(12))
        self.content()
        self.choose(0)
        self.draw_ring(0)
        root.bind("<F5>", self.start)
        root.bind("<Control-s>", self.export)

    def p(self, size):
        return round(size * self.scale)

    def font(self, size, bold=False, mono=False):
        return (self.mono if mono else self.family, -self.p(size), "bold" if bold else "normal")

    def label(self, parent, text, size=14, color=INK, bg=WHITE, bold=False, **kw):
        return tk.Label(parent, text=text, font=self.font(size, bold), fg=color, bg=bg,
                        bd=0, padx=0, pady=0, anchor="w", justify="left", **kw)

    def button(self, parent, text, action, primary=False):
        bg, fg = (BLUE, WHITE) if primary else (PALE, BLUE)
        b = tk.Button(parent, text=text, command=action, font=self.font(14, True),
                      bg=bg, fg=fg, relief="flat", overrelief="flat", cursor="hand2",
                      activebackground="#253bba" if primary else "#dfe6ff",
                      activeforeground=fg, disabledforeground="#96a2ba",
                      bd=0, padx=self.p(17), pady=self.p(8), highlightthickness=1,
                      highlightcolor="#8999ff", highlightbackground=bg)
        b.bind("<Return>", lambda event: b.invoke())
        return b

    def toolbar(self):
        p = self.p
        bar = tk.Frame(self.root, bg=BG)
        bar.pack(fill="x", padx=p(28), pady=p(19))
        icon = tk.Canvas(bar, width=p(38), height=p(38), bg=BLUE, highlightthickness=0)
        icon.pack(side="left", padx=(0, p(11)))
        icon.create_line(*map(p, (5, 20, 12, 20, 16, 10, 22, 28, 26, 18, 33, 18)),
                         width=p(3), fill="white", joinstyle="round", capstyle="round")
        self.label(bar, "Win AI Check", 22, INK, BG, True).pack(side="left")
        self.label(bar, f"v{VERSION}", 12, MUTED, BG).pack(side="left", padx=p(9), pady=(p(5), 0))
        self.start_btn = self.button(bar, "开始检测", self.start, True)
        self.start_btn.pack(side="right")
        self.export_btn = self.button(bar, "导出报告", self.export)
        self.export_btn.configure(state="disabled")
        self.export_btn.pack(side="right", padx=p(12))

    def banner(self):
        p = self.p
        panel = tk.Frame(self.root, bg=NAVY)
        panel.pack(fill="x", padx=p(28), pady=(0, p(18)))
        self.ring = tk.Canvas(panel, width=p(90), height=p(90), bg=NAVY, highlightthickness=0)
        self.ring.pack(side="left", padx=(p(22), p(20)), pady=p(20))
        options = tk.Frame(panel, bg=NAVY)
        options.pack(side="right", padx=p(22))
        self.options = []
        for text, var in (("读取版本", self.versions), ("检查 API 连接", self.network)):
            button = tk.Checkbutton(options, text=text, variable=var, bg=NAVY, fg=WHITE,
                                    activebackground=NAVY, activeforeground=WHITE,
                                    selectcolor=BLUE, font=self.font(14, True), bd=0,
                                    highlightthickness=1, highlightbackground=NAVY,
                                    cursor="hand2", padx=p(6), command=self.show_options)
            button.pack(anchor="w", pady=p(3))
            self.options.append(button)
        tk.Frame(panel, bg="#3a496a", width=1).pack(side="right", fill="y", pady=p(25))
        text = tk.Frame(panel, bg=NAVY)
        text.pack(side="left", fill="x", expand=True)
        self.heading = self.label(text, "开发环境自检", 23, WHITE, NAVY, True)
        self.heading.pack(anchor="w")
        self.summary = self.label(text, "4 个基础工具   /   3 个可选 AI 工具", 14, "#c4cfe7", NAVY)
        self.summary.pack(anchor="w", pady=(p(6), 0))

    def show_options(self):
        if self.network.get():
            note = "联网项会向 OpenAI 和 DeepSeek 发送无密钥请求。仅在服务支持地区使用。"
        else:
            note = "仅检测本机命令。"
        if self.versions.get():
            note = "会执行 --version，仅在信任 PATH 时使用。 " + note
        self.footer.configure(text=note)

    def draw_ring(self, count):
        p, ring = self.p, self.ring
        ring.delete("all")
        box = [p(i) for i in (5, 5, 85, 85)]
        ring.create_oval(*box, width=p(6), outline="#37486e")
        if count:
            ring.create_arc(*box, start=90, extent=-359.99 * count / len(BASIC), width=p(6),
                            style="arc", outline="#65ebcc")
        value = f"{count}/{len(BASIC)}" if self.complete else ("…" if self.busy else "—")
        ring.create_text(p(45), p(36), text=value, font=self.font(21, True), fill=WHITE)
        ring.create_text(p(45), p(60), text="基础工具", font=self.font(11), fill="#c4cfe7")

    def content(self):
        p = self.p
        body = tk.Frame(self.root, bg=BG)
        body.pack(fill="both", expand=True, padx=p(28))
        side = tk.Frame(body, bg=WHITE, width=p(299), highlightthickness=1, highlightbackground=LINE)
        side.pack(side="right", fill="y", padx=(p(17), 0))
        side.pack_propagate(False)
        inner = tk.Frame(side, bg=WHITE)
        inner.pack(fill="both", expand=True, padx=p(21), pady=p(20))
        self.label(inner, "排查建议", 16, INK, WHITE, True).pack(anchor="w")
        tk.Frame(inner, bg=LINE, height=1).pack(fill="x", pady=p(16))
        self.group = self.label(inner, "", 12, BLUE, WHITE, True)
        self.group.pack(anchor="w")
        self.name = self.label(inner, "", 19, INK, WHITE, True, wraplength=p(250))
        self.name.pack(anchor="w", pady=(p(3), p(9)))
        self.detail = self.label(inner, "", 14, MUTED, WHITE, wraplength=p(250))
        self.detail.pack(anchor="w")
        self.terminal = tk.Frame(inner, bg=WHITE)
        self.label(self.terminal, "终端验证", 12, MUTED).pack(anchor="w", pady=(0, p(6)))
        strip = tk.Frame(self.terminal, bg=NAVY)
        strip.pack(fill="x")
        self.copy_btn = self.button(strip, "复制", self.copy, True)
        self.copy_btn.configure(padx=p(7), pady=p(4), font=self.font(12, True))
        self.copy_btn.pack(side="right", padx=p(5), pady=p(5))
        self.command = tk.Label(strip, fg="#f1f7ff", bg=NAVY, font=self.font(14, mono=True),
                                anchor="w", padx=p(9))
        self.command.pack(side="left", fill="x", expand=True)

        table = tk.Frame(body, bg=WHITE, highlightthickness=1, highlightbackground=LINE)
        table.pack(fill="both", expand=True)
        self.header = tk.Canvas(table, height=p(45), bg="#f8faff", highlightthickness=0)
        self.header.pack(fill="x")
        self.scroll = tk.Scrollbar(table)
        self.table = tk.Canvas(table, bg=WHITE, highlightthickness=1, highlightcolor=BLUE,
                               highlightbackground=WHITE, takefocus=True, bd=0,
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

    def render(self, event=None):
        p, table = self.p, self.table
        width, height = table.winfo_width(), table.winfo_height()
        if width < 10:
            return
        self.pitch = max(p(46), (height - 2) // len(self.rows))
        full = self.pitch * len(self.rows)
        if full > height - 2:
            self.scroll.pack(side="right", fill="y")
        else:
            self.scroll.pack_forget()
        table.configure(scrollregion=(0, 0, width, full))
        table.delete("all")
        version_x, status_x = round(width * .49), width - p(106)
        self.header.delete("all")
        for x, title in ((p(20), "检测项"), (version_x, "版本 / 响应"), (status_x, "状态")):
            self.header.create_text(x, p(23), anchor="w", text=title, font=self.font(12, True), fill=MUTED)
        for i, row in enumerate(self.rows):
            y = i * self.pitch
            mid = y + self.pitch // 2
            if i == self.selected:
                table.create_rectangle(0, y, width, y + self.pitch, fill=PALE, width=0)
                table.create_rectangle(0, y, p(4), y + self.pitch, fill=BLUE, width=0)
            table.create_line(0, y, width, y, fill=LINE)
            mark, fg, bg = SYMBOLS.get(row.key, ("↗", BLUE, PALE))
            table.create_oval(p(18), mid - p(15), p(48), mid + p(15), fill=bg, width=0)
            table.create_text(p(33), mid, text=mark, fill=fg, font=self.font(13, True, True))
            table.create_text(p(59), mid, text=row.title, anchor="w", fill=INK, font=self.font(14, True))
            table.create_text(version_x, mid, text=row.version or "—", anchor="w",
                              fill=MUTED, font=self.font(13, mono=True))
            fg, bg = THEME[row.state]
            status = LABELS.get(row.state, "检测中" if self.busy else "待检测")
            table.create_rectangle(status_x - p(4), mid - p(13), status_x + p(86), mid + p(13), fill=bg, width=0)
            table.create_oval(status_x + p(6), mid - p(4), status_x + p(14), mid + p(4), fill=fg, outline="")
            table.create_text(status_x + p(20), mid, text=status, anchor="w", fill=fg, font=self.font(12, True))

    def click(self, event):
        self.table.focus_set()
        self.choose(int(self.table.canvasy(event.y) // self.pitch))

    def choose(self, index):
        self.selected = max(0, min(index, len(self.rows) - 1))
        row = self.rows[self.selected]
        self.render()
        if hasattr(self, "pitch"):
            y, top = self.selected * self.pitch, self.table.canvasy(0)
            height = self.table.winfo_height()
            if y < top or y + self.pitch > top + height:
                target = y if y < top else y + self.pitch - height + 2
                self.table.yview_moveto(target / (len(self.rows) * self.pitch))
        group = "基础工具" if row.key in BASIC else ("网络检查" if row.key in HOSTS else "可选 AI 工具")
        self.group.configure(text=group + "   /   " + LABELS.get(row.state, "检测中" if self.busy else "待检测"))
        self.name.configure(text=row.title)
        self.detail.configure(text=row.advice)
        if row.command:
            self.terminal.pack(fill="x", pady=(self.p(12), 0))
            self.command.configure(text=row.command)
            self.copy_btn.configure(text="复制")
        else:
            self.terminal.pack_forget()

    def copy(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.rows[self.selected].command)
        self.copy_btn.configure(text="已复制")

    def start(self, event=None):
        if self.busy:
            return
        versions, network = self.versions.get(), self.network.get()
        self.busy, self.complete = True, False
        self.start_btn.configure(text="检测中…", state="disabled")
        self.export_btn.configure(state="disabled")
        for box in self.options:
            box.configure(state="disabled")
        self.heading.configure(text="正在检测环境…")
        self.summary.configure(text="检测完成后会自动定位需要排查的项目")
        self.draw_ring(0)
        keys = list(TOOLS) + (list(HOSTS) if network else [])
        self.rows = [Finding(key, "idle", "正在检测，请稍候。") for key in keys]
        self.choose(0)
        self.show_options()
        Thread(target=run_scan, args=(self.outbox, versions, network), daemon=True).start()
        self.root.after(65, self.poll)

    def poll(self):
        try:
            rows = self.outbox.get_nowait()
        except Empty:
            self.root.after(65, self.poll)
            return
        self.busy = False
        self.start_btn.configure(state="normal", text="重新检测")
        for box in self.options:
            box.configure(state="normal")
        if rows is None:
            self.heading.configure(text="检测未完成")
            self.summary.configure(text="请关闭可选检查后重试")
            self.rows = [Finding(key, "idle", WAITING) for key in TOOLS]
            self.draw_ring(0)
            self.choose(0)
            return
        self.complete = True
        self.rows = rows
        count, attention, focus = overview(rows)
        self.heading.configure(text="基础工具齐全" if count == len(BASIC) else "基础环境待确认")
        self.completed_at = datetime.now().astimezone()
        stamp = self.completed_at.strftime("%H:%M:%S")
        self.summary.configure(text=f"共 {len(rows)} 项   /   待排查 {attention} 项   /   {stamp} 完成")
        self.draw_ring(count)
        self.choose(focus)
        self.export_btn.configure(state="normal")

    def export(self, event=None):
        if not self.complete:
            return
        filename = filedialog.asksaveasfilename(
            parent=self.root, title="导出新报告", defaultextension=".json",
            initialfile=datetime.now().strftime("diagnosis-%Y%m%d-%H%M%S.json"),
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
            else:
                root.quit()

        root.after(100, finish)
        root.after(10000, root.quit)
        root.mainloop()
        root.destroy()
        return 0 if app.complete else 1
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
