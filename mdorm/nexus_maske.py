"""Nexus kimliği okuma anında maskelenir. Ham değer dönmez ve loglanmaz."""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import re
import unicodedata
from pathlib import Path
from urllib.parse import unquote

from mdorm.errors import MdormError
from mdorm.validators import iban_gecerli, tckn_gecerli, vkn_gecerli

_ANAHTAR_AD = "nexus-maske.key"
_HASSAS = frozenset({"vkn", "tckn", "mersis", "iban", "telefon", "eposta", "kisi_adi", "unvan"})
_SERBEST = frozenset({"logo_kart", "malzeme_ad", "hizmet_ad", "hesap_ad"})
_KOD = frozenset({"aday_ref", "ortak_no", "malzeme_kod", "hizmet_kod", "hesap_kod", "kalite_kod"})
_KIMLIK = frozenset({"vkn", "tckn", "mersis", "iban", "telefon"})
NEDEN_KOD = frozenset({
    "ayni_vkn_farkli_unvan",
    "ayni_unvan",
    "ayni_ad_vkn_yok",
    "benzer_unvan",
    "ayni_vkn",
    "ayni_tckn",
    "ayni_mersis",
    "ayni_ad_farkli_kimlik",
    "ayni_ad_kimliksiz_kart",
    "ayni_iban_farkli_taraf",
    "ayni_kimlik_farkli_unvan",
    "ayni_kod_farkli_ad",
    "ayni_ad_farkli_kod",
    "ayni_barkod",
    "ayni_uretici_kodu",
    "benzer_ad",
})
_ADAY_ANAHTAR = re.compile(r"^(?:[KUCNM][0-9A-Fa-f]{14}(?:~[0-9a-f]{6})?|T[0-9]{3}-[0-9]+)$")
_GORUNMEZ = str.maketrans({chr(kod): None for kod in (0x200B, 0x200C, 0x200D, 0xFEFF)})
_AYRAC = set(" \t._/\u00a0;-")
HUCRE_TAVAN = 4096


def _anahtar_metni(ham: bytes) -> bytes | None:
    """Anahtar dosyası onaltılık veya base64 metindir. Boşluk yalnız bu metinde düşer."""
    try:
        metin = ham.decode("ascii")
    except UnicodeDecodeError:
        return None
    if any(karakter not in "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ \t\r\n+/=_-" for karakter in metin):
        return None
    kompakt = "".join(metin.split())
    if not kompakt:
        return None
    if re.fullmatch(r"[0-9a-fA-F]+", kompakt):
        if len(kompakt) % 2:
            return None
        return bytes.fromhex(kompakt)
    if not re.fullmatch(r"[A-Za-z0-9+/_=-]+", kompakt) or len(kompakt) < 43:
        return None
    govde = kompakt.rstrip("=")
    govde += "=" * ((4 - len(govde) % 4) % 4)
    try:
        return base64.b64decode(govde, altchars=b"-_", validate=True)
    except Exception:
        return None


_PARMAK_AD = "nexus-maske.parmak"
_PARMAK_SABIT = b"mdorm-nexus-anahtar-v1"


def metin_anahtar_mi(ham: bytes) -> bool:
    """Dosya zaten hex veya base64 anahtarsa yeniden kodlamak belirteci değiştirir."""
    return _anahtar_metni(ham) is not None


def ham_anahtar_bayt(govde: bytes) -> bytes:
    """0.1.137 ham anahtarı. Sondaki tek LF düşer; CR anahtarın parçası kalır."""
    if govde.endswith(b"\n"):
        return govde[:-1]
    return govde


def eski_ham_hex(govde: bytes) -> str:
    """0.1.135–0.1.137 ham anahtarını onaltılığa çevirir. Sondaki tek LF düşer; belirteç aynı kalır."""
    return ham_anahtar_bayt(govde).hex()


def anahtar_parmak(anahtar: bytes) -> str:
    """Anahtarın kısa HMAC'i. Anahtarın kendisi değildir."""
    return hmac.new(anahtar, _PARMAK_SABIT, hashlib.sha256).hexdigest()[:16]


