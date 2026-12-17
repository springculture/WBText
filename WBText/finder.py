"""非模态的“查找与替换”窗口。"""

from __future__ import annotations

import tkinter as tk


class FindDialog(tk.Toplevel):
    def __init__(self, app, mode: str = "find"):
        super().__init__(app.root)
        self.app = app
        t = app.theme

        self.title("查找与替换")
        self.transient(app.root)
        self.resizable(False, False)
        self.configure(bg=t["dialog_bg"])

        self._body = tk.Frame(self, bg=t["dialog_bg"], padx=18, pady=16)
        self._body.pack(fill="both", expand=True)
        body = self._body

        self.var_term = tk.StringVar()
        self.var_repl = tk.StringVar()
        self.var_case = tk.BooleanVar(value=False)

        self.lbl_term = tk.Label(
            body, text="查找内容", bg=t["dialog_bg"], fg=t["entry_fg"], font=app.ui_font
        )
        self.lbl_term.grid(row=0, column=0, sticky="w", pady=(0, 4))

        self.entry_term = self._entry(body, self.var_term)
        self.entry_term.grid(row=1, column=0, columnspan=3, sticky="ew", pady=(0, 10))

        self.lbl_repl = tk.Label(
            body, text="替换为", bg=t["dialog_bg"], fg=t["entry_fg"], font=app.ui_font
        )
        self.lbl_repl.grid(row=2, column=0, sticky="w", pady=(0, 4))

        self.entry_repl = self._entry(body, self.var_repl)
        self.entry_repl.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(0, 10))

        self.chk_case = tk.Checkbutton(
            body,
            text="区分大小写",
            variable=self.var_case,
            bg=t["dialog_bg"],
            fg=t["entry_fg"],
            activebackground=t["dialog_bg"],
            activeforeground=t["entry_fg"],
            selectcolor=t["entry_bg"],
            highlightthickness=0,
            bd=0,
            font=app.ui_font,
            cursor="hand2",
        )
        self.chk_case.grid(row=4, column=0, columnspan=3, sticky="w", pady=(0, 12))

        self.bar = tk.Frame(body, bg=t["dialog_bg"])
        self.bar.grid(row=5, column=0, columnspan=3, sticky="ew")
        self.btn_find = self._button(self.bar, "查找下一个", self.do_find, primary=True)
        self.btn_find.pack(side="left")
        self.btn_replace = self._button(self.bar, "替换", self.do_replace)
        self.btn_replace.pack(side="left", padx=(8, 0))
        self.btn_all = self._button(self.bar, "全部替换", self.do_replace_all)
        self.btn_all.pack(side="left", padx=(8, 0))
        self.btn_close = self._button(self.bar, "关闭", self.close)
        self.btn_close.pack(side="right")

        self.msg = tk.Label(
            body, text="", bg=t["dialog_bg"], fg=t["status_fg"], font=app.ui_font, anchor="w"
        )
        self.msg.grid(row=6, column=0, columnspan=3, sticky="ew", pady=(10, 0))

        # 预填：若编辑区里有单行选中内容，直接带过来
        try:
            selected = app.text.get("sel.first", "sel.last")
            if selected and "\n" not in selected:
                self.var_term.set(selected)
                app.text.tag_remove("sel", "1.0", "end")
        except tk.TclError:
            pass

        self.bind("<Return>", self._on_return)
        self.bind("<Escape>", lambda _e: self.close())
        self.protocol("WM_DELETE_WINDOW", self.close)

        self.update_idletasks()
        x = app.root.winfo_rootx() + max(0, app.root.winfo_width() - self.winfo_reqwidth() - 56)
        y = app.root.winfo_rooty() + 76
        self.geometry(f"+{x}+{y}")

        self.entry_term.focus_set()
        self.entry_term.select_range(0, "end")
        if mode == "replace":
            self.entry_repl.focus_set()
            self.entry_repl.select_range(0, "end")

    # ---- 控件构造 ---------------------------------------------------------
    def _entry(self, parent, variable) -> tk.Entry:
        t = self.app.theme
        return tk.Entry(
            parent,
            textvariable=variable,
            width=34,
            bg=t["entry_bg"],
            fg=t["entry_fg"],
            insertbackground=t["editor_fg"],
            relief="flat",
            highlightthickness=1,
            highlightbackground=t["border"],
            highlightcolor=t["accent"],
            font=self.app.ui_font,
        )

    def _button(self, parent, text, command, primary=False):
        t = self.app.theme
        bg = t["accent"] if primary else t["btn_active"]
        fg = "#FFFFFF" if primary else t["btn_fg"]
        return tk.Button(
            parent,
            text=text,
            command=command,
            relief="flat",
            bd=0,
            padx=12,
            pady=5,
            cursor="hand2",
            bg=bg,
            fg=fg,
            activebackground=t["accent"] if primary else t["border"],
            activeforeground=fg,
            font=self.app.ui_font,
            takefocus=0,
        )

    # ---- 行为 -------------------------------------------------------------
    def _on_return(self, _event):
        if self.focus_get() is self.entry_repl:
            self.do_replace()
        else:
            self.do_find()
        return "break"

    def do_find(self) -> None:
        term = self.var_term.get()
        if not term:
            self.msg.configure(text="请先输入要查找的内容")
            self.entry_term.focus_set()
            return
        found = self.app.find_next(term, self.var_case.get())
        self.msg.configure(text="" if found else f"找不到“{term}”")

    def do_replace(self) -> None:
        term = self.var_term.get()
        if not term:
            self.msg.configure(text="请先输入要查找的内容")
            return
        self.app.replace_one(term, self.var_repl.get(), self.var_case.get())
        self.msg.configure(text="")

    def do_replace_all(self) -> None:
        term = self.var_term.get()
        if not term:
            self.msg.configure(text="请先输入要查找的内容")
            return
        count = self.app.replace_all(term, self.var_repl.get(), self.var_case.get())
        self.msg.configure(text=f"已替换 {count} 处" if count else f"找不到“{term}”")

    # ---- 主题刷新 ---------------------------------------------------------
    def apply_theme(self, t) -> None:
        self.configure(bg=t["dialog_bg"])
        for w in (self._body, self.bar, self.lbl_term, self.lbl_repl):
            w.configure(bg=t["dialog_bg"])
        self.lbl_term.configure(fg=t["entry_fg"])
        self.lbl_repl.configure(fg=t["entry_fg"])
        for entry in (self.entry_term, self.entry_repl):
            entry.configure(
                bg=t["entry_bg"],
                fg=t["entry_fg"],
                insertbackground=t["editor_fg"],
                highlightbackground=t["border"],
                highlightcolor=t["accent"],
            )
        self.chk_case.configure(
            bg=t["dialog_bg"],
            fg=t["entry_fg"],
            activebackground=t["dialog_bg"],
            activeforeground=t["entry_fg"],
            selectcolor=t["entry_bg"],
        )
        self.msg.configure(bg=t["dialog_bg"], fg=t["status_fg"])
        self.btn_find.configure(
            bg=t["accent"],
            fg="#FFFFFF",
            activebackground=t["accent"],
            activeforeground="#FFFFFF",
        )
        for btn in (self.btn_replace, self.btn_all, self.btn_close):
            btn.configure(
                bg=t["btn_active"],
                fg=t["btn_fg"],
                activebackground=t["border"],
                activeforeground=t["btn_fg"],
            )

    def close(self) -> None:
        self.app._find_dialog = None
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()
        self.app.text.focus_set()
