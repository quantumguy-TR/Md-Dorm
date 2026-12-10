"""Spec’te yazılı motorlar. Eksik katalog ve PRM değeri gömülmez.

MDM-F-005 MDM-F-008 MDM-F-011 MDM-F-012 MDM-F-015 MDM-F-016 MDM-F-029 MDM-F-030
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from difflib import SequenceMatcher

from mdorm.errors import MdormError

_UNSUPPORTED_DMN = ("businessknowledgemodel", "decisionService", "formalparameter", "functiondefinition", "imported")


def evaluate_dmn(imported: dict, facts: dict) -> dict:
    """UNIQUE birden fazla satırda FIRST'e düşmez. Eşleşmeler collect ile sayılır."""
    policy = imported.get("hit_policy")
    if policy == "PRIORITY":
        raise MdormError("DMN_DESTEKLENMIYOR", "PRIORITY değerlendirilmez.", 422)
    if policy not in {"UNIQUE", "FIRST", "COLLECT"}:
        raise MdormError("DMN_DESTEKLENMIYOR", "Vuruş politikası değerlendirilmez.", 422)
    from mdorm.jdmsec import evaluate_graph

    zen_policy = "collect" if policy in {"UNIQUE", "COLLECT"} else "first"
    graph = _dmn_graph(imported, zen_policy)
    if policy == "FIRST":
        return evaluate_graph(graph, facts)
    result = _zen_result(graph, facts)
    matches = result if isinstance(result, list) else ([] if result is None else [result])
    if policy == "COLLECT":
        return {"eslesmeler": matches, "sayi": len(matches)}
    if len(matches) != 1:
        raise MdormError(
            "HIT_POLICY_UNIQUE",
            f"UNIQUE {len(matches)} satır eşledi. FIRST'e indirgenmedi.",
            409,
            {"sayi": len(matches)},
        )
    return matches[0]


def _zen_result(graph: dict, facts: dict):
    import json

    import zen

    from mdorm.jdmsec import validate_graph

    validate_graph(graph)
    try:
        result = zen.ZenEngine().create_decision(json.dumps(graph)).evaluate(facts)
    except Exception as exc:
        raise MdormError("KURAL_DEGERLENDIRME_HATASI", "Kural değerlendirilemedi. TEMİZ varsayılmadı.", 409) from exc
    return result.get("result") if isinstance(result, dict) else None


def _dmn_graph(imported: dict, hit: str) -> dict:
    from mdorm.jdmsec import zen_string

    inputs = imported.get("inputs") or ["girdi"]
    outputs = imported.get("outputs") or ["sonuc"]
    if len(inputs) != 1 or len(outputs) != 1:
        raise MdormError("DMN_DESTEKLENMIYOR", "Bu değerlendirme tek girdi ve tek çıktı karar tablosudur.", 422)
    rules = []
    for index, entries in enumerate(imported.get("rules") or [], start=1):
        if len(entries) < 2:
            raise MdormError("DMN_GECERSIZ", "Karar satırı girdi ve çıktı taşımıyor.", 422)
        rules.append({"_id": f"r{index}", "i1": entries[0], "o1": zen_string(entries[1].strip("'\""))})
    field = inputs[0]
    return {
        "nodes": [
            {"id": "input1", "type": "inputNode", "position": {"x": 0, "y": 0}, "name": "Girdi"},
            {
                "id": "dt1",
                "type": "decisionTableNode",
                "position": {"x": 200, "y": 0},
                "name": "DMN",
                "content": {
                    "hitPolicy": hit,
                    "inputs": [{"id": "i1", "name": field, "field": field}],
                    "outputs": [{"id": "o1", "name": "sonuc", "field": "sonuc"}],
                    "rules": rules,
                },
            },
            {"id": "output1", "type": "outputNode", "position": {"x": 420, "y": 0}, "name": "Çıktı"},
        ],
        "edges": [
            {"id": "e1", "sourceId": "input1", "targetId": "dt1"},
            {"id": "e2", "sourceId": "dt1", "targetId": "output1"},
        ],
    }


def derive_sku(product_code: str, packaging_code: str) -> str:
    """SKU = temel ürün kodu + ambalaj kodu. Ayırıcı uydurulmaz."""
    product = (product_code or "").strip()
    packaging = (packaging_code or "").strip()
    if not product or not packaging:
        raise MdormError("SKU", "Temel ürün ve ambalaj kodu zorunlu.", 422)
    if any(char.isspace() for char in product + packaging):
        raise MdormError("SKU", "Kod boşluk içeremez.", 422)
    return product + packaging


OLCULMEDI = "olculmedi"