def parmak_yaz(kok: Path, anahtar: bytes) -> str:
    imza = anahtar_parmak(anahtar)
    yol = kok / "secrets" / _PARMAK_AD
    yol.parent.mkdir(parents=True, exist_ok=True)
    yol.write_text(imza + "\n", encoding="ascii")
    return imza


def parmak_uyari(kok: Path, anahtar: bytes) -> bool:
    """Kayıtlı parmak varsa ve anahtar değiştiyse uyar. Bozuk dosya da uyarır, düşürmez."""
    yol = kok / "secrets" / _PARMAK_AD
    if not yol.is_file():
        return False
    try:
        ham = yol.read_bytes()
    except OSError:
        return True
    if ham.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            metin = ham.decode("utf-16")
        except UnicodeError:
            return True
    else:
        metin = ham.decode("utf-8", errors="replace")
    if metin.startswith("\ufeff"):
        metin = metin[1:]
    satirlar = [satir.strip() for satir in metin.splitlines() if satir.strip()]
    if len(satirlar) != 1 or not re.fullmatch(r"[0-9a-fA-F]{16}", satirlar[0]):
        return True
    return satirlar[0].lower() != anahtar_parmak(anahtar)


def _anahtar_cozum(ham: bytes) -> bytes | None:
    """ASCII, UTF-8 BOM ve UTF-16 hex/base64. Ham bayt burada çözülmez."""
    if ham.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            metin = ham.decode("utf-16")
        except UnicodeError:
            return None
        if metin.startswith("\ufeff"):
            metin = metin[1:]
        try:
            return _anahtar_metni(metin.encode("ascii"))
        except UnicodeEncodeError:
            return None
    if ham.startswith(b"\xef\xbb\xbf"):
        return _anahtar_metni(ham[3:])
    return _anahtar_metni(ham)


def anahtar_kodlama_red(ham: bytes) -> bool:
    """UTF-16, UTF-8 BOM veya UTF-16 yoğunluğunda NUL. Tek sıfırlı ham anahtar durur."""
    if ham.startswith((b"\xff\xfe", b"\xfe\xff", b"\xef\xbb\xbf")):
        return True
    if len(ham) < 8 or b"\x00" not in ham:
        return False
    return ham.count(0) * 2 >= len(ham) - 4


def anahtar_oku(kok: Path) -> bytes:
    yol = kok / "secrets" / _ANAHTAR_AD
    if not yol.is_file():
        raise MdormError("MASKE", "Maske anahtarı yok.", 403)
    govde = _anahtar_cozum(yol.read_bytes())
    if govde is None:
        raise MdormError("MASKE", "Maske anahtarı okunamadı.", 403)
    if len(govde) < 32 or len(set(govde)) < 8:
        raise MdormError("MASKE", "Maske anahtarı kısa.", 403)
    return govde


def _ascii_rakam(metin: str) -> str:
    parca = []
    for karakter in metin:
        if unicodedata.category(karakter) == "Nd":
            try:
                parca.append(str(unicodedata.digit(karakter)))
                continue
            except ValueError:
                pass
        parca.append(karakter)
    return "".join(parca)


def temizle(metin: str) -> str:
    yazi = unicodedata.normalize("NFKC", metin or "")
    return _ascii_rakam(yazi.translate(_GORUNMEZ))


def norm_kimlik(alan: str, deger: str) -> str:
    yazi = temizle(deger).strip()
    if alan in _KIMLIK:
        yazi = re.sub(r"[\s.\-]", "", yazi)
        if alan == "iban":
            yazi = yazi.upper()
    elif alan == "eposta":
        yazi = yazi.casefold()
    return yazi


def belirtec(anahtar: bytes, alan: str, deger: str) -> str:
    govde = norm_kimlik(alan, deger) if alan in _HASSAS or alan in _SERBEST else temizle(deger).strip()
    return hmac.new(anahtar, f"{alan}|{govde}".encode("utf-8"), hashlib.sha256).hexdigest()


def gorunen(ozet: str) -> str:
    return "MASKE-" + ozet[:12]


