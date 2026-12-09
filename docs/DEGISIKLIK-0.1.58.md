# MDORM 0.1.58.dev0 değişiklik notu

0.1.57 kapsam incelemesinin kapanışıdır. DEV/testtir. Üretim, UAT ve 86 madde kabulü değildir. Yayın ve çekme isteği yoktur. Yeni göç yoktur. Canlı komut sırası 0.1.57 ile aynıdır. Head `0021_lokasyon` durur.

SKU, lokasyon, organizasyon, müşteri paketi ve ana veri oluşturma ile güncelleme `require_write_pair` kapısını kullanır. Yazılan her sektör/firma çifti, principal çiftlerinden biriyle tam eşleşir. Eksen kesişimi yetmez. Çapraz çift 403 döner.

Yerinde prova JSON'u ve `Yukselt-Canli.ps1` çıktısı, kapsamı boş kalan lokasyon ile organizasyon sayılarını ve kodlarını taşır. Kişi verisi yoktur. Bu kayıtları yalnız `tum` / `tum` görür. Atama `POST /v1/bos-kapsam/{tur}/{row_id}` ile açılır ve `POST /v1/approvals/{task_id}/decision` ile onaylanır. Yolu BT veya `tum` / `tum` kullanır. Açan onaylayamaz.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 238 geçti, 0 kaldı, 4 atlandı. Toplam 242. Atlananlar geçti sayılmaz: RabbitMQ laboratuvarı bu koşuda ayakta değil, PowerShell yok. 77/77 matrisi ve dört göz taraması geçti.
