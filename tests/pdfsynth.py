"""Test içi sentetik PDF. Türkçe metin ToUnicode ile korunur.

Gerçek kişi veya şirket verisi yoktur. Gömülü sistem fontu aranmaz.
"""


def _cmap(chars: set[str]) -> bytes:
    items = sorted(chars, key=ord)
    blocks: list[str] = []
    for start in range(0, len(items), 100):
        chunk = items[start : start + 100]
        lines = [f"<{ord(ch):04X}> <{ord(ch):04X}>" for ch in chunk]
        blocks.append(f"{len(chunk)} beginbfchar\n" + "\n".join(lines) + "\nendbfchar")
    body = (
        "/CIDInit /ProcSet findresource begin\n"
        "12 dict begin\n"
        "begincmap\n"
        "/CIDSystemInfo << /Registry (Adobe) /Ordering (UCS) /Supplement 0 >> def\n"
        "/CMapName /Adobe-Identity-UCS def\n"
        "/CMapType 2 def\n"
        "1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n"
        + "\n".join(blocks)
        + "\nendcmap\nCMapName currentdict /CMap defineresource pop\nend\nend\n"
    )
    return body.encode("ascii")


def build_pdf(pages: list[str]) -> bytes:
    chars: set[str] = set()
    for page in pages:
        chars.update(page)
    if not chars:
        chars.add(" ")
    cmap = _cmap(chars)
    objects: list[bytes] = []

    def add(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    cmap_id = add(b"<< /Length %d >>\nstream\n" % len(cmap) + cmap + b"\nendstream")
    cid = add(
        b"<< /Type /Font /Subtype /CIDFontType2 /BaseFont /Helvetica "
        b"/CIDSystemInfo << /Registry (Adobe) /Ordering (Identity) /Supplement 0 >> /DW 500 >>"
    )
    font = add(
        f"<< /Type /Font /Subtype /Type0 /BaseFont /Helvetica /Encoding /Identity-H "
        f"/DescendantFonts [{cid} 0 R] /ToUnicode {cmap_id} 0 R >>".encode()
    )
    kids: list[int] = []
    for text in pages:
        parts = ["BT /F1 11 Tf 48 800 Td 14 TL"]
        for index, line in enumerate(text.split("\n")):
            if index:
                parts.append("T*")
            hexed = "".join(f"{ord(ch):04X}" for ch in line)
            parts.append(f"<{hexed}> Tj")
        parts.append("ET")
        stream = "\n".join(parts).encode("ascii")
        content = add(b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream")
        page = add(
            f"<< /Type /Page /Parent PAGES 0 R /MediaBox [0 0 595 842] /Contents {content} 0 R "
            f"/Resources << /Font << /F1 {font} 0 R >> >> >>".encode()
        )
        kids.append(page)
    kids_lit = " ".join(f"{kid} 0 R" for kid in kids)
    pages_obj = add(f"<< /Type /Pages /Kids [{kids_lit}] /Count {len(kids)} >>".encode())
    catalog = add(f"<< /Type /Catalog /Pages {pages_obj} 0 R >>".encode())
    fixed = [body.replace(b"Parent PAGES 0 R", f"Parent {pages_obj} 0 R".encode()) for body in objects]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for index, body in enumerate(fixed, start=1):
        offsets.append(len(out))
        out += f"{index} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(fixed) + 1}\n".encode()
    out += b"0000000000 65535 f \n"
    for offset in offsets[1:]:
        out += f"{offset:010d} 00000 n \n".encode()
    out += f"trailer << /Size {len(fixed) + 1} /Root {catalog} 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)