def hassas_mi(alan: str) -> bool:
    return alan in _HASSAS or alan in _SERBEST or alan in _KOD


def kod_mu(alan: str) -> bool:
    return alan in _KOD


def aday_anahtar_mi(metin: str) -> bool:
    """Nexus öneri anahtarı. Ham özet değildir; yalnız biçim."""
    return bool(_ADAY_ANAHTAR.fullmatch(temizle(metin).strip()))


def belirtec_mi(metin: str) -> bool:
    """Maskelemenin ürettiği belirteç. Yalnız tam biçim; ham girdi burada ayrılmaz."""
    return bool(re.fullmatch(r"MASKE-[0-9a-f]{12}", metin or ""))


def _ayrac_dus(yazi: str) -> str:
    """Rakamlar arasındaki ayraç ve harf parçası tek geçişte düşer."""
    cikti: list[str] = []
    i = 0
    n = len(yazi)
    while i < n:
        karakter = yazi[i]
        if karakter.isdigit():
            cikti.append(karakter)
            i += 1
            continue
        if cikti and cikti[-1].isdigit():
            j = i
            while j < n and (yazi[j] in _AYRAC or ("A" <= yazi[j] <= "Z") or ("a" <= yazi[j] <= "z")):
                j += 1
            if j > i and j < n and yazi[j].isdigit():
                i = j
                continue
        cikti.append(karakter)
        i += 1
    return "".join(cikti)


def _eposta_mi(yazi: str) -> bool:
    if not yazi or len(yazi) > 320 or yazi.count("@") != 1:
        return False
    yerel, _, alan = yazi.partition("@")
    if not yerel or not alan or len(yerel) > 64 or len(alan) > 253 or "." not in alan:
        return False
    if not re.fullmatch(r"[A-Za-z0-9._%+\-]+", yerel):
        return False
    if not re.fullmatch(r"[A-Za-z0-9.\-]+", alan):
        return False
    son = alan.rsplit(".", 1)[-1]
    return len(son) >= 2 and son.isalpha()


_TUTAR = re.compile(r"(?<![\d.,])[+]?\d{1,3}(?:\.\d{3})+,\d{2}(?!\d)")


def _tutar_mi(yazi: str) -> bool:
    """123.456.789,12 biçimi. Virgül burada ondalıktır, kimlik birleştirmez."""
    return bool(_TUTAR.search(yazi))


def _tutar_ayikla(yazi: str) -> str:
    return _TUTAR.sub(" ", yazi)


def _rakam_dizileri(yazi: str) -> list[str]:
    """Ham rakam dizileri ve tek ayraçla birleşen diziler. Harf ayraç sayılmaz."""
    ham = re.findall(r"\d+", yazi)
    birlestir = "._:- \t" if _tutar_mi(yazi) else "._:- \t,/"
    birlesik: list[str] = []
    tampon: list[str] = []
    i = 0
    n = len(yazi)
    while i < n:
        if yazi[i].isdigit():
            j = i
            while j < n and yazi[j].isdigit():
                j += 1
            tampon.append(yazi[i:j])
            i = j
            continue
        if tampon and yazi[i] in birlestir and i + 1 < n and yazi[i + 1].isdigit():
            i += 1
            continue
        if tampon:
            birlesik.append("".join(tampon))
            tampon = []
        i += 1
    if tampon:
        birlesik.append("".join(tampon))
    return ham + birlesik


