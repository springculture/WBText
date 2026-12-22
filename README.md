# WBText

一个名字起得比较随意、用起来还算省心的 Windows 文本编辑器。体积小、单文件、无需安装。

## 直接使用

- 双击 `dist/WBText.exe` 即可运行；也可以把文本文件拖到它的图标上（或在"打开方式"里选它）直接打开，一次拖多个文件会各自占一个选项卡。
- 多选项卡：同时打开多个文件，顶部标签显示文件名与未保存标记，点击标签或按 `Ctrl+Tab` 切换，可单独保存或关闭（`Ctrl+W`、标签上的 `×`，或鼠标中键）。
- 常用功能：新建 / 打开 / 保存 / 另存为、撤销 / 重做、查找与替换、自动换行、行号显示、深色模式、字号缩放。
- 支持自动识别 UTF-8、UTF-8（带 BOM）、GBK / GB18030、UTF-16 LE / BE，并保留原文件的换行符（LF / CRLF）。
- 另存为时可以重新指定编码与换行符，带 BOM 的文件不会重复写入 BOM。
- 界面偏好（主题、字号、换行、行号、窗口位置、最近打开记录）保存在 `%APPDATA%\WBText\settings.json`。

## 快捷键

| 操作 | 快捷键 |
| --- | --- |
| 新建选项卡 | Ctrl+N |
| 打开（可多选） | Ctrl+O |
| 保存当前选项卡 | Ctrl+S |
| 另存为 | Ctrl+Shift+S |
| 关闭当前选项卡 | Ctrl+W |
| 下一个 / 上一个选项卡 | Ctrl+Tab / Ctrl+Shift+Tab（或 Ctrl+PgDn / Ctrl+PgUp） |
| 撤销 / 重做 | Ctrl+Z / Ctrl+Y |
| 查找 / 替换 | Ctrl+F / Ctrl+H |
| 查找下一个 | F3 |
| 全选 | Ctrl+A |
| 放大 / 缩小 / 还原字号 | Ctrl+= / Ctrl+- / Ctrl+0，或 Ctrl+滚轮 |
| 切换自动换行 / 行号 / 主题 | 工具栏对应按钮或"视图"菜单 |

## 目录结构

```
WBText/
├─ main.py                    # 直接运行的入口：python main.py [文件]
├─ build.py                   # 打包脚本，产出 dist/WBText.exe
├─ version_info.txt           # exe 的版本信息
├─ WBText/                    # 主包（名字在这里）
│  ├─ __init__.py             # 应用名与版本号
│  ├─ __main__.py             # 支持 python -m WBText
│  ├─ app.py                  # 主窗口：菜单、工具栏、多选项卡、编辑区、状态栏
│  ├─ finder.py               # 查找与替换窗口
│  ├─ dialogs.py              # 另存为选项、关于窗口
│  ├─ textio.py               # 编码与换行符探测、读写
│  ├─ settings.py             # 配置读写
│  ├─ theme.py                # 浅色 / 深色配色
│  └─ wbtext.ico             # 图标
├─ tools/
│  ├─ make_icon.py            # 用 Pillow 重新生成图标
│  ├─ smoke_test.py           # 无界面冒烟测试：编码、查找替换、主题、保存
│  └─ 示例文本.txt            # 演示用文本
└─ dist/
   └─ WBText.exe             # 打包产物
```

## 从源码运行与重新打包

```bat
python main.py
python tools\smoke_test.py
python build.py
```

需要 Python 3.10+（含 tkinter）。打包需要 `pyinstaller`，重新生成图标需要 `pillow`。

## 已知边界

- 打开超大文件（几十 MB 以上）时状态栏字符统计会略微变慢。
- 若文件本身不是纯文本，会先弹窗确认再尝试打开。
- 没有做"文件被其他程序修改"的外部变更检测，保存时会直接覆盖。
