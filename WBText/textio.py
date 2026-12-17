"""文本编码与换行符的探测、读取与写入。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Encoding:
    key: str
    label: str
    codec: str
    bom: bytes = b""


ENCODINGS: tuple[Encoding, ...] = (
    Encoding("utf-8", "UTF-8", "utf-8"),
    Encoding("utf-8-sig", "UTF-8 (带 BOM)", "utf-8", b"\xef\xbb\xbf"),
    Encoding("gb18030", "GBK / GB18030", "gb18030"),
    Encoding("utf-16-le", "UTF-16 LE", "utf-16-le", b"\xff\xfe"),
    Encoding("utf-16-be", "UTF-16 BE", "utf-16-be", b"\xfe\xff"),
    Encoding("latin-1", "Latin-1", "latin-1"),
)

_BY_KEY = {e.key: e for e in ENCODINGS}
_BY_LABEL = {e.label: e for e in ENCODINGS}


def get(key: str) -> Encoding:
    return _BY_KEY.get(key, ENCODINGS[0])


def by_label(label: str) -> Encoding:
    return _BY_LABEL.get(label, ENCODINGS[0])


def label_for(key: str) -> str:
    return get(key).label


def labels() -> list[str]:
    return [e.label for e in ENCODINGS]


def eol_label(eol: str) -> str:
    return "CRLF" if eol == "\r\n" else "LF"


def read_text(path) -> tuple[str, str, str, bool]:
    """读取文件，返回 (统一为 \\n 的文本, 编码 key, 换行符, 是否疑似二进制)。"""
    data = open(path, "rb").read()

    likely_binary = b"\x00" in data[:4096] and not data.startswith((b"\xff\xfe", b"\xfe\xff"))
    text: str | None = None
    key = "utf-8"

    if data.startswith(b"\xef\xbb\xbf"):
        key = "utf-8-sig"
        text = data[3:].decode("utf-8", errors="replace")
    elif data.startswith(b"\xff\xfe"):
        key = "utf-16-le"
        text = data[2:].decode("utf-16-le", errors="replace")
    elif data.startswith(b"\xfe\xff"):
        key = "utf-16-be"
        text = data[2:].decode("utf-16-be", errors="replace")
    else:
        for candidate in ("utf-8", "gb18030"):
            try:
                text = data.decode(candidate)
                key = candidate
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            text = data.decode("latin-1")
            key = "latin-1"

    if text.startswith("\ufeff"):
        text = text[1:]

    eol = "\r\n" if "\r\n" in text else "\n"
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text, key, eol, likely_binary


def encode_text(text: str, key: str, eol: str) -> bytes:
    enc = get(key)
    if eol != "\n":
        text = text.replace("\n", eol)
    return enc.bom + text.encode(enc.codec, errors="replace")


def write_text(path, text: str, key: str, eol: str) -> None:
    with open(path, "wb") as fh:
        fh.write(encode_text(text, key, eol))