_TEL_AY = r"[\s()./_-]{0,3}"
_TEL_ULKE = r"(?:\+\s{0,3}90|00\s{0,3}90|90)"
_TELEFON = re.compile(
    rf"(?<!\d)(?:{_TEL_ULKE}{_TEL_AY}0?{_TEL_AY}[2-5]\d{{2}}|0{_TEL_AY}[2-5]\d{{2}}|5\d{{2}}|\(\s{{0,3}}[2-5]\d{{2}}\s{{0,3}}\))"
    rf"{_TEL_AY}\d{{3}}{_TEL_AY}\d{{2}}{_TEL_AY}\d{{2}}(?!\d)"
)
_ULUSLAR_TEL = re.compile(r"(?<![\w])\(?\+\d{1,3}[\s()./_-]{1,3}(?:\d[\s()./_-]{0,3}){5,14}\d(?!\d)")
_ULUSLAR_00 = re.compile(r"(?<!\d)00\d{1,3}[\s()./_-]{1,3}(?:\d[\s()./_-]{0,3}){5,14}\d(?!\d)")
_ULUSLAR_00_GRUP = re.compile(r"(?<!\d)00(?:[\s()./_-]{1,3}\d{1,12}){2,8}(?!\d)")
_E164 = re.compile(r"(?<![\w.,])\+\d{10,15}(?!\d)")
_E164_TIRE = re.compile(r"(?<![\w.,])\+\d{1,3}-\d{1,4}(?:-\d{1,10}){1,4}(?!\d)")
# "tel" harfle bitişik değilse bağlamdır: tel_no, irtibat_tel, musteri.tel, telno sayılır; otel, intel_no sayılmaz.
# "irtibat", "iletisim" ve hücre başındaki "T:" öneki de bağlamdır.
_TEL_BAGLAM = re.compile(
    r"(?i)(?:telefon|gsm|faks|fax|phone|cep|irtibat|ileti[sş]im|sabit[\s_.-]?hat"
    r"|(?<![^\W\d_])tel(?:no)?(?![^\W\d_])|(?<![^\W\d_])t\s?:)"
)
_TEL_OZET = "tel"
_SABIT_AYRIK = re.compile(r"(?<!\d)[2-4]\d{2}(?:[ \t]\d{3}[ \t]\d{2}[ \t]\d{2}|[-.]\d{3}[-.]\d{2}[-.]\d{2})(?!\d)")
_SABIT_CIPLAK = re.compile(r"(?<!\d)[2-4]\d{9}(?!\d)")


def _e164_tire_mi(yazi: str) -> bool:
    eslesen = _E164_TIRE.search(yazi)
    if not eslesen:
        return False
    return 9 <= len(re.sub(r"\D", "", eslesen.group(0))) <= 15


def _tel_baglam(yazi: str, baglam: str) -> bool:
    return bool(_TEL_BAGLAM.search(yazi) or _TEL_BAGLAM.search(baglam or ""))


def tel_baglam_ozeti(baglam: str) -> str:
    """Uzun bağlamı bir kez tarar. Liste hücresinde parça başına yeniden taranmasın diye kısa özet döner."""
    return _TEL_OZET if _TEL_BAGLAM.search(baglam or "") else ""


def _uluslar_00_grup_mi(yazi: str) -> bool:
    """00 49 151 … biçimi. Baştaki 00 düşülünce 10–15 hane kalır."""
    eslesen = _ULUSLAR_00_GRUP.search(yazi)
    if not eslesen:
        return False
    rakam = re.sub(r"\D", "", eslesen.group(0))
    if rakam.startswith("00"):
        rakam = rakam[2:]
    return 10 <= len(rakam) <= 15


def _uluslar_mi(yazi: str) -> bool:
    """E.164 ve tireli biçim, ya da boşluk/parantezli ülke kodu. Noktalı tutar telefon değildir."""
    if _E164.search(yazi) or _e164_tire_mi(yazi) or _uluslar_00_grup_mi(yazi):
        return True
    eslesen = _ULUSLAR_TEL.search(yazi) or _ULUSLAR_00.search(yazi)
    if not eslesen:
        return False
    return bool(re.search(r"[\s()]", eslesen.group(0)))


def _telefon_mi(yazi: str, *, kod: bool = False, baglam: str = "") -> bool:
    hedef = _tutar_ayikla(yazi) if _tutar_mi(yazi) else yazi
    if _TELEFON.search(hedef) or _uluslar_mi(hedef):
        if not kod:
            return True
        if re.search(r"[\s()./_-]", hedef):
            return True
        rakam = re.sub(r"\D", "", hedef)
        if rakam.startswith(("0090", "90", "0")) or hedef.lstrip().startswith("+"):
            return True
    if _tel_baglam(hedef, baglam) and (_SABIT_AYRIK.search(hedef) or _SABIT_CIPLAK.search(hedef)):
        return True
    return False


