"""主窗口：WBText 的菜单、工具栏、编辑区与状态栏。"""

from __future__ import annotations

import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, font as tkfont, messagebox

from . import APP_NAME
from . import settings as settings_mod
from . import textio
from .dialogs import ask_save_options, show_about
from .finder import FindDialog
from .theme import THEMES

EDITOR_FONT_CANDIDATES = (
    "Cascadia Mono",
    "Cascadia Code",
    "JetBrains Mono",
    "Consolas",
    "Courier New",
)
UI_FONT_CANDIDATES = ("Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI")

FILE_TYPES = [
    (
        "文本文件",
        "*.txt *.md *.log *.json *.csv *.tsv *.ini *.conf *.cfg *.xml *.yml *.yaml "
        "*.html *.css *.js *.ts *.py *.c *.h *.cpp *.hpp *.java *.go *.rs *.sql *.bat *.sh",
    ),
    ("所有文件", "*.*"),
]


class EditorApp:
    def __init__(self, root: tk.Tk, initial_path: str | None = None):
        self.root = root
        self.cfg = settings_mod.load()
        dark_start = self.cfg["theme"] == "dark"
        self.theme = THEMES["dark" if dark_start else "light"]
        self.dark = dark_start

        self.current_path: Path | None = None
        self.encoding = "utf-8"
        self.eol = "\n"
        self.dirty = False
        self._find_dialog: FindDialog | None = None
        self._buttons: list[tk.Button] = []
        self._dividers: list[tk.Frame] = []
        self._menus: list[tk.Menu] = []
        self._gutter_after: str | None = None
        self._last_term = ""
        self._last_case = False
        self._last_dir = self.cfg.get("last_dir") or str(Path.home())
        self.wrap = bool(self.cfg["wrap"])
        self.show_line_numbers = bool(self.cfg["line_numbers"])

        # ---- 字体 ----------------------------------------------------------
        available = set(tkfont.families(root))
        fam = self.cfg.get("font_family") or ""
        if not fam or fam not in available:
            fam = next((f for f in EDITOR_FONT_CANDIDATES if f in available), "Courier New")
        self.base_font_size = int(self.cfg["font_size"])
        self.editor_font = tkfont.Font(root=root, family=fam, size=self.base_font_size)
        ui_fam = next((f for f in UI_FONT_CANDIDATES if f in available), None)
        if ui_fam:
            self.ui_font = tkfont.Font(root=root, family=ui_fam, size=9)
        else:
            self.ui_font = tkfont.nametofont("TkDefaultFont").copy()
            self.ui_font.configure(size=9)

        # ---- 窗口 ----------------------------------------------------------
        root.title(APP_NAME)
        scale = 1.0
        try:
            scale = max(1.0, root.winfo_fpixels("1i") / 96.0)
        except tk.TclError:
            pass
        geometry = self.cfg["geometry"]
        if geometry == settings_mod.DEFAULTS["geometry"] and scale > 1.01:
            geometry = (
                f"{int(1120 * scale)}x{int(720 * scale)}+{int(120 * scale)}+{int(70 * scale)}"
            )
        root.geometry(geometry)
        root.minsize(int(760 * scale), int(480 * scale))
        root.configure(bg=self.theme["root_bg"])
        if self.cfg.get("maximized"):
            try:
                root.state("zoomed")
            except tk.TclError:
                pass

        self.var_wrap = tk.BooleanVar(value=self.wrap)
        self.var_ln = tk.BooleanVar(value=self.show_line_numbers)
        self.var_dark = tk.BooleanVar(value=dark_start)

        self._build_menu()
        self._build_toolbar()
        self._build_status()
        self._build_editor()
        self._bind_keys()
        self.apply_theme()
        self._rebuild_recent()

        root.protocol("WM_DELETE_WINDOW", self.on_close)

        # ---- 初始内容 ------------------------------------------------------
        if initial_path and Path(initial_path).is_file():
            self.load_path(initial_path)
        else:
            self._set_content("")
        self.text.focus_set()

    # ------------------------------------------------------------------ 构建
    def _build_menu(self) -> None:
        menubar = tk.Menu(self.root, tearoff=0)
        self.root.configure(menu=menubar)
        self.menubar = menubar

        m_file = tk.Menu(menubar, tearoff=0, font=self.ui_font)
        m_file.add_command(label="新建", accelerator="Ctrl+N", command=self.new_file)
        m_file.add_command(label="打开…", accelerator="Ctrl+O", command=self.open_dialog)
        self.recent_menu = tk.Menu(m_file, tearoff=0, font=self.ui_font)
        m_file.add_cascade(label="最近打开", menu=self.recent_menu)
        m_file.add_separator()
        m_file.add_command(label="保存", accelerator="Ctrl+S", command=self.save)
        m_file.add_command(label="另存为…", accelerator="Ctrl+Shift+S", command=self.save_as)
        m_file.add_separator()
        m_file.add_command(label="退出", accelerator="Alt+F4", command=self.on_close)
        menubar.add_cascade(label="文件", menu=m_file)

        m_edit = tk.Menu(menubar, tearoff=0, font=self.ui_font)
        m_edit.add_command(label="撤销", accelerator="Ctrl+Z", command=self.undo)
        m_edit.add_command(label="重做", accelerator="Ctrl+Y", command=self.redo)
        m_edit.add_separator()
        m_edit.add_command(label="剪切", accelerator="Ctrl+X", command=lambda: self._event("<<Cut>>"))
        m_edit.add_command(label="复制", accelerator="Ctrl+C", command=lambda: self._event("<<Copy>>"))
        m_edit.add_command(label="粘贴", accelerator="Ctrl+V", command=lambda: self._event("<<Paste>>"))
        m_edit.add_separator()
        m_edit.add_command(label="全选", accelerator="Ctrl+A", command=lambda: self.select_all())
        menubar.add_cascade(label="编辑", menu=m_edit)

        m_search = tk.Menu(menubar, tearoff=0, font=self.ui_font)
        m_search.add_command(label="查找…", accelerator="Ctrl+F", command=lambda: self.open_finder("find"))
        m_search.add_command(label="替换…", accelerator="Ctrl+H", command=lambda: self.open_finder("replace"))
        m_search.add_command(label="查找下一个", accelerator="F3", command=self.find_again)
        menubar.add_cascade(label="查找", menu=m_search)

        m_view = tk.Menu(menubar, tearoff=0, font=self.ui_font)
        m_view.add_checkbutton(label="自动换行", variable=self.var_wrap, command=self.toggle_wrap)
        m_view.add_checkbutton(label="显示行号", variable=self.var_ln, command=self.toggle_line_numbers)
        m_view.add_checkbutton(label="深色模式", variable=self.var_dark, command=self.toggle_theme)
        m_view.add_separator()
        m_view.add_command(label="放大", accelerator="Ctrl+=", command=lambda: self.zoom(1))
        m_view.add_command(label="缩小", accelerator="Ctrl+-", command=lambda: self.zoom(-1))
        m_view.add_command(label="还原字号", accelerator="Ctrl+0", command=self.zoom_reset)
        menubar.add_cascade(label="视图", menu=m_view)

        m_help = tk.Menu(menubar, tearoff=0, font=self.ui_font)
        m_help.add_command(label="关于", command=self.about)
        menubar.add_cascade(label="帮助", menu=m_help)

        self._menus = [menubar, m_file, self.recent_menu, m_edit, m_search, m_view, m_help]

    def _build_toolbar(self) -> None:
        bar = tk.Frame(self.root, bg=self.theme["toolbar_bg"], padx=8, pady=5)
        bar.pack(side="top", fill="x")
        self.toolbar = bar
        items = [
            ("新建", self.new_file),
            ("打开", self.open_dialog),
            ("保存", self.save),
            ("另存为", self.save_as),
            None,
            ("撤销", self.undo),
            ("重做", self.redo),
            None,
            ("查找", lambda: self.open_finder("find")),
            ("替换", lambda: self.open_finder("replace")),
            None,
            ("自动换行", self.toggle_wrap),
            ("行号", self.toggle_line_numbers),
            ("主题", self.toggle_theme),
        ]
        for item in items:
            if item is None:
                div = tk.Frame(bar, width=1, height=18, bg=self.theme["border"])
                div.pack(side="left", padx=7, pady=2)
                self._dividers.append(div)
            else:
                label, cmd = item
                btn = tk.Button(
                    bar,
                    text=label,
                    command=cmd,
                    relief="flat",
                    bd=0,
                    padx=10,
                    pady=6,
                    cursor="hand2",
                    takefocus=0,
                    font=self.ui_font,
                )
                btn.pack(side="left", padx=1)
                self._buttons.append(btn)

    def _build_status(self) -> None:
        bar = tk.Frame(self.root, bg=self.theme["status_bg"], padx=14, pady=5)
        bar.pack(side="bottom", fill="x")
        self.status = bar

        def label(text="", side="left"):
            lbl = tk.Label(bar, text=text, bg=self.theme["status_bg"], fg=self.theme["status_fg"], font=self.ui_font)
            lbl.pack(side=side, padx=(0 if side == "left" else 16, 0))
            return lbl

        self.lbl_pos = tk.Label(bar, bg=self.theme["status_bg"], fg=self.theme["status_fg"], font=self.ui_font)
        self.lbl_pos.pack(side="left")
        self.lbl_chars = tk.Label(bar, bg=self.theme["status_bg"], fg=self.theme["status_fg"], font=self.ui_font)
        self.lbl_chars.pack(side="left", padx=(18, 0))
        self.lbl_zoom = label(side="right")
        self.lbl_eol = label(side="right")
        self.lbl_enc = label(side="right")

    def _build_editor(self) -> None:
        t = self.theme
        frame = tk.Frame(self.root, bg=t["editor_bg"])
        frame.pack(side="top", fill="both", expand=True)
        self.editor_frame = frame

        self.text = tk.Text(
            frame,
            wrap="word" if self.wrap else "none",
            undo=True,
            autoseparators=True,
            maxundo=-1,
            bd=0,
            highlightthickness=0,
            padx=14,
            pady=10,
            font=self.editor_font,
            insertwidth=2,
            spacing1=1,
            spacing2=2,
            spacing3=1,
            selectborderwidth=0,
            exportselection=False,
        )
        self.gutter = tk.Canvas(frame, width=52, highlightthickness=0, bd=0, bg=t["gutter_bg"])
        self.vbar = tk.Scrollbar(
            frame,
            orient="vertical",
            command=self.text.yview,
            width=13,
            bd=0,
            relief="flat",
            highlightthickness=0,
            elementborderwidth=0,
        )
        self.hbar_holder = tk.Frame(frame, bg=t["editor_bg"])
        self.hbar = tk.Scrollbar(
            self.hbar_holder,
            orient="horizontal",
            command=self.text.xview,
            width=13,
            bd=0,
            relief="flat",
            highlightthickness=0,
            elementborderwidth=0,
        )
        self.hbar.pack(fill="x")

        self.text.configure(yscrollcommand=self._on_yscroll, xscrollcommand=self.hbar.set)

        self.gutter.pack(side="left", fill="y")
        self.vbar.pack(side="right", fill="y")
        self.hbar_holder.pack(side="bottom", fill="x")
        self.text.pack(side="left", fill="both", expand=True)

        self.text.tag_configure("curline")
        self.text.tag_lower("curline")

        self.text.bind("<<Modified>>", self._on_modified)
        self.text.bind("<KeyRelease>", self._on_cursor_move)
        self.text.bind("<ButtonRelease-1>", self._on_cursor_move)
        self.text.bind("<Configure>", lambda _e: self._schedule_gutter())
        self.text.bind("<Control-MouseWheel>", self._on_ctrl_wheel)
        self.text.bind("<Control-Button-4>", lambda _e: self._wheel_zoom(1))
        self.text.bind("<Control-Button-5>", lambda _e: self._wheel_zoom(-1))
        self.gutter.bind("<Button-1>", self._on_gutter_click)

    def _bind_keys(self) -> None:
        r = self.root
        pairs = [
            ("<Control-n>", self.new_file),
            ("<Control-o>", self.open_dialog),
            ("<Control-s>", self.save),
            ("<Control-Shift-S>", self.save_as),
            ("<Control-Shift-s>", self.save_as),
            ("<Control-f>", lambda: self.open_finder("find")),
            ("<Control-h>", lambda: self.open_finder("replace")),
            ("<F3>", self.find_again),
            ("<Control-z>", self.undo),
            ("<Control-y>", self.redo),
            ("<Control-a>", lambda: self.select_all()),
            ("<Control-equal>", lambda: self.zoom(1)),
            ("<Control-plus>", lambda: self.zoom(1)),
            ("<Control-minus>", lambda: self.zoom(-1)),
            ("<Control-Key-0>", self.zoom_reset),
        ]
        for seq, fn in pairs:
            r.bind(seq, self._wrap_key(fn))

    @staticmethod
    def _wrap_key(fn):
        def handler(_event):
            fn()
            return "break"

        return handler

    # ------------------------------------------------------------------ 主题
    def apply_theme(self) -> None:
        t = self.theme
        r = self.root
        r.configure(bg=t["root_bg"])
        for m in self._menus:
            try:
                m.configure(
                    bg=t["menu_bg"],
                    fg=t["menu_fg"],
                    activebackground=t["menu_active_bg"],
                    activeforeground=t["menu_active_fg"],
                    disabledforeground=t["status_fg"],
                    bd=0,
                )
            except tk.TclError:
                pass
        self.toolbar.configure(bg=t["toolbar_bg"])
        for b in self._buttons:
            b.configure(
                bg=t["btn_bg"],
                fg=t["btn_fg"],
                activebackground=t["btn_active"],
                activeforeground=t["btn_fg"],
            )
        for d in self._dividers:
            d.configure(bg=t["border"])
        self.editor_frame.configure(bg=t["editor_bg"])
        self.hbar_holder.configure(bg=t["editor_bg"])
        self.text.configure(
            bg=t["editor_bg"],
            fg=t["editor_fg"],
            insertbackground=t["caret"],
            selectbackground=t["select_bg"],
            selectforeground=t["select_fg"],
            inactiveselectbackground=t["select_bg"],
        )
        self.text.tag_configure("curline", background=t["curline_bg"])
        self.text.tag_lower("curline")
        self.gutter.configure(bg=t["gutter_bg"])
        for bar in (self.vbar, self.hbar):
            bar.configure(
                bg=t["scroll_bg"],
                troughcolor=t["root_bg"],
                activebackground=t["scroll_active"],
                highlightbackground=t["root_bg"],
                highlightcolor=t["root_bg"],
            )
        self.status.configure(bg=t["status_bg"])
        for lbl in (self.lbl_pos, self.lbl_chars, self.lbl_enc, self.lbl_eol, self.lbl_zoom):
            lbl.configure(bg=t["status_bg"], fg=t["status_fg"])
        if self._find_dialog is not None and self._find_dialog.winfo_exists():
            self._find_dialog.apply_theme(t)
        self._schedule_gutter()

    # ------------------------------------------------------------------ 视图
    def _on_yscroll(self, first, last) -> None:
        self.vbar.set(first, last)
        self._schedule_gutter()

    def _on_cursor_move(self, _event=None) -> None:
        txt = self.text
        txt.tag_remove("curline", "1.0", "end")
        txt.tag_add("curline", "insert linestart", "insert lineend +1c")
        self._update_status()
        self._schedule_gutter()

    def _update_status(self) -> None:
        txt = self.text
        line, col = txt.index("insert").split(".")
        self.lbl_pos.configure(text=f"行 {line}，列 {int(col) + 1}")
        try:
            res = txt.count("1.0", "end-1c", "chars")
            count = res[0] if isinstance(res, (tuple, list)) else res
            count = int(count or 0)
        except Exception:
            count = len(txt.get("1.0", "end-1c"))
        self.lbl_chars.configure(text=f"字符 {count}")
        self.lbl_enc.configure(text=textio.label_for(self.encoding))
        self.lbl_eol.configure(text=textio.eol_label(self.eol))
        size = int(self.editor_font.cget("size"))
        zoom = round(size / max(1, self.base_font_size) * 100)
        self.lbl_zoom.configure(text=f"{zoom}%")

    def _schedule_gutter(self) -> None:
        if self._gutter_after is not None:
            try:
                self.root.after_cancel(self._gutter_after)
            except tk.TclError:
                pass
        self._gutter_after = self.root.after(15, self._redraw_gutter)

    def _redraw_gutter(self) -> None:
        self._gutter_after = None
        if not self.show_line_numbers:
            return
        g, txt, t = self.gutter, self.text, self.theme
        g.delete("all")
        try:
            total = int(txt.index("end-1c").split(".")[0])
        except tk.TclError:
            return
        digits = max(3, len(str(total)))
        width = max(48, self.editor_font.measure("0") * digits + 28)
        if int(float(g.cget("width"))) != width:
            g.configure(width=width)
        cur_line = txt.index("insert").split(".")[0]
        height = txt.winfo_height()
        i = txt.index("@0,0")
        end = txt.index("end")
        while txt.compare(i, "<", end):
            info = txt.dlineinfo(i)
            if info is None:
                break
            y = info[1]
            if y > height:
                break
            number = i.split(".")[0]
            color = t["gutter_cur_fg"] if number == cur_line else t["gutter_fg"]
            g.create_text(width - 13, y, anchor="ne", text=number, fill=color, font=self.editor_font)
            i = txt.index(f"{i} +1 line")

    def _on_gutter_click(self, event) -> str:
        idx = self.text.index(f"@0,{event.y}")
        self.text.mark_set("insert", idx)
        self.text.see(idx)
        self.text.focus_set()
        self._on_cursor_move()
        return "break"

    def _on_modified(self, _event=None) -> None:
        try:
            state = bool(self.text.edit_modified())
        except tk.TclError:
            return
        if state != self.dirty:
            self.dirty = state
            self._update_title()
        self._schedule_gutter()

    def _update_title(self) -> None:
        name = self.current_path.name if self.current_path else "未命名"
        self.root.title(f"{'● ' if self.dirty else ''}{name} — {APP_NAME}")

    # ------------------------------------------------------------------ 文件
    def _set_content(self, text: str, path=None, encoding: str = "utf-8", eol: str = "\n") -> None:
        self.text.delete("1.0", "end")
        if text:
            self.text.insert("1.0", text)
        self.text.edit_reset()
        self.text.edit_modified(False)
        try:
            self.text.tag_remove("sel", "1.0", "end")
        except tk.TclError:
            pass
        self.text.mark_set("insert", "1.0")
        self.text.see("1.0")
        self.vbar.set(0.0, 1.0)
        self.current_path = Path(path) if path else None
        self.encoding = encoding
        self.eol = eol
        self.dirty = False
        self._update_title()
        self._last_term = ""
        self._on_cursor_move()

    def new_file(self) -> None:
        if not self.confirm_discard():
            return
        self._set_content("")
        self.text.focus_set()

    def open_dialog(self) -> None:
        path = filedialog.askopenfilename(
            parent=self.root,
            title="打开文本文件",
            initialdir=self._last_dir,
            filetypes=FILE_TYPES,
        )
        if not path:
            return
        if not self.confirm_discard():
            return
        self.load_path(path)

    def load_path(self, path) -> bool:
        p = Path(path)
        try:
            text, enc, eol, binary = textio.read_text(p)
        except OSError as exc:
            messagebox.showerror(APP_NAME, f"无法打开文件：\n{p}\n\n{exc}", parent=self.root)
            return False
        if binary:
            proceed = messagebox.askyesno(
                APP_NAME,
                f"“{p.name}”看起来不是纯文本文件，可能包含二进制内容。\n仍然尝试以文本方式打开吗？",
                parent=self.root,
            )
            if not proceed:
                return False
        self._set_content(text, p, enc, eol)
        self._last_dir = str(p.parent)
        self._remember(p)
        return True

    def save(self) -> bool:
        if self.current_path is None:
            return self.save_as()
        return self._write(self.current_path, self.encoding, self.eol)

    def save_as(self) -> bool:
        initial_name = self.current_path.name if self.current_path else "未命名.txt"
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="另存为",
            initialdir=str(self.current_path.parent) if self.current_path else self._last_dir,
            initialfile=initial_name,
            defaultextension="",
            filetypes=FILE_TYPES,
        )
        if not path:
            return False
        options = ask_save_options(self.root, self.theme, self.encoding, self.eol, self.ui_font)
        if options is None:
            return False
        enc, eol = options
        ok = self._write(Path(path), enc, eol)
        if ok:
            self.current_path = Path(path)
            self.encoding = enc
            self.eol = eol
            self._last_dir = str(Path(path).parent)
            self._remember(Path(path))
            self._update_title()
            self._update_status()
        return ok

    def _write(self, path: Path, enc: str, eol: str) -> bool:
        try:
            textio.write_text(path, self.text.get("1.0", "end-1c"), enc, eol)
        except OSError as exc:
            messagebox.showerror(APP_NAME, f"保存失败：\n{path}\n\n{exc}", parent=self.root)
            return False
        self.text.edit_modified(False)
        self.dirty = False
        self._update_title()
        self._update_status()
        return True

    def confirm_discard(self) -> bool:
        if not self.dirty:
            return True
        name = self.current_path.name if self.current_path else "未命名"
        answer = messagebox.askyesnocancel(
            APP_NAME,
            f"“{name}”有尚未保存的修改，要先保存吗？",
            parent=self.root,
        )
        if answer is None:
            return False
        if answer:
            return self.save()
        return True

    # ------------------------------------------------------------------ 最近
    def _remember(self, path: Path) -> None:
        settings_mod.push_recent(self.cfg, str(path))
        self._rebuild_recent()

    def _rebuild_recent(self) -> None:
        m = self.recent_menu
        m.delete(0, "end")
        recent = self.cfg.get("recent", [])
        if not recent:
            m.add_command(label="（暂无记录）", state="disabled")
            return
        for index, path in enumerate(recent, 1):
            label = f"{index}. {Path(path).name}  —  {path}"
            if len(label) > 80:
                label = label[:79] + "…"
            m.add_command(label=label, command=lambda p=path: self._open_recent(p))
        m.add_separator()
        m.add_command(label="清空记录", command=self._clear_recent)

    def _open_recent(self, path: str) -> None:
        if not self.confirm_discard():
            return
        if not Path(path).is_file():
            messagebox.showwarning(APP_NAME, f"文件已不存在：\n{path}", parent=self.root)
            self.cfg["recent"] = [p for p in self.cfg.get("recent", []) if p != path]
            self._rebuild_recent()
            return
        self.load_path(path)

    def _clear_recent(self) -> None:
        self.cfg["recent"] = []
        self._rebuild_recent()

    # ------------------------------------------------------------------ 编辑
    def _event(self, sequence: str) -> str:
        self.text.event_generate(sequence)
        return "break"

    def undo(self) -> None:
        try:
            self.text.edit_undo()
        except tk.TclError:
            pass
        self._on_cursor_move()

    def redo(self) -> None:
        try:
            self.text.edit_redo()
        except tk.TclError:
            pass
        self._on_cursor_move()

    def select_all(self) -> str:
        self.text.tag_remove("sel", "1.0", "end")
        self.text.tag_add("sel", "1.0", "end-1c")
        self._on_cursor_move()
        return "break"

    # ------------------------------------------------------------------ 查找
    def open_finder(self, mode: str = "find") -> None:
        if self._find_dialog is not None and self._find_dialog.winfo_exists():
            d = self._find_dialog
            d.deiconify()
            d.lift()
            d.focus_force()
            if mode == "replace":
                d.entry_repl.focus_set()
            else:
                d.entry_term.focus_set()
            return
        self._find_dialog = FindDialog(self, mode)

    def find_again(self) -> None:
        if not self._last_term:
            self.open_finder("find")
            return
        if not self.find_next(self._last_term, self._last_case):
            self.root.bell()

    def find_next(self, term: str, case_sensitive: bool = False, from_start: bool = False) -> bool:
        if not term:
            return False
        self._last_term = term
        self._last_case = bool(case_sensitive)
        txt = self.text
        nocase = not case_sensitive
        start = "1.0" if from_start else "insert"
        try:
            sel_first = txt.index("sel.first")
            sel_last = txt.index("sel.last")
        except tk.TclError:
            sel_first = sel_last = None
        if not from_start and sel_first is not None:
            selected = txt.get(sel_first, sel_last)
            same = selected == term if case_sensitive else selected.lower() == term.lower()
            if same:
                start = sel_last
        pos = txt.search(term, start, stopindex="end", nocase=nocase)
        if not pos:
            pos = txt.search(term, "1.0", stopindex="end", nocase=nocase)
        if not pos:
            return False
        end = f"{pos}+{len(term)}c"
        txt.tag_remove("sel", "1.0", "end")
        txt.tag_add("sel", pos, end)
        txt.mark_set("insert", end)
        txt.see(pos)
        self._on_cursor_move()
        return True

    def replace_one(self, term: str, repl: str, case_sensitive: bool = False) -> bool:
        if not term:
            return False
        txt = self.text
        try:
            sel_first = txt.index("sel.first")
            sel_last = txt.index("sel.last")
        except tk.TclError:
            sel_first = sel_last = None
        if sel_first is not None:
            selected = txt.get(sel_first, sel_last)
            same = selected == term if case_sensitive else selected.lower() == term.lower()
            if same:
                txt.edit_separator()
                txt.delete(sel_first, sel_last)
                txt.insert(sel_first, repl)
                txt.edit_separator()
                txt.tag_remove("sel", "1.0", "end")
                txt.mark_set("insert", f"{sel_first}+{len(repl)}c")
                self.find_next(term, case_sensitive)
                self._on_cursor_move()
                return True
        return self.find_next(term, case_sensitive)

    def replace_all(self, term: str, repl: str, case_sensitive: bool = False) -> int:
        if not term or term == repl:
            return 0
        txt = self.text
        nocase = not case_sensitive
        count = 0
        pos = "1.0"
        txt.tag_remove("sel", "1.0", "end")
        txt.edit_separator()
        while True:
            found = txt.search(term, pos, stopindex="end", nocase=nocase)
            if not found:
                break
            txt.delete(found, f"{found}+{len(term)}c")
            txt.insert(found, repl)
            count += 1
            pos = f"{found}+{len(repl)}c"
            if count > 200000:
                break
        txt.edit_separator()
        txt.mark_set("insert", "1.0")
        self._on_cursor_move()
        return count

    # ------------------------------------------------------------------ 开关
    def toggle_wrap(self) -> None:
        self.wrap = not self.wrap
        self.var_wrap.set(self.wrap)
        self.text.configure(wrap="word" if self.wrap else "none")
        self._schedule_gutter()

    def toggle_line_numbers(self) -> None:
        self.show_line_numbers = not self.show_line_numbers
        self.var_ln.set(self.show_line_numbers)
        if self.show_line_numbers:
            self.gutter.pack(side="left", fill="y", before=self.text)
            self._redraw_gutter()
        else:
            self.gutter.pack_forget()

    def toggle_theme(self) -> None:
        self.dark = not self.dark
        self.var_dark.set(self.dark)
        self.theme = THEMES["dark" if self.dark else "light"]
        self.apply_theme()

    def zoom(self, delta: int) -> None:
        size = int(self.editor_font.cget("size")) + delta
        if not (6 <= size <= 48):
            return
        self.editor_font.configure(size=size)
        self._update_status()
        self._schedule_gutter()

    def zoom_reset(self) -> None:
        self.editor_font.configure(size=self.base_font_size)
        self._update_status()
        self._schedule_gutter()

    def _on_ctrl_wheel(self, event) -> str:
        if event.delta > 0:
            self.zoom(1)
        elif event.delta < 0:
            self.zoom(-1)
        return "break"

    def _wheel_zoom(self, delta: int) -> str:
        self.zoom(delta)
        return "break"

    def about(self) -> None:
        show_about(self.root, self.theme, self.ui_font)

    # ------------------------------------------------------------------ 退出
    def _save_settings(self) -> None:
        try:
            cfg = self.cfg
            cfg["theme"] = "dark" if self.dark else "light"
            cfg["font_size"] = int(self.editor_font.cget("size"))
            cfg["font_family"] = str(self.editor_font.cget("family"))
            cfg["wrap"] = bool(self.wrap)
            cfg["line_numbers"] = bool(self.show_line_numbers)
            cfg["last_dir"] = self._last_dir
            maximized = False
            try:
                maximized = self.root.state() == "zoomed"
            except tk.TclError:
                pass
            cfg["maximized"] = bool(maximized)
            if not maximized:
                cfg["geometry"] = self.root.geometry()
            settings_mod.save(cfg)
        except Exception:
            pass

    def on_close(self) -> None:
        if not self.confirm_discard():
            return
        self._save_settings()
        self.root.destroy()


def _enable_dpi() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            import ctypes

            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def main(argv: list[str] | None = None) -> None:
    _enable_dpi()
    args = sys.argv[1:] if argv is None else argv
    root = tk.Tk(className="WBText")
    try:
        base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
        icon = base / "wbtext.ico"
        if icon.is_file():
            root.iconbitmap(str(icon))
    except Exception:
        pass
    try:
        root.tk.call("tk", "scaling", root.winfo_fpixels("1i") / 72.0)
    except Exception:
        pass

    def report(exc, val, tb):
        import traceback

        traceback.print_exception(exc, val, tb)
        try:
            messagebox.showerror(APP_NAME, f"出现了一点意外：\n{val}")
        except Exception:
            pass

    root.report_callback_exception = report

    initial = None
    for arg in args:
        candidate = Path(arg).expanduser()
        if candidate.is_file():
            initial = str(candidate)
            break

    EditorApp(root, initial)
    root.mainloop()
