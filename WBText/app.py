"""主窗口：WBText 的菜单、工具栏、编辑区与状态栏。"""

from __future__ import annotations

import os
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

TAB_TITLE_MAX = 24


class Tab:
    """一个选项卡：独立的 Text 控件、编辑器状态与顶部标签。"""

    def __init__(self) -> None:
        self.path: Path | None = None
        self.encoding = "utf-8"
        self.eol = "\n"
        self.dirty = False
        self.title = "未命名"
        self.hover = False
        self.close_hover = False
        # Tk 控件在 _new_tab 中创建
        self.frame: tk.Frame
        self.text: tk.Text
        self.gutter: tk.Canvas
        self.vbar: tk.Scrollbar
        self.hbar_holder: tk.Frame
        self.hbar: tk.Scrollbar
        self.wrap: tk.Frame
        self.tab_frame: tk.Frame
        self.strip: tk.Frame
        self.row: tk.Frame
        self.lbl: tk.Label
        self.close: tk.Label


class EditorApp:
    def __init__(self, root: tk.Tk, initial_path: str | list[str] | None = None):
        self.root = root
        self.cfg = settings_mod.load()
        dark_start = self.cfg["theme"] == "dark"
        self.theme = THEMES["dark" if dark_start else "light"]
        self.dark = dark_start

        self.tabs: list[Tab] = []
        self._active = -1
        self._untitled_seq = 0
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
        self._build_tabbar()
        self._build_status()
        self._build_editor()
        self._bind_keys()
        self.apply_theme()
        self._rebuild_recent()

        root.protocol("WM_DELETE_WINDOW", self.on_close)

        # ---- 初始内容 ------------------------------------------------------
        if isinstance(initial_path, (list, tuple)):
            initial_paths = [str(p) for p in initial_path if p and Path(p).is_file()]
        elif initial_path and Path(initial_path).is_file():
            initial_paths = [str(initial_path)]
        else:
            initial_paths = []
        if initial_paths:
            self.open_paths(initial_paths)
        else:
            self._set_content("")
        self.text.focus_set()

    # ------------------------------------------------------------------ 当前选项卡属性
    @property
    def active_tab(self) -> Tab | None:
        if 0 <= self._active < len(self.tabs):
            return self.tabs[self._active]
        return None

    @property
    def text(self) -> tk.Text:
        return self.active_tab.text

    @property
    def gutter(self) -> tk.Canvas:
        return self.active_tab.gutter

    @property
    def vbar(self) -> tk.Scrollbar:
        return self.active_tab.vbar

    @property
    def hbar(self) -> tk.Scrollbar:
        return self.active_tab.hbar

    @property
    def hbar_holder(self) -> tk.Frame:
        return self.active_tab.hbar_holder

    @property
    def current_path(self) -> Path | None:
        tab = self.active_tab
        return tab.path if tab is not None else None

    @current_path.setter
    def current_path(self, value) -> None:
        tab = self.active_tab
        if tab is None:
            return
        tab.path = Path(value) if value is not None else None
        self._refresh_tab_header(tab)
        self._update_title()

    @property
    def encoding(self) -> str:
        tab = self.active_tab
        return tab.encoding if tab is not None else "utf-8"

    @encoding.setter
    def encoding(self, value: str) -> None:
        tab = self.active_tab
        if tab is not None:
            tab.encoding = value

    @property
    def eol(self) -> str:
        tab = self.active_tab
        return tab.eol if tab is not None else "\n"

    @eol.setter
    def eol(self, value: str) -> None:
        tab = self.active_tab
        if tab is not None:
            tab.eol = value

    @property
    def dirty(self) -> bool:
        tab = self.active_tab
        return tab.dirty if tab is not None else False

    @dirty.setter
    def dirty(self, value: bool) -> None:
        tab = self.active_tab
        if tab is None:
            return
        tab.dirty = bool(value)
        self._refresh_tab_header(tab)
        self._update_title()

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
        m_file.add_command(label="关闭选项卡", accelerator="Ctrl+W", command=self.close_current_tab)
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
        m_view.add_separator()
        m_view.add_command(label="下一个选项卡", accelerator="Ctrl+Tab", command=lambda: self.cycle_tab(1))
        m_view.add_command(label="上一个选项卡", accelerator="Ctrl+Shift+Tab", command=lambda: self.cycle_tab(-1))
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

    def _build_tabbar(self) -> None:
        bar = tk.Frame(self.root, bg=self.theme["tabbar_bg"], padx=6, pady=0)
        bar.pack(side="top", fill="x")
        self.tabbar = bar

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
        frame = tk.Frame(self.root, bg=self.theme["editor_bg"])
        frame.pack(side="top", fill="both", expand=True)
        self.editor_frame = frame
        self._new_tab(activate=True)

    # ------------------------------------------------------------------ 选项卡
    def _next_untitled_name(self) -> str:
        self._untitled_seq += 1
        return "未命名" if self._untitled_seq == 1 else f"未命名 {self._untitled_seq}"

    def _tab_name(self, tab: Tab) -> str:
        return tab.path.name if tab.path is not None else tab.title

    def _tab_label(self, tab: Tab) -> str:
        name = self._tab_name(tab)
        if len(name) > TAB_TITLE_MAX:
            name = name[: TAB_TITLE_MAX - 1] + "…"
        return ("● " if tab.dirty else "") + name

    def _new_tab(self, activate: bool = True, title: str | None = None) -> Tab:
        t = self.theme
        tab = Tab()
        tab.title = title or self._next_untitled_name()

        tab.frame = tk.Frame(self.editor_frame, bg=t["editor_bg"])
        tab.text = tk.Text(
            tab.frame,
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
        tab.gutter = tk.Canvas(tab.frame, width=52, highlightthickness=0, bd=0, bg=t["gutter_bg"])
        tab.vbar = tk.Scrollbar(
            tab.frame,
            orient="vertical",
            command=tab.text.yview,
            width=13,
            bd=0,
            relief="flat",
            highlightthickness=0,
            elementborderwidth=0,
        )
        tab.hbar_holder = tk.Frame(tab.frame, bg=t["editor_bg"])
        tab.hbar = tk.Scrollbar(
            tab.hbar_holder,
            orient="horizontal",
            command=tab.text.xview,
            width=13,
            bd=0,
            relief="flat",
            highlightthickness=0,
            elementborderwidth=0,
        )
        tab.hbar.pack(fill="x")
        tab.text.configure(
            yscrollcommand=lambda first, last, tb=tab: self._on_yscroll_tab(tb, first, last),
            xscrollcommand=tab.hbar.set,
        )
        if self.show_line_numbers:
            tab.gutter.pack(side="left", fill="y")
        tab.vbar.pack(side="right", fill="y")
        tab.hbar_holder.pack(side="bottom", fill="x")
        tab.text.pack(side="left", fill="both", expand=True)
        tab.text.tag_configure("curline")
        tab.text.tag_lower("curline")

        tab.text.bind("<<Modified>>", lambda _e, tb=tab: self._on_modified_tab(tb))
        tab.text.bind("<KeyRelease>", lambda _e, tb=tab: self._on_cursor_move_tab(tb))
        tab.text.bind("<ButtonRelease-1>", lambda _e, tb=tab: self._on_cursor_move_tab(tb))
        tab.text.bind(
            "<Configure>",
            lambda _e, tb=tab: self._schedule_gutter() if tb is self.active_tab else None,
        )
        tab.text.bind("<Control-MouseWheel>", self._on_ctrl_wheel)
        tab.text.bind("<Control-Button-4>", lambda _e: self._wheel_zoom(1))
        tab.text.bind("<Control-Button-5>", lambda _e: self._wheel_zoom(-1))
        tab.gutter.bind("<Button-1>", lambda e, tb=tab: self._on_gutter_click_tab(tb, e))

        # 顶部的选项卡标签
        tab.wrap = tk.Frame(self.tabbar, bg=t["tabbar_bg"])
        tab.wrap.pack(side="left", padx=(0, 2), pady=(5, 0))
        tab.tab_frame = tk.Frame(tab.wrap, bg=t["tab_bg"])
        tab.tab_frame.pack(fill="both")
        tab.strip = tk.Frame(tab.tab_frame, height=2, bg=t["tabbar_bg"])
        tab.strip.pack(side="top", fill="x")
        tab.row = tk.Frame(tab.tab_frame, bg=t["tab_bg"])
        tab.row.pack(side="top", fill="x")
        tab.lbl = tk.Label(
            tab.row,
            text=self._tab_label(tab),
            bg=t["tab_bg"],
            fg=t["tab_fg"],
            font=self.ui_font,
            padx=8,
            pady=5,
            cursor="hand2",
        )
        tab.lbl.pack(side="left")
        tab.close = tk.Label(
            tab.row,
            text="×",
            bg=t["tab_bg"],
            fg=t["tab_close_fg"],
            font=self.ui_font,
            padx=6,
            pady=5,
            cursor="hand2",
        )
        tab.close.pack(side="left")
        for w in (tab.wrap, tab.tab_frame, tab.strip, tab.row, tab.lbl):
            w.bind("<Button-1>", lambda _e, tb=tab: self._on_tab_click(tb))
            w.bind("<Button-2>", lambda _e, tb=tab: self._close_tab_click(tb))
            w.bind("<Enter>", lambda _e, tb=tab: self._set_tab_hover(tb, True))
            w.bind("<Leave>", lambda _e, tb=tab: self._set_tab_hover(tb, self._pointer_in(tb.wrap)))
        tab.close.bind("<Button-1>", lambda _e, tb=tab: self._close_tab_click(tb))
        tab.close.bind("<Enter>", lambda _e, tb=tab: self._set_close_hover(tb, True))
        tab.close.bind("<Leave>", lambda _e, tb=tab: self._set_close_hover(tb, self._pointer_in(tb.close)))

        self.tabs.append(tab)
        if activate:
            self._active = len(self.tabs) - 1
            self._show_active()
            self._style_all_tabs()
            self._refresh_tab_header(tab)
            self._redraw_gutter()
            self._update_title()
            self._update_status()
        else:
            self._style_tab(tab)
        return tab

    def _pointer_in(self, widget) -> bool:
        try:
            w = self.root.winfo_containing(self.root.winfo_pointerx(), self.root.winfo_pointery())
        except Exception:
            return False
        while w is not None:
            if w is widget:
                return True
            w = getattr(w, "master", None)
        return False

    def _set_tab_hover(self, tab: Tab, flag: bool) -> None:
        if tab is self.active_tab:
            return
        if tab.hover != flag:
            tab.hover = flag
            self._style_tab(tab)

    def _set_close_hover(self, tab: Tab, flag: bool) -> None:
        if tab.close_hover != flag:
            tab.close_hover = flag
            self._style_tab(tab)

    def _style_tab(self, tab: Tab) -> None:
        t = self.theme
        active = tab is self.active_tab
        if active:
            bg, fg, strip = t["tab_active_bg"], t["tab_active_fg"], t["tab_accent"]
        elif tab.hover:
            bg, fg, strip = t["tab_hover_bg"], t["tab_fg"], t["tabbar_bg"]
        else:
            bg, fg, strip = t["tab_bg"], t["tab_fg"], t["tabbar_bg"]
        tab.wrap.configure(bg=t["tabbar_bg"])
        tab.tab_frame.configure(bg=bg)
        tab.row.configure(bg=bg)
        tab.strip.configure(bg=strip)
        tab.lbl.configure(bg=bg, fg=fg)
        if tab.close_hover:
            cbg, cfg = t["tab_close_hover_bg"], t["tab_close_hover_fg"]
        else:
            cbg, cfg = bg, t["tab_close_fg"]
        tab.close.configure(bg=cbg, fg=cfg)

    def _style_all_tabs(self) -> None:
        for tab in self.tabs:
            self._style_tab(tab)

    def _refresh_tab_header(self, tab: Tab) -> None:
        try:
            if tab.lbl.winfo_exists():
                tab.lbl.configure(text=self._tab_label(tab))
        except (AttributeError, tk.TclError):
            pass

    def _on_tab_click(self, tab: Tab) -> str:
        try:
            self.activate_tab(self.tabs.index(tab))
        except ValueError:
            pass
        return "break"

    def _close_tab_click(self, tab: Tab) -> str:
        try:
            self.close_tab(self.tabs.index(tab))
        except ValueError:
            pass
        return "break"

    def _show_active(self) -> None:
        for tab in self.tabs:
            tab.frame.pack_forget()
        tab = self.active_tab
        if tab is not None:
            tab.frame.pack(fill="both", expand=True)
            tab.text.focus_set()

    def activate_tab(self, index: int) -> None:
        if not (0 <= index < len(self.tabs)):
            return
        if index == self._active:
            tab = self.active_tab
            if tab is not None:
                tab.text.focus_set()
                self._update_title()
            return
        self._active = index
        self._show_active()
        self._style_all_tabs()
        tab = self.active_tab
        if tab is None:
            return
        self._on_cursor_move_tab(tab)
        self._redraw_gutter()
        self._update_title()

    def cycle_tab(self, delta: int) -> None:
        if len(self.tabs) < 2:
            return
        self.activate_tab((self._active + delta) % len(self.tabs))

    def close_current_tab(self) -> None:
        self.close_tab(self._active)

    def close_tab(self, index: int | None = None) -> None:
        if not self.tabs:
            return
        if index is None:
            index = self._active
        if not (0 <= index < len(self.tabs)):
            return
        tab = self.tabs[index]
        if tab.dirty:
            self.activate_tab(index)
            if not self.confirm_discard():
                return
        if len(self.tabs) == 1:
            if tab.path is None and not tab.dirty and tab.text.get("1.0", "end-1c") == "":
                return
            self.tabs.remove(tab)
            self._active = -1
            tab.frame.destroy()
            tab.wrap.destroy()
            self._new_tab(activate=True)
            return
        self.tabs.pop(index)
        tab.frame.destroy()
        tab.wrap.destroy()
        if index < self._active:
            self._active -= 1
        elif index == self._active:
            if self._active >= len(self.tabs):
                self._active = len(self.tabs) - 1
        self._show_active()
        self._style_all_tabs()
        tab_now = self.active_tab
        if tab_now is not None:
            self._on_cursor_move_tab(tab_now)
            self._redraw_gutter()
        self._update_title()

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
            ("<Control-w>", self.close_current_tab),
            ("<Control-Tab>", lambda: self.cycle_tab(1)),
            ("<Control-Shift-Tab>", lambda: self.cycle_tab(-1)),
            ("<Control-Next>", lambda: self.cycle_tab(1)),
            ("<Control-Prior>", lambda: self.cycle_tab(-1)),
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
        self.tabbar.configure(bg=t["tabbar_bg"])
        self.editor_frame.configure(bg=t["editor_bg"])
        for tab in self.tabs:
            tab.frame.configure(bg=t["editor_bg"])
            tab.hbar_holder.configure(bg=t["editor_bg"])
            tab.text.configure(
                bg=t["editor_bg"],
                fg=t["editor_fg"],
                insertbackground=t["caret"],
                selectbackground=t["select_bg"],
                selectforeground=t["select_fg"],
                inactiveselectbackground=t["select_bg"],
            )
            tab.text.tag_configure("curline", background=t["curline_bg"])
            tab.text.tag_lower("curline")
            tab.gutter.configure(bg=t["gutter_bg"])
            for bar in (tab.vbar, tab.hbar):
                bar.configure(
                    bg=t["scroll_bg"],
                    troughcolor=t["root_bg"],
                    activebackground=t["scroll_active"],
                    highlightbackground=t["root_bg"],
                    highlightcolor=t["root_bg"],
                )
        self._style_all_tabs()
        self.status.configure(bg=t["status_bg"])
        for lbl in (self.lbl_pos, self.lbl_chars, self.lbl_enc, self.lbl_eol, self.lbl_zoom):
            lbl.configure(bg=t["status_bg"], fg=t["status_fg"])
        if self._find_dialog is not None and self._find_dialog.winfo_exists():
            self._find_dialog.apply_theme(t)
        self._schedule_gutter()

    # ------------------------------------------------------------------ 视图
    def _on_yscroll_tab(self, tab: Tab, first, last) -> None:
        tab.vbar.set(first, last)
        if tab is self.active_tab:
            self._schedule_gutter()

    def _on_yscroll(self, first, last) -> None:
        tab = self.active_tab
        if tab is not None:
            self._on_yscroll_tab(tab, first, last)

    def _on_cursor_move_tab(self, tab: Tab) -> None:
        if tab is None:
            return
        txt = tab.text
        txt.tag_remove("curline", "1.0", "end")
        if tab is self.active_tab:
            txt.tag_add("curline", "insert linestart", "insert lineend +1c")
            self._update_status()
            self._schedule_gutter()

    def _on_cursor_move(self, _event=None) -> None:
        self._on_cursor_move_tab(self.active_tab)

    def _update_status(self) -> None:
        tab = self.active_tab
        if tab is None:
            return
        txt = tab.text
        line, col = txt.index("insert").split(".")
        self.lbl_pos.configure(text=f"行 {line}，列 {int(col) + 1}")
        try:
            res = txt.count("1.0", "end-1c", "chars")
            count = res[0] if isinstance(res, (tuple, list)) else res
            count = int(count or 0)
        except Exception:
            count = len(txt.get("1.0", "end-1c"))
        self.lbl_chars.configure(text=f"字符 {count}")
        self.lbl_enc.configure(text=textio.label_for(tab.encoding))
        self.lbl_eol.configure(text=textio.eol_label(tab.eol))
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
        tab = self.active_tab
        if tab is None:
            return
        g, txt, t = tab.gutter, tab.text, self.theme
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

    def _on_gutter_click_tab(self, tab: Tab, event) -> str:
        txt = tab.text
        idx = txt.index(f"@0,{event.y}")
        txt.mark_set("insert", idx)
        txt.see(idx)
        txt.focus_set()
        self._on_cursor_move_tab(tab)
        return "break"

    def _on_gutter_click(self, event) -> str:
        tab = self.active_tab
        if tab is not None:
            return self._on_gutter_click_tab(tab, event)
        return "break"

    def _on_modified_tab(self, tab: Tab) -> None:
        try:
            state = bool(tab.text.edit_modified())
        except tk.TclError:
            return
        if state != tab.dirty:
            tab.dirty = state
            self._refresh_tab_header(tab)
            if tab is self.active_tab:
                self._update_title()
        if tab is self.active_tab:
            self._schedule_gutter()

    def _on_modified(self, _event=None) -> None:
        tab = self.active_tab
        if tab is not None:
            self._on_modified_tab(tab)

    def _update_title(self) -> None:
        tab = self.active_tab
        if tab is None:
            self.root.title(APP_NAME)
            return
        name = self._tab_name(tab)
        self.root.title(f"{'● ' if tab.dirty else ''}{name} — {APP_NAME}")

    # ------------------------------------------------------------------ 文件
    def _index_of(self, tab: Tab) -> int:
        try:
            return self.tabs.index(tab)
        except ValueError:
            return -1

    def _find_tab_by_path(self, path: Path) -> Tab | None:
        try:
            target = os.path.normcase(os.path.abspath(str(path)))
        except Exception:
            target = str(path)
        for tab in self.tabs:
            if tab.path is None:
                continue
            try:
                cur = os.path.normcase(os.path.abspath(str(tab.path)))
            except Exception:
                cur = str(tab.path)
            if cur == target:
                return tab
        return None

    def _active_is_pristine_blank(self) -> bool:
        tab = self.active_tab
        return (
            tab is not None
            and tab.path is None
            and not tab.dirty
            and tab.text.get("1.0", "end-1c") == ""
        )

    def _set_tab_content(
        self, tab: Tab, text: str, path=None, encoding: str = "utf-8", eol: str = "\n"
    ) -> None:
        txt = tab.text
        txt.delete("1.0", "end")
        if text:
            txt.insert("1.0", text)
        txt.edit_reset()
        txt.edit_modified(False)
        try:
            txt.tag_remove("sel", "1.0", "end")
        except tk.TclError:
            pass
        txt.tag_remove("curline", "1.0", "end")
        txt.mark_set("insert", "1.0")
        txt.see("1.0")
        tab.vbar.set(0.0, 1.0)
        tab.hbar.set(0.0, 1.0)
        tab.path = Path(path) if path else None
        tab.encoding = encoding
        tab.eol = eol
        tab.dirty = False
        if tab.path is None and not tab.title:
            tab.title = "未命名"
        self._last_term = ""
        self._refresh_tab_header(tab)
        if tab is self.active_tab:
            self._update_title()
            self._update_status()
            self._on_cursor_move_tab(tab)

    def _set_content(self, text: str, path=None, encoding: str = "utf-8", eol: str = "\n") -> None:
        tab = self.active_tab
        if tab is None:
            tab = self._new_tab(activate=True)
        if path is None:
            tab.title = "未命名"
        self._set_tab_content(tab, text, path, encoding, eol)
        self._refresh_tab_header(tab)
        self._update_title()

    def new_file(self) -> None:
        self._new_tab(activate=True)
        self.text.focus_set()

    def open_dialog(self) -> None:
        paths = filedialog.askopenfilenames(
            parent=self.root,
            title="打开文本文件",
            initialdir=self._last_dir,
            filetypes=FILE_TYPES,
        )
        if not paths:
            return
        if isinstance(paths, str):
            paths = [paths]
        self.open_paths(list(paths))

    def open_paths(self, paths) -> None:
        first_tab: Tab | None = None
        for path in paths:
            if self.load_path(path) and first_tab is None:
                first_tab = self.active_tab
        if first_tab is not None:
            idx = self._index_of(first_tab)
            if idx >= 0:
                self.activate_tab(idx)

    def load_path(self, path, new_tab: bool = True) -> bool:
        p = Path(path)
        existing = self._find_tab_by_path(p)
        if existing is not None:
            idx = self._index_of(existing)
            if idx >= 0:
                self.activate_tab(idx)
            return True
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
        if new_tab:
            if self._active_is_pristine_blank():
                tab = self.active_tab
            else:
                tab = self._new_tab(activate=True)
        else:
            tab = self.active_tab
            if tab is None:
                tab = self._new_tab(activate=True)
        self._set_tab_content(tab, text, p, enc, eol)
        if tab is not self.active_tab:
            idx = self._index_of(tab)
            if idx >= 0:
                self.activate_tab(idx)
        self._last_dir = str(p.parent)
        self._remember(p)
        return True

    def save(self) -> bool:
        tab = self.active_tab
        if tab is None:
            return False
        if tab.path is None:
            return self.save_as()
        return self._write_tab(tab, tab.path, tab.encoding, tab.eol)

    def save_as(self) -> bool:
        tab = self.active_tab
        if tab is None:
            return False
        if tab.path is not None:
            initial_name = tab.path.name
            initial_dir = str(tab.path.parent)
        else:
            initial_name = f"{tab.title}.txt" if tab.title else "未命名.txt"
            initial_dir = self._last_dir
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="另存为",
            initialdir=initial_dir,
            initialfile=initial_name,
            defaultextension="",
            filetypes=FILE_TYPES,
        )
        if not path:
            return False
        options = ask_save_options(self.root, self.theme, tab.encoding, tab.eol, self.ui_font)
        if options is None:
            return False
        enc, eol = options
        target = Path(path)
        ok = self._write_tab(tab, target, enc, eol)
        if ok:
            tab.path = target
            tab.encoding = enc
            tab.eol = eol
            self._last_dir = str(target.parent)
            self._refresh_tab_header(tab)
            if tab is self.active_tab:
                self._update_title()
                self._update_status()
            self._remember(target)
        return ok

    def _write_tab(self, tab: Tab, path: Path, enc: str, eol: str) -> bool:
        try:
            textio.write_text(path, tab.text.get("1.0", "end-1c"), enc, eol)
        except OSError as exc:
            messagebox.showerror(APP_NAME, f"保存失败：\n{path}\n\n{exc}", parent=self.root)
            return False
        tab.text.edit_modified(False)
        tab.dirty = False
        self._refresh_tab_header(tab)
        if tab is self.active_tab:
            self._update_title()
            self._update_status()
        return True

    def _write(self, path: Path, enc: str, eol: str) -> bool:
        tab = self.active_tab
        if tab is None:
            return False
        return self._write_tab(tab, Path(path), enc, eol)

    def confirm_discard(self) -> bool:
        tab = self.active_tab
        if tab is None or not tab.dirty:
            return True
        name = self._tab_name(tab)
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
        for tab in self.tabs:
            tab.text.configure(wrap="word" if self.wrap else "none")
        self._schedule_gutter()

    def toggle_line_numbers(self) -> None:
        self.show_line_numbers = not self.show_line_numbers
        self.var_ln.set(self.show_line_numbers)
        for tab in self.tabs:
            if self.show_line_numbers:
                if not tab.gutter.winfo_manager():
                    tab.gutter.pack(side="left", fill="y", before=tab.text)
            else:
                tab.gutter.pack_forget()
        if self.show_line_numbers:
            self._redraw_gutter()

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
        for tab in list(self.tabs):
            if not tab.dirty:
                continue
            idx = self._index_of(tab)
            if idx < 0:
                continue
            self.activate_tab(idx)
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

    initial: list[str] = []
    for arg in args:
        candidate = Path(arg).expanduser()
        if candidate.is_file():
            initial.append(str(candidate))

    EditorApp(root, initial or None)
    root.mainloop()
