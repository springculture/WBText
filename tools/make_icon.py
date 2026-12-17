"""生成应用图标 WBText/wbtext.ico。"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SIZE = 256
OUT = Path(__file__).resolve().parent.parent / "WBText" / "wbtext.ico"


def lerp(a: int, b: int, t: float) -> int:
    return int(round(a + (b - a) * t))


def make_image() -> Image.Image:
    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    grad = Image.new("RGBA", (SIZE, SIZE))
    gd = grad.load()
    top, bottom = (76, 130, 245), (32, 84, 196)
    for y in range(SIZE):
        t = y / (SIZE - 1)
        c = (lerp(top[0], bottom[0], t), lerp(top[1], bottom[1], t), lerp(top[2], bottom[2], t), 255)
        for x in range(SIZE):
            gd[x, y] = c

    mask = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(mask).rounded_rectangle((8, 8, SIZE - 8, SIZE - 8), radius=54, fill=255)
    img.paste(grad, (0, 0), mask)
    d = ImageDraw.Draw(img)

    # 纸张：一块偏白的“文本页”
    d.rounded_rectangle((56, 50, 200, 206), radius=22, fill=(255, 255, 255, 242))

    # 纸上的字母 T（代表 txt 文本）
    font = None
    for name in ("segoeuib.ttf", "arialbd.ttf", "calibrib.ttf"):
        path = Path("C:/Windows/Fonts") / name
        if path.is_file():
            try:
                font = ImageFont.truetype(str(path), 112)
                break
            except OSError:
                continue
    letter_color = (40, 96, 214, 255)
    if font is not None:
        box = d.textbbox((0, 0), "T", font=font)
        w = box[2] - box[0]
        d.text((128 - w / 2 - box[0], 62 - box[1]), "T", font=font, fill=letter_color)
    else:
        d.rectangle((92, 78, 164, 140), fill=letter_color)

    # 光标竖线 + 一条浅色文字线
    d.rounded_rectangle((92, 150, 100, 184), radius=3, fill=(232, 108, 44, 255))
    d.rounded_rectangle((110, 174, 164, 181), radius=3, fill=(178, 190, 212, 255))
    return img


def main() -> None:
    base = make_image()
    sizes = [(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)]
    base.save(OUT, format="ICO", sizes=sizes)
    print("已生成", OUT)


if __name__ == "__main__":
    main()
