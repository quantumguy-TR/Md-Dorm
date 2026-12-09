# MDORM 0.1.88.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya 88 madde kabulü değildir. Head paket içindeki Alembic betiklerinden okunur; şu an `0026_butce_satir`. Canlı çağrı yoktur.

0.1.87 durur. Bu paket yalnız yetki daraltmasını ve çapraz sürüm fikstürünü düzeltir.

## Daraltma

Geri yüklenen şemada `to_regclass` ile bulunan ilişki vardır. Bölümlü `decision_trace` (`relkind` `p`) da buraya girer. Bir `GRANT` veya `REVOKE` ifadesinden yalnız olmayan tablonun adı çıkar. Kalan tabloların satırı durur. İfadedeki her tablo varsa dosya bayt bayt aynı kalır. Eski dosyadaki `decision_trace` bölüm döngüsü de uygulanır: her `decision_trace_*` bölümüne `SELECT` ve `INSERT` yazılır.

## Çapraz sürüm

Eski sunucular `tests/fixtures/eski/` altındaki paket arşivlerindedir. Test git istemez. Arşiv yoksa açık gerekçeyle atlanır. Teslim edilen zip arşivleri içerir; açılan paketten test çalışır.

## Bu konaktaki test

PostgreSQL `max_connections=100`. pwsh PATH'te. Göç veritabanı `mdorm_goc_079`. `/tmp/mdorm-venv` yoktur. Tam `pytest tests`, açılan zip üzerinden, çıkış 0: 353 geçti, 0 kaldı, 0 hata, 1 atlandı, 354 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`, RabbitMQ adresi yok. Atlama geçti sayılmaz.
