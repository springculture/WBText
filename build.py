"""打包 WBText.exe（单文件、无控制台）。

用法：
    python build.py
产物：
    dist/WBText.exe
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ICON = ROOT / "WBText" / "wbtext.ico"


def main() -> int:
    if not ICON.is_file():
        subprocess.run([sys.executable, str(ROOT / "tools" / "make_icon.py")], check=True)

    args = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        "WBText",
        "--icon",
        str(ICON),
        "--add-data",
        f"{ICON};.",
        "--version-file",
        str(ROOT / "version_info.txt"),
        "--distpath",
        str(ROOT / "dist"),
        "--workpath",
        str(ROOT / "build"),
        "--specpath",
        str(ROOT / "build"),
        str(ROOT / "main.py"),
    ]
    print("执行：", " ".join(args))
    result = subprocess.run(args, cwd=str(ROOT))
    if result.returncode != 0:
        return result.returncode

    # 把使用说明和示例一起放到 dist 里
    for extra in ("README.md", "tools/示例文本.txt"):
        src = ROOT / extra
        if src.is_file():
            shutil.copy2(src, ROOT / "dist" / src.name)

    exe = ROOT / "dist" / "WBText.exe"
    size = exe.stat().st_size / 1024 / 1024 if exe.is_file() else 0
    print(f"\n完成：{exe}（{size:.1f} MB）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
