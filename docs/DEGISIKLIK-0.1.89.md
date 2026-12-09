# MDORM 0.1.89.dev0 değişiklik notu

DEV dilimidir. Canlı çağrı yoktur. 0.1.88 durur. Yeni göç dosyası yoktur.

- Yerinde yükseltme, göçten önce kurulum sanal ortamına `deploy/wheelhouse` üzerinden `pip --no-index --find-links` uygular ve her `mdorm` modülünü kurulum python'u ile açar. Eksik dağıtımda göç başlamaz.
- `mdorm.roots` paket kökünden okunur. Uygulama `PYTHONPATH` değeri kurulum köküdür.
- Eklenen kaplama dizini yoksa silme tamamdır. Geri alma ikinci denemede de biter ve veritabanı yedeğine geçer.
- Çalışan kurulum kümesinde `pg_ctl start` çağrılmaz.
- `Kurtar-Bolunme.ps1 -Mod Geri` 0003 yedeğini geri alır ve 0.1.3'ü başlatır. `-Mod Tamamla` kaplamayı, sanal ortamı ve yeni sürümü başlatır.
