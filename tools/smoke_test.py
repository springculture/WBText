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

    app.dirty = False
    app._save_settings()
    app.on_close()
    print("[ok] 退出并保存设置")
    print("ALL PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
