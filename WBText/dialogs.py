"""保存选项对话框与关于窗口。"""

from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from . import APP_NAME, __version__
from . import textio


def _themed_button(parent, text, command, theme, primary=False):
    bg = theme["accent"] if primary else theme["btn_active"]
    fg = "#FFFFFF" if primary else theme["btn_fg"]
    btn = tk.Button(
        parent,
        text=text,
        command=command,
        relief="flat",
        bd=0,
        padx=18,
        pady=6,
        cursor="hand2",
        bg=bg,
        fg=fg,
        activebackground=theme["accent"] if primary else theme["border"],
        activeforeground=fg,
    )
    return btn


class SaveOptionsDialog(tk.Toplevel):
    """询问“另存为”时要使用的编码与换行符。"""

    def __init__(self, parent, theme, enc_key: str, eol: str, ui_font):
        super().__init__(parent)
        self.theme = theme
        self.result: tuple[str, str] | None = None

        self.title("另存为选项")
        self.resizable(False, False)
        self.transient(parent)
        self.configure(bg=theme["dialog_bg"])

        body = tk.Frame(self, bg=theme["dialog_bg"], padx=22, pady=18)
        body.pack(fill="both", expand=True)

        tk.Label(
            body, text="文件编码", bg=theme["dialog_bg"], fg=theme["entry_fg"], font=ui_font
        ).grid(row=0, column=0, sticky="w", pady=(0, 6))

        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "WB.TCombobox",
            fieldbackground=theme["entry_bg"],
            background=theme["btn_active"],
            foreground=theme["entry_fg"],
            arrowcolor=theme["entry_fg"],
            bordercolor=theme["border"],
            lightcolor=theme["border"],
            darkcolor=theme["border"],
            padding=4,
        )
        style.map(
            "WB.TCombobox",
            fieldbackground=[("readonly", theme["entry_bg"])],
            foreground=[("readonly", theme["entry_fg"])],
            selectbackground=[("readonly", theme["entry_bg"])],
            selectforeground=[("readonly", theme["entry_fg"])],
        )
        self.option_add("*TCombobox*Listbox.background", theme["entry_bg"])
        self.option_add("*TCombobox*Listbox.foreground", theme["entry_fg"])
        self.option_add("*TCombobox*Listbox.selectBackground", theme["accent"])
        self.option_add("*TCombobox*Listbox.selectForeground", "#FFFFFF")

        self.var_enc = tk.StringVar(value=textio.label_for(enc_key))
        combo = ttk.Combobox(
            body,
            textvariable=self.var_enc,
            values=textio.labels(),
            state="readonly",
            style="WB.TCombobox",
            width=24,
            font=ui_font,
        )
        combo.grid(row=1, column=0, sticky="ew", pady=(0, 16))

        tk.Label(
            body, text="换行符", bg=theme["dialog_bg"], fg=theme["entry_fg"], font=ui_font
        ).grid(row=2, column=0, sticky="w", pady=(0, 6))

        self.var_eol = tk.StringVar(value=eol)
        eol_row = tk.Frame(body, bg=theme["dialog_bg"])
        eol_row.grid(row=3, column=0, sticky="w")
        for value, label in (("\n", "LF  (\\n)"), ("\r\n", "CRLF  (\\r\\n)")):
            tk.Radiobutton(
                eol_row,
                text=label,
                value=value,
                variable=self.var_eol,
                bg=theme["dialog_bg"],
                fg=theme["entry_fg"],
                activebackground=theme["dialog_bg"],
                activeforeground=theme["entry_fg"],
                selectcolor=theme["entry_bg"],
                highlightthickness=0,
                bd=0,
                font=ui_font,
                cursor="hand2",
            ).pack(side="left", padx=(0, 16))

        buttons = tk.Frame(body, bg=theme["dialog_bg"])
        buttons.grid(row=4, column=0, sticky="e", pady=(22, 0))
        _themed_button(buttons, "取消", self._cancel, theme).pack(side="right", padx=(8, 0))
        _themed_button(buttons, "保存", self._ok, theme, primary=True).pack(side="right")

        self.bind("<Return>", lambda _e: self._ok())
        self.bind("<Escape>", lambda _e: self._cancel())
        self.protocol("WM_DELETE_WINDOW", self._cancel)

        self._center(parent)
        self.grab_set()
        combo.focus_set()

    def _center(self, parent) -> None:
        self.update_idletasks()
        w, h = self.winfo_width(), self.winfo_height()
        x = parent.winfo_rootx() + max(0, (parent.winfo_width() - w) // 2)
        y = parent.winfo_rooty() + max(0, (parent.winfo_height() - h) // 3)
        self.geometry(f"+{x}+{y}")

    def _ok(self) -> None:
        self.result = (textio.by_label(self.var_enc.get()).key, self.var_eol.get())
        self.destroy()

    def _cancel(self) -> None:
        self.result = None
        self.destroy()


def ask_save_options(parent, theme, enc_key: str, eol: str, ui_font) -> tuple[str, str] | None:
    dialog = SaveOptionsDialog(parent, theme, enc_key, eol, ui_font)
    parent.wait_window(dialog)
    return dialog.result


def show_about(parent, theme, ui_font) -> None:
    messagebox.showinfo(
        f"关于 {APP_NAME}",
        f"{APP_NAME}  v{__version__}\n\n"
        "一个能打开、编辑并保存文本文件的小工具。\n"
        "名字起得随意，功能尽量不随意。\n\n"
        "支持 UTF-8 / GBK / UTF-16 自动识别，\n"
        "可切换换行符、自动换行、行号与深色模式。",
        parent=parent,
    )