def quality_score(dimensions: dict[str, float | str | None], weights: dict[str, float] | None, thresholds: dict[str, float] | None) -> dict:
    """Altı boyutlu kalite puanı. Ölçülmeyen boyut sıfır sayılmaz ve puana katılmaz.

    Boyut anahtarı her zaman gelir; değeri ``None`` ya da ``"olculmedi"`` ise o boyut
    ölçülmemiştir. Ağırlık, ölçülen boyutlar arasında kendi oranlarıyla yeniden dağılır.
    Sonuç kaç boyuttan hesaplandığını taşır; eksik ölçüm tam ölçüm gibi sunulmaz.
    """
    needed = ("tamlik", "teklik", "dogruluk", "tutarlilik", "guncellik", "gecerlilik")
    if not weights or not thresholds or any(name not in weights for name in needed):
        raise MdormError("PARAMETRE_KATALOGU_YOK", "Kalite ağırlığı ve eşiği yapılandırılmadı. Değer uydurulmadı.", 409)
    if "yesil" not in thresholds or "sari" not in thresholds:
        raise MdormError("PARAMETRE_KATALOGU_YOK", "Kalite eşikleri yapılandırılmadı.", 409)
    total = 0.0
    weight_sum = 0.0
    olculmeyen: list[str] = []
    for name in needed:
        if name not in dimensions:
            raise MdormError("BOYUT", f"Kalite boyutu eksik: {name}", 422)
        deger = dimensions[name]
        if deger is None or (isinstance(deger, str) and deger.strip().casefold() == OLCULMEDI):
            olculmeyen.append(name)
            continue
        try:
            sayi = float(deger)
        except (TypeError, ValueError) as exc:
            raise MdormError("BOYUT", f"Kalite boyutu sayı ya da olculmedi olmalıdır: {name}", 422) from exc
        total += sayi * float(weights[name])
        weight_sum += float(weights[name])
    if len(olculmeyen) == len(needed):
        raise MdormError("BOYUT", "Hiçbir kalite boyutu ölçülmedi. Puan üretilmedi.", 422)
    if weight_sum <= 0:
        raise MdormError("PARAMETRE_KATALOGU_YOK", "Kalite ağırlık toplamı yapılandırılmadı.", 409)
    score = total / weight_sum
    if score > float(thresholds["yesil"]):
        band = "YESIL"
    elif score >= float(thresholds["sari"]):
        band = "SARI"
    else:
        band = "KIRMIZI"
    return {
        "skor": round(score, 2),
        "bant": band,
        "olculen_boyut": len(needed) - len(olculmeyen),
        "toplam_boyut": len(needed),
        "olculmeyen": olculmeyen,
        "tam_olcum": not olculmeyen,
    }


def similarity(left: str, right: str) -> float:
    return round(SequenceMatcher(None, left or "", right or "").ratio(), 4)


def decide_duplicate(score: float, auto: float | None, review: float | None) -> str:
    if auto is None or review is None:
        raise MdormError("PARAMETRE_KATALOGU_YOK", "Mükerrer eşikleri yapılandırılmadı. Otomatik karar yok.", 409)
    if score >= auto:
        return "OTOMATIK_ONERI"
    if score >= review:
        return "INCELEME"
    return "ESLESME_YOK"


def import_dmn(xml_text: str) -> dict:
    lowered = xml_text.lower()
    if "<script" in lowered or "functiondefinition" in lowered or "literalexpression" in lowered and "python" in lowered:
        raise MdormError("DMN_DESTEKLENMIYOR", "DMN içinde kod veya Function öğesi reddedildi.", 422)
    for token in _UNSUPPORTED_DMN:
        if token.lower() in lowered:
            raise MdormError("DMN_DESTEKLENMIYOR", f"Desteklenmeyen DMN öğesi: {token}", 422)
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise MdormError("DMN_GECERSIZ", "DMN ayrıştırılamadı.", 422) from exc
    tables = [element for element in root.iter() if element.tag.endswith("decisionTable")]
    if not tables:
        raise MdormError("DMN_DESTEKLENMIYOR", "Yalnız karar tablosu içe aktarılır. Bu belgede karar tablosu yok.", 422)
    table = tables[0]
    hit = table.attrib.get("hitPolicy", "UNIQUE")
    if hit == "PRIORITY":
        raise MdormError(
            "DMN_DESTEKLENMIYOR",
            "PRIORITY vuruş politikası zen-engine'de yok ve çıktı önceliği eki yok. FIRST'e indirgenmedi.",
            422,
        )
    if hit not in {"UNIQUE", "FIRST", "COLLECT"}:
        raise MdormError("DMN_DESTEKLENMIYOR", f"Vuruş politikası desteklenmiyor: {hit}", 422)
    inputs = [element.attrib.get("id") or element.attrib.get("label") or "girdi" for element in table.iter() if element.tag.endswith("input")]
    outputs = [element.attrib.get("id") or "sonuc" for element in table.iter() if element.tag.endswith("output")]
    rules = []
    for rule in table.iter():
        if not rule.tag.endswith("rule"):
            continue
        entries = [((node.text or "").strip()) for node in list(rule) if node.tag.endswith("inputEntry") or node.tag.endswith("outputEntry")]
        if any("function" in item.lower() for item in entries):
            raise MdormError("DMN_DESTEKLENMIYOR", "Karar satırında Function reddedildi.", 422)
        rules.append(entries)
    zen_hit = {"FIRST": "first", "COLLECT": "collect"}.get(hit)
    return {
        "hit_policy": hit,
        "zen_hit_policy": zen_hit,
        "inputs": inputs,
        "outputs": outputs,
        "rules": rules,
        "degerlendirme": "collect_sayim" if hit == "UNIQUE" else zen_hit,
        "uyari": "UNIQUE, eşleşmeler collect ile sayılır. Birden fazla eşleşme FIRST yapılmaz.",
    }