def _luhn(rakam: str) -> bool:
    if not rakam.isdigit() or not 13 <= len(rakam) <= 19:
        return False
    toplam = 0
    katla = False
    for karakter in reversed(rakam):
        sayi = int(karakter)
        if katla:
            sayi *= 2
            if sayi > 9:
                sayi -= 9
        toplam += sayi
        katla = not katla
    return toplam % 10 == 0


def _kart_onek(rakam: str) -> bool:
    uzun = len(rakam)
    if rakam.startswith("4") and uzun in {13, 16, 19}:
        return True
    if uzun == 16 and rakam[:2].isdigit() and 51 <= int(rakam[:2]) <= 55:
        return True
    if uzun == 16 and rakam[:4].isdigit() and 2221 <= int(rakam[:4]) <= 2720:
        return True
    if uzun == 15 and rakam[:2] in {"34", "37"}:
        return True
    if uzun == 14 and (
        rakam.startswith(("36", "38", "39"))
        or (rakam[:3].isdigit() and 300 <= int(rakam[:3]) <= 305)
    ):
        return True
    if uzun == 16 and (rakam.startswith("6011") or rakam.startswith("65")):
        return True
    return False


def _onalti_mi(yazi: str) -> bool:
    """Tam 16 hane ya da dörderli grup. Luhn ve önek aranmaz."""
    metin = (yazi or "").strip()
    if re.fullmatch(r"\d{16}", metin):
        return True
    return bool(re.fullmatch(r"\d{4}(?:[\s.\-_/]\d{4}){3}", metin))


_ONALTI_GRUP = re.compile(r"(?<!\d)\d{4}([ .\-_/]?)\d{4}\1\d{4}\1\d{4}(?!\d)")


def _kart_var(yazi: str) -> bool:
    hedef = _tutar_ayikla(yazi) if _tutar_mi(yazi) else yazi
    if _ONALTI_GRUP.search(hedef):
        return True
    duz = re.sub(r"[- \t._/]", "", hedef)
    for eslesme in re.finditer(r"(?<!\d)(\d{13,19})(?!\d)", duz):
        rakam = eslesme.group(1)
        if _luhn(rakam) and _kart_onek(rakam):
            return True
    return False


_IBAN_BOY = {
    "AL": 28, "AD": 24, "AT": 20, "AZ": 28, "BH": 22, "BE": 16, "BA": 20, "BR": 29,
    "BG": 22, "CR": 22, "HR": 21, "CY": 28, "CZ": 24, "DK": 18, "DO": 28, "EE": 20,
    "FO": 18, "FI": 18, "FR": 27, "GE": 22, "DE": 22, "GI": 23, "GR": 27, "GL": 18,
    "GT": 28, "HU": 28, "IS": 26, "IE": 22, "IL": 23, "IT": 27, "JO": 30, "KZ": 20,
    "XK": 20, "KW": 30, "LV": 21, "LB": 28, "LI": 21, "LT": 20, "LU": 20, "MK": 19,
    "MT": 31, "MR": 27, "MU": 30, "MC": 27, "MD": 24, "ME": 22, "NL": 18, "NO": 15,
    "PK": 24, "PS": 29, "PL": 28, "PT": 25, "QA": 29, "RO": 24, "SM": 27, "SA": 24,
    "RS": 22, "SK": 24, "SI": 19, "ES": 24, "SE": 24, "CH": 21, "TN": 24, "TR": 26,
    "AE": 23, "GB": 22, "VA": 22, "VG": 24,
}
_IBAN_AY = set("-._/ \t")


def _iban_topla(yazi: str, bas: int) -> str:
    parca: list[str] = []
    for konum in range(bas, len(yazi)):
        karakter = yazi[konum]
        if karakter.isalnum():
            parca.append(karakter)
            if len(parca) == 34:
                break
            continue
        if karakter in _IBAN_AY:
            continue
        break
    return "".join(parca)


def _ascii_alnum(karakter: str) -> bool:
    return karakter.isascii() and karakter.isalnum()


