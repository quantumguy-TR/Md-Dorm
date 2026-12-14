"""Bağımlılıksız, salt okunur .xlsx okuyucu (yalnız hücre değerleri).

Sunucu çevrimdışı tekerlek deposuyla kurulduğu için openpyxl eklenmedi. Paylaşılan
metinler, satır içi metin, sayı, mantıksal değer ve tarih biçimli sayılar okunur;
formüllerde önbellekteki son değer kullanılır. Biçim, birleştirilmiş hücre ve grafik okunmaz.
"""

from __future__ import annotations

import posixpath
import re
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
_TARIH_KOD = {14, 15, 16, 17, 18, 19, 20, 21, 22, 27, 30, 36, 45, 46, 47, 50, 57}
_AZAMI_BAYT = 50 * 1024 * 1024


def _sutun_no(ref: str) -> int:
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def _metin(el) -> str:
    return "".join(t.text or "" for t in el.iter("{%s}t" % _NS["m"]))


def _tarih_stilleri(z: zipfile.ZipFile) -> set[int]:
    try:
        kok = ET.fromstring(z.read("xl/styles.xml"))
    except KeyError:
        return set()
    ozel = {}
    for nf in kok.iterfind("m:numFmts/m:numFmt", _NS):
        kod = nf.get("formatCode", "").lower()
        kod = re.sub(r'"[^"]*"|\[[^\]]*\]', "", kod)
        ozel[int(nf.get("numFmtId"))] = bool(re.search(r"[dmy]", kod)) and "0.0" not in kod
    stiller = set()
    for i, xf in enumerate(kok.iterfind("m:cellXfs/m:xf", _NS)):
        fid = int(xf.get("numFmtId", "0"))
        if fid in _TARIH_KOD or ozel.get(fid):
            stiller.add(i)
    return stiller


class Kitap:
    def __init__(self, yol: str | Path) -> None:
        if Path(yol).stat().st_size > _AZAMI_BAYT:
            raise ValueError("Dosya çok büyük.")
        self._z = zipfile.ZipFile(yol)
        kitap = ET.fromstring(self._z.read("xl/workbook.xml"))
        iliski = ET.fromstring(self._z.read("xl/_rels/workbook.xml.rels"))
        hedef = {r.get("Id"): r.get("Target") for r in iliski}
        self.sayfalar: dict[str, str] = {}
        for s in kitap.iterfind("m:sheets/m:sheet", _NS):
            t = hedef[s.get(_R)]
            yol_ = t.lstrip("/") if t.startswith("/") else posixpath.normpath(posixpath.join("xl", t))
            self.sayfalar[s.get("name")] = yol_
        try:
            ss = ET.fromstring(self._z.read("xl/sharedStrings.xml"))
            self._ss = [_metin(si) for si in ss.iterfind("m:si", _NS)]
        except KeyError:
            self._ss = []
        self._tarih = _tarih_stilleri(self._z)
        self._1904 = (kitap.find("m:workbookPr", _NS) is not None
                      and kitap.find("m:workbookPr", _NS).get("date1904") in ("1", "true"))

    def _deger(self, c) -> Any:
        tur = c.get("t", "n")
        if tur == "inlineStr":
            is_ = c.find("m:is", _NS)
            return _metin(is_) if is_ is not None else ""
        v = c.find("m:v", _NS)
        if v is None or v.text is None:
            return None
        if tur == "s":
            return self._ss[int(v.text)]
        if tur in ("str", "e"):
            return v.text
        if tur == "b":
            return v.text == "1"
        sayi = float(v.text)
        if int(c.get("s", "0")) in self._tarih:
            taban = datetime(1904, 1, 1) if self._1904 else datetime(1899, 12, 30)
            return taban + timedelta(days=sayi)
        return int(sayi) if sayi.is_integer() and "E" not in v.text.upper() and "." not in v.text else sayi

    def satirlar(self, sayfa: str) -> list[tuple]:
        kok = ET.fromstring(self._z.read(self.sayfalar[sayfa]))
        cikti: list[tuple] = []
        for row in kok.iterfind("m:sheetData/m:row", _NS):
            hucre: dict[int, Any] = {}
            for i, c in enumerate(row.iterfind("m:c", _NS)):
                ref = c.get("r")
                hucre[_sutun_no(ref) if ref else i] = self._deger(c)
            r = int(row.get("r", len(cikti) + 1))
            while len(cikti) < r - 1:
                cikti.append(())
            cikti.append(tuple(hucre.get(j) for j in range(max(hucre) + 1)) if hucre else ())
        return cikti
