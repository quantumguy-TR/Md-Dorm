"""Dış kapılar kapalıdır. Karar gelmeden çağrı yapılmaz ve uydurulmaz."""

from __future__ import annotations

from mdorm.errors import MdormError

KARAR = {
    "rabbitmq": "RabbitMQ kurulumu ve sıfır kayıp ölçümü kararı yok.",
    "logo": "Canlı Logo veya ERP bağlantısı ve 59b eşlemesi kararı yok.",
    "aktarim": "Gerçek içe aktarma onayı yok.",
    "mernis": "MERNİS sözleşmesi yok.",
    "mersis": "MERSİS sözleşmesi yok.",
    "kps": "KPS sözleşmesi yok.",
    "apivom": "Apivom sözleşmesi yok.",
    "katalog_gs1": "GS1 şirket öneki kataloğu yok.",
    "katalog_kategori": "Hazır kategori ağacı kataloğu yok.",
    "katalog_un": "UN sınıf listesi kataloğu yok.",
    "katalog_jvo": "12b JVO yüklemesi kararı yok.",
    "katalog_sozlesme": "42c sözleşme türü ve 1.844 taslak kararı yok.",
    "katalog_sla": "Kalite SLA süresi kataloğu yok.",
    "katalog_saklama": "Saklama süresi kataloğu yok.",
    "katalog_guven": "Veri güveni parametre kataloğu yok.",
    "katalog_alan": "Alan kartı eki yok. Kod yazmadan öznitelik eklenmez.",
    "crm": "CRM çakışma kuralı kararı yok.",
    "wp08_i008": "WP-08 I-008 bağlayıcı kararı yok.",
    "wp08_i012": "WP-08 I-012 bağlayıcı kararı yok.",
    "wp06_f036": "WP-06 F-036 madde metni yok.",
    "ik": "İK pozisyon senkronu kararı yok.",
    "siem": "Canlı SIEM bağlantısı kararı yok.",
    "surum_destek": "Olay şeması için 12 ay destek ölçümü kararı yok.",
    "promosyon": "Ortamlar arası sürüm promosyonu ve PROD kurulumu kararı yok.",
    "kapasite": "PROD kapasite kabulü kararı yok.",
    "efatura": "PoC-1 e-fatura listesi kararı yok.",
    "dmn": "Tam DMN kataloğu kararı yok.",
    "hukum": "A/B/T hüküm derlemesi kararı yok.",
    "sablon_12b": "12b Logo kod şablonu kararı yok.",
}


def kapat(kod: str) -> None:
    neden = KARAR.get(kod)
    if not neden:
        raise MdormError("KAPALI", "Bu dış kapı tanımlı değil.", 403)
    raise MdormError("KAPALI", neden, 403)