def _iban_sinirda(yazi: str, bas: int) -> bool:
    if bas == 0 or not _ascii_alnum(yazi[bas - 1]):
        return True
    return yazi[bas - 1].isalpha() and (bas == 1 or not _ascii_alnum(yazi[bas - 2]))


def _iban_var(yazi: str) -> bool:
    """ISO 13616. Sonek yutulmaz. Bilinen ülke kodu her konumda aranır: önüne harf ya da rakam
    bitişmiş IBAN da yakalanır. Bilinmeyen ülke kodunda her uzunluk denendiği için yalnız sözcük
    başında (en çok tek harf önekle) aranır; yoksa rastgele kodlar yanlışlıkla tutar."""
    for eslesme in re.finditer(r"(?=([A-Za-z]{2})\d{2})", yazi):
        bas = eslesme.start(1)
        ham = _iban_topla(yazi, bas).upper()
        if len(ham) < 15:
            continue
        boy = _IBAN_BOY.get(ham[:2])
        if boy:
            if len(ham) >= boy and iban_gecerli(ham[:boy]):
                return True
            continue
        if not _iban_sinirda(yazi, bas):
            continue
        for uzun in range(min(len(ham), 34), 14, -1):
            if iban_gecerli(ham[:uzun]):
                return True
    return False


def liste_birlesik_gizli(hucre: str, ayrac: str) -> bool:
    """Ayraç kimliği bölerse, parçalar kısa rakamsa ve birleşik sağlama tutuyorsa gizle."""
    parcalar = [parca.strip() for parca in hucre.split(ayrac) if parca.strip()]
    if parcalar and all(re.fullmatch(r"\d{3,6}", parca) for parca in parcalar):
        birlesik = "".join(parcalar)
        if len(birlesik) == 10 and vkn_gecerli(birlesik):
            return True
        if len(birlesik) == 11 and tckn_gecerli(birlesik):
            return True
    duz = re.sub(r"[-._/\s]", "", hucre.replace(ayrac, ""))
    return bool(duz) and iban_gecerli(duz)


def _pencere_gecerli(yazi: str) -> bool:
    if _tutar_mi(yazi):
        yazi = _tutar_ayikla(yazi)
    for dizi in _rakam_dizileri(yazi):
        for boy in (10, 11):
            if len(dizi) < boy:
                continue
            for bas in range(len(dizi) - boy + 1):
                parca = dizi[bas:bas + boy]
                if boy == 10 and vkn_gecerli(parca):
                    return True
                if boy == 11 and tckn_gecerli(parca):
                    return True
    return _iban_var(yazi)


def _tasiyan_duz(yazi: str, baglam: str = "") -> bool:
    """Harf dizisi ölçü adını birleştirmez. Tam 10/11 haneye düşen harf aralığı kimlik sayılır."""
    pencere = _tutar_ayikla(yazi) if _tutar_mi(yazi) else yazi
    if (
        _eposta_mi(yazi)
        or _telefon_mi(yazi, baglam=baglam)
        or _onalti_mi(yazi)
        or _kart_var(yazi)
        or _pencere_gecerli(pencere)
        or _pencere_gecerli(_ayrac_dus(pencere))
    ):
        return True
    harfsiz = _ayrac_dus(pencere)
    return len(harfsiz) in (10, 11) and _tam_kimlik(harfsiz)


def _metin_bayt(raw: bytes) -> str | None:
    if not raw or b"\x00" in raw:
        return None
    try:
        metin = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if not metin.isprintable():
        return None
    return metin


def _b64_coz(kompakt: str) -> str | None:
    if len(kompakt) < 12 or not re.fullmatch(r"[A-Za-z0-9+/_=-]+", kompakt):
        return None
    govde = kompakt.rstrip("=")
    if not govde:
        return None
    govde += "=" * ((4 - len(govde) % 4) % 4)
    try:
        return _metin_bayt(base64.b64decode(govde, altchars=b"-_", validate=True))
    except Exception:
        return None


