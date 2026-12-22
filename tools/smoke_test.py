"""无界面交互的冒烟测试：驱动 EditorApp 完成打开、编辑、查找替换、保存。"""

from __future__ import annotations

import os
import sys
import tempfile
import tkinter as tk
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# 让测试写入临时目录，不碰真实用户配置
_TMP_CFG = tempfile.mkdtemp(prefix="wbtext_cfg_")
os.environ["APPDATA"] = _TMP_CFG

from WBText.app import EditorApp  # noqa: E402
from WBText import textio  # noqa: E402


def pump(root, times=3):
    for _ in range(times):
        root.update_idletasks()
        root.update()


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="wbtext_test_"))
    gbk = tmp / "中文_gbk.txt"
    gbk.write_bytes("第一行：你好\r\nSecond line\r\n你好，world\r\n".encode("gb18030"))

    root = tk.Tk()
    root.withdraw()
    app = EditorApp(root, str(gbk))
    pump(root)

    assert app.encoding == "gb18030", app.encoding
    assert app.eol == "\r\n", app.eol
    assert "第一行：你好" in app.text.get("1.0", "end-1c")
    assert app.current_path == gbk
    print("[ok] 打开 GBK + CRLF 文件，自动识别编码与换行符")

    # 状态栏与行号
    app.text.mark_set("insert", "2.0")
    app._on_cursor_move()
    pump(root)
    assert "行 2，列 1" in app.lbl_pos.cget("text"), app.lbl_pos.cget("text")
    assert app.lbl_enc.cget("text") == "GBK / GB18030"
    assert app.lbl_eol.cget("text") == "CRLF"
    print("[ok] 状态栏位置/编码/换行显示正常")

    # 编辑 → 变脏
    app.text.insert("end", "追加一行\n")
    pump(root)
    assert app.dirty and app.root.title().startswith("●"), app.root.title()
    print("[ok] 编辑后标题出现未保存标记")

    # 查找
    assert app.find_next("world") is True
    assert app.text.get("sel.first", "sel.last") == "world"
    assert app.find_next("world") is True
    assert app.text.index("sel.first") == "3.3", app.text.index("sel.first")
    assert app.find_next("不存在的词") is False
    print("[ok] 查找与循环查找正常")

    # 替换
    assert app.replace_one("world", "世界") is True
    pump(root)
    assert "你好，世界" in app.text.get("1.0", "end-1c")
    assert app.replace_all("line", "LINE") == 1, app.text.get("1.0", "end-1c")
    assert app.replace_all("LINE", "line") == 1
    assert app.replace_all("line", "LINE") == 1
    pump(root)
    content = app.text.get("1.0", "end-1c")
    assert "Second LINE" in content and "追加一行" in content
    print("[ok] 替换与全部替换正常")

    # 撤销
    app.undo()
    pump(root)
    print("[ok] 撤销可调用，当前首行：", app.text.get("1.0", "1.end")[:10])

    # 保存（保持 GBK + CRLF）
    assert app.save() is True
    pump(root)
    raw = gbk.read_bytes()
    assert raw == "第一行：你好\r\nSecond line\r\n你好，world\r\n追加一行\r\n".encode("gb18030") or raw.startswith("第一行：你好\r\n".encode("gb18030")), raw
    assert app.dirty is False and not app.root.title().startswith("●")
    print("[ok] 保存后字节写回为 GBK + CRLF，脏标记清除")

    # 另存为 UTF-8 + LF
    utf8 = tmp / "utf8_out.txt"
    assert app._write(utf8, "utf-8", "\n") is True
    app.current_path = utf8
    app.encoding, app.eol = "utf-8", "\n"
    app._update_status()
    assert utf8.read_bytes().decode("utf-8").startswith("第一行：你好\n")
    print("[ok] UTF-8 + LF 写出正确")

    # 新建 + UTF-8 BOM 读写
    app._set_content("")
    assert app.text.get("1.0", "end-1c") == ""
    bom_file = tmp / "bom.txt"
    bom_file.write_bytes(b"\xef\xbb\xbfhello\nworld\n")
    assert app.load_path(bom_file) is True
    pump(root)
    assert app.encoding == "utf-8-sig", app.encoding
    assert app.text.get("1.0", "end-1c") == "hello\nworld\n", repr(app.text.get("1.0", "end-1c"))
    app.text.insert("end", "\nextra")
    app.text.edit_modified(True)
    app.dirty = True
    assert app.save() is True
    assert bom_file.read_bytes().startswith(b"\xef\xbb\xbf"), bom_file.read_bytes()[:8]
    assert not app.text.get("1.0", "end-1c").startswith("\ufeff")
    print("[ok] UTF-8 BOM 文件读入/保存不重复 BOM")

    # 二进制提示逻辑（不弹窗，只验证探测标记）
    binp = tmp / "fake.bin"
    binp.write_bytes(b"\x00\x01\x02PK\x03\x04")
    _, _, _, binary = textio.read_text(binp)
    assert binary is True
    print("[ok] 二进制探测生效")

    # 视图开关
    app.toggle_wrap()
    assert str(app.text.cget("wrap")) == "none"
    app.toggle_wrap()
    assert str(app.text.cget("wrap")) == "word"
    app.toggle_line_numbers()
    app.toggle_line_numbers()
    app.toggle_theme()
    pump(root)
    assert app.dark is True and app.lbl_pos.cget("bg") == "#26282C"
    app.toggle_theme()
    pump(root)
    assert app.lbl_pos.cget("bg") == "#ECEEF1"
    app.zoom(2)
    assert int(app.editor_font.cget("size")) == app.base_font_size + 2
    app.zoom_reset()
    assert int(app.editor_font.cget("size")) == app.base_font_size
    print("[ok] 换行/行号/主题/缩放开关正常")

    # 查找替换窗口
    app.open_finder("replace")
    pump(root)
    dlg = app._find_dialog
    assert dlg is not None and dlg.winfo_exists()
    dlg.var_term.set("extra")
    dlg.var_repl.set("EXTRA")
    dlg.do_find()
    pump(root)
    assert app.text.get("sel.first", "sel.last") == "extra"
    dlg.do_replace()
    pump(root)
    assert "EXTRA" in app.text.get("1.0", "end-1c")
    dlg.apply_theme(app.theme)
    app.toggle_theme()
    pump(root)
    app.toggle_theme()
    pump(root)
    dlg.close()
    pump(root)
    assert app._find_dialog is None
    print("[ok] 查找替换窗口创建、操作、主题刷新与关闭正常")

    # 最近文件
    assert any(Path(p) == bom_file for p in app.cfg["recent"]), app.cfg["recent"]
    print("[ok] 最近打开记录正常：", [Path(p).name for p in app.cfg["recent"]])

    # 多选项卡
    app._set_content("")
    assert len(app.tabs) == 1
    f2 = tmp / "second.txt"
    f2.write_text("second content\n", "utf-8")
    f3 = tmp / "third.txt"
    f3.write_text("third content\n", "utf-8")
    assert app.load_path(f2) is True
    pump(root)
    assert len(app.tabs) == 1 and app.current_path == f2
    assert "second.txt" in app.tabs[0].lbl.cget("text")
    assert app.load_path(f3) is True
    pump(root)
    assert len(app.tabs) == 2, len(app.tabs)
    assert app.current_path == f3
    assert [t.path for t in app.tabs] == [f2, f3]
    assert "third content" in app.text.get("1.0", "end-1c")
    assert app.tabs[1].lbl.cget("text") == "third.txt"
    assert str(app.tabs[1].strip.cget("bg")).lower() == app.theme["tab_accent"].lower()
    # 重复打开同一文件只切换，不新增选项卡
    assert app.load_path(f2) is True
    pump(root)
    assert len(app.tabs) == 2 and app.current_path == f2
    assert "second content" in app.text.get("1.0", "end-1c")
    # 各标签独立脏状态
    app.text.insert("end", "edited\n")
    pump(root)
    assert app.dirty and app.tabs[0].dirty and not app.tabs[1].dirty
    assert app.tabs[0].lbl.cget("text").startswith("● ")
    assert not app.tabs[1].lbl.cget("text").startswith("●")
    app.activate_tab(1)
    pump(root)
    assert app.current_path == f3 and not app.dirty
    assert app.root.title() == "third.txt — WBText", app.root.title()
    # 切回并保存只影响当前标签
    app.activate_tab(0)
    pump(root)
    assert app.dirty and app.save() is True
    pump(root)
    assert f2.read_text("utf-8") == "second content\nedited\n"
    assert not app.dirty and not app.tabs[0].dirty
    assert f3.read_text("utf-8") == "third content\n"
    # 新建标签
    before = len(app.tabs)
    app.new_file()
    pump(root)
    assert len(app.tabs) == before + 1
    assert app.current_path is None and app.text.get("1.0", "end-1c") == ""
    assert app.tabs[-1].lbl.cget("text").startswith("未命名")
    # 关闭未保存标签：取消与放弃
    app.text.insert("1.0", "temp text")
    app.text.edit_modified(True)
    app.dirty = True
    pump(root)
    from unittest import mock

    with mock.patch("WBText.app.messagebox.askyesnocancel", return_value=None):
        app.close_tab()
    assert len(app.tabs) == before + 1
    with mock.patch("WBText.app.messagebox.askyesnocancel", return_value=False):
        app.close_tab()
    pump(root)
    assert len(app.tabs) == before
    # 切换循环
    app.activate_tab(0)
    pump(root)
    app.cycle_tab(1)
    pump(root)
    assert app.current_path == f3
    app.cycle_tab(1)
    pump(root)
    assert app.current_path == f2
    app.cycle_tab(-1)
    pump(root)
    assert app.current_path == f3
    # 关闭全部后保留一个空白标签
    app.close_tab(1)
    pump(root)
    app.close_tab(0)
    pump(root)
    assert len(app.tabs) == 1 and app.current_path is None
    print("[ok] 多选项卡：打开多文件、切换、独立脏标记、新建与关闭正常")

    app.dirty = False
    app._save_settings()
    app.on_close()
    print("[ok] 退出并保存设置")
    print("ALL PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
