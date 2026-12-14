# MDORM 0.1.170.dev0 değişiklikleri

Göç yok (baş `0081_kisi_kurum_bag`). Yalnız kalite özeti ucu (`GET /api/v1/kalite-ozeti`) değişir.

- Düzeltme: genel satırda her kalite boyutu artık yalnız o boyutun ölçüldüğü veri setlerinin satırlarına bölünür. Önce bütün satırlara bölünüyordu; güncellik yalnız finans verisinde ölçüldüğü hâlde 221 bin satıra bölündüğü için 99,9 görünüyordu (14.12.2026 ilk canlı ölçümde görüldü). Veri seti ve firma satırlarındaki değerler değişmez; genel puan birkaç ondalık değişir.
- Asıl kayıt sayıları: iş ortağı firma bağı (`party_company_link`) eklendi; ürün ağacı "güncel sürüm" (firma bağının gösterdiği başlıklar) ve "eski sürümler dahil" olarak ayrı verilir.
- Yanıt biçimi ve `surum: 1` aynıdır; Nexus tarafında değişiklik gerekmez.