def _b32_coz(kompakt: str) -> str | None:
    if len(kompakt) < 8 or not re.fullmatch(r"[A-Z2-7=]+", kompakt.upper()):
        return None
    govde = kompakt.upper().rstrip("=")
    govde += "=" * ((8 - len(govde) % 8) % 8)
    try:
        return _metin_bayt(base64.b32decode(govde, casefold=True))
    except Exception:
        return None


def _cozulmus(yazi: str) -> list[str]:
    kompakt = re.sub(r"\s+", "", yazi)
    bulunan: list[str] = []
    if "%" in yazi:
        try:
            coz = unquote(yazi)
        except Exception:
            coz = yazi
        if coz != yazi:
            bulunan.append(coz)
    if "&" in yazi and ";" in yazi:
        coz = html.unescape(yazi)
        if coz != yazi:
            bulunan.append(coz)
    b64 = _b64_coz(kompakt)
    if b64:
        bulunan.append(b64)
    b32 = _b32_coz(kompakt)
    if b32:
        bulunan.append(b32)
    if re.fullmatch(r"[0-9a-fA-F]{16,}", kompakt) and len(kompakt) % 2 == 0:
        try:
            metin = _metin_bayt(bytes.fromhex(kompakt))
        except Exception:
            metin = None
        if metin:
            bulunan.append(metin)
    return bulunan


def tasiyan_mi(metin: str, baglam: str = "") -> bool:
    """Ham metindeki gömülü kimlik. Maske belirteci ham girdiye muafiyet vermez."""
    if not metin:
        return False
    yazi = temizle(metin)
    if _tasiyan_duz(yazi, baglam):
        return True
    return any(_tasiyan_duz(temizle(parca), baglam) for parca in _cozulmus(yazi))


def _tam_kimlik(yazi: str) -> bool:
    """Yalnız tam VKN, TCKN veya IBAN. Uzun rakam dizisinin iç penceresi sayılmaz."""
    kompakt = re.sub(r"[^A-Za-z0-9]", "", yazi).upper()
    if iban_gecerli(kompakt):
        return True
    if re.fullmatch(r"\d+", kompakt or ""):
        if len(kompakt) == 10 and vkn_gecerli(kompakt):
            return True
        if len(kompakt) == 11 and tckn_gecerli(kompakt):
            return True
        return False
    for dizi in re.findall(r"\d+", yazi):
        if len(dizi) == 10 and vkn_gecerli(dizi):
            return True
        if len(dizi) == 11 and tckn_gecerli(dizi):
            return True
    return False


def kod_kimligi_mi(metin: str) -> bool:
    """Her 10 ve 11 hanelik pencere. Uzun meşru kod, penceresi tutmuyorsa kalır."""
    if not metin:
        return False
    if len(metin) > HUCRE_TAVAN:
        return True
    yazi = temizle(metin)
    if _tutar_mi(yazi):
        yazi = _tutar_ayikla(yazi)
    if _pencere_gecerli(yazi) or _pencere_gecerli(_ayrac_dus(yazi)):
        return True
    for parca in _cozulmus(yazi):
        temiz = temizle(parca)
        if _pencere_gecerli(temiz) or _pencere_gecerli(_ayrac_dus(temiz)):
            return True
    return False


def sinir_kimligi_mi(sol: str, sag: str) -> bool:
    """İki komşu kod hücresinin sınırı. Hücreler boşlukla birleştirilmez."""
    if len(sol) > HUCRE_TAVAN or len(sag) > HUCRE_TAVAN:
        return True
    birlesik = _ayrac_dus(temizle(sol)) + _ayrac_dus(temizle(sag))
    return _tam_kimlik(birlesik)


def ekran(metin: str) -> str:
    if metin is None:
        return ""
    yazi = str(metin)
    if belirtec_mi(yazi):
        return yazi
    if tasiyan_mi(yazi):
        return "?"
    return yazi


def csv_kacis(hucre: str) -> str:
    if hucre[:1] in "=+-@":
        return "'" + hucre
    return hucre


def guvenli_baslik(ad: str) -> bool:
    yazi = temizle(ad).strip()
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,40}", yazi):
        return False
    return not tasiyan_mi(yazi)
