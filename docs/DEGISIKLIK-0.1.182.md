# MDORM 0.1.182.dev0 değişiklikleri (30.12.2026)

Kullanıcı isteği: "Tüm bu bulgumuzu Nexus'ta ana veri kalitesinde gösterdiğimiz rakamlarla uyumlu olacak şekilde Venn diyagramlarıyla huni halinde gösterelim. Risk tarafında fraud.com'dan bulduğumuz iflas etmiş, kayyım atanmış, konkordato olan firmalar ve bizdeki carilerini de gösterelim."

- Yeni uç **GET /api/v1/kyb-ozeti** (yalnız okur, denetim kaydı yazmaz, 60 sn önbellek). İçerik:
  - **Huni:** iş ortağı, gerçek/tüzel, çalışan (195/196/335 kartlı gerçek kişi), müşteri (120 kartlı), VKN'li tüzel, fraud.com'da taranan, bulunan, bulunamayan, riskli.
  - **Kart sayıları:** Logo cari kartı (firma + kart tekil), gerçek/tüzel, müşteri, çalışan, riskli iş ortağına ait kart.
  - **Venn bölgeleri:** müşteri × tüzel × taranan (sekiz bölge, toplamı iş ortağı sayısı) ve riskli müşteri/değil.
  - **Riskli liste:** iş ortağı kodu, unvan, grup içi, müşteri mi, KYB bandı, skor, bayraklar, KYB durumu, RISK-KURAL-2 önerisi, Logo kartları (firma + kart kodu).
- Riskli tanımı: fraud.com'da bulunan ve süren risk bayrağı olan ya da bandı kritik/yüksek olan iş ortağı.
- Nexus okuyucu belirteci (NEXUS_KALITE_OKUYUCU) bu ucu da okur; başka her yol yine 403. Bu uç firma adı içerdiğinden kalite özetinden farklı olarak yalnız sayı değildir; Nexus'ta kimin göreceği Nexus ekran izniyle belirlenir.
- Göç yok.
