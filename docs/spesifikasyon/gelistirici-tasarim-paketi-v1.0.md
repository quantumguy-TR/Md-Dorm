# Nexus Anaveri ve Kural Motoru — Geliştirici Tasarım Paketi v1.0

Nov 8, 2026 · Geliştirici

## 0. Grok için okuma talimatı

Bu belge, Koyuncu Grup'un anaveri ve kural motoru katmanını (çalışma adı **MDORM**, Master Data & Operational Rules Manager) Grok'un sıfırdan yazması için bağlayıcı spesifikasyondur. Kabul ölçütü, 40 numaralı MDM Teknik Gereksinimler v0.3 belgesindeki 86 gereksinimdir; bu belge onları nasıl yazacağını söyler.

**Kapsam içi:** anaveri çekirdeği (altın kayıt, sürüm, yaşam döngüsü), kural motoru (`decide` servisi, kural yaşam döngüsü, sözleşme kuralları), onay iş akışı, veri kalitesi ve mükerrer eşleme, referans veri, denetim izi, Nexus ve Logo Tiger bağlantıları, entegrasyon omurgası (KEO) üzerindeki olay sözleşmeleri, yönetim arayüzü.

**Kapsam dışı:** sözleşme belgesinin taslak, müzakere, e-imza ve arşivi (CLM ürünü; MDM-I-017), ERP ve CRM'in kendisi, Nexus'un karar motoru, OT/SCADA katmanına yazma.

### Bağlayıcı kurallar (G-01…G-12)

| Kod | Kural |
| --- | --- |
| G-01 | Grok yalnız DEV ortamında ve sentetik veriyle çalışır. PROD sunucusuna, Logo canlı veritabanına ve gerçek kimlik bilgilerine erişmez. |
| G-02 | Her gereksinim kimliği (MDM-F-xxx, MDM-I-xxx, MDM-N-xxx) kodda, testte ve commit mesajında geçer. İzlenebilirlik tablosu otomatik üretilir. |
| G-03 | Kural ERP'ye, Logo'ya ya da Nexus'a kopyalanmaz. İşlem sistemleri kuralı yalnız `decide` API'siyle çağırır. |
| G-04 | Ana kayıt silinmez; yalnız durumu değişir (BRM18-006). Fiziksel silme yalnız KVKK imha akışında, tutanakla yapılır. |
| G-05 | Dört göz: kaydı ya da kuralı açan veya değiştiren kişi aynı kaydı onaylayamaz (BRM18-007, YK-03). |
| G-06 | Denetim izi ve karar izi salt eklemelidir, SHA-256 hash zinciriyle mühürlenir, günlük doğrulanır. |
| G-07 | Türkçe büyük/küçük harf (İ/ı) ve sıralama ICU `tr-TR` ile yapılır. Arayüz, hata mesajı ve log açıklaması Türkçedir. |
| G-08 | Nexus salt okurdur ve öyle kalır. MDORM'un Logo'ya yazması yalnız geçiş döneminde, ayrı yazma yetkili entegrasyon kullanıcısıyla ve ERP Komitesi onayıyla açılır. |
| G-09 | Bilinmeyen eşik, oran ve süre koda gömülmez; parametre kataloğunda (PRM-\*) zorunlu alan olarak tanımlanır. Varsayılan değer uydurulmaz. |
| G-10 | Her değişiklik testle, güncel OpenAPI tanımıyla ve geri alınabilir veritabanı göçüyle gelir. |
| G-11 | Hedef çalışma ortamı Windows Server 2022'dir; kod Linux'ta da çalışır. Kurulum paketleri sunucuda `C:\TEMP` klasöründen kurulur. |
| G-12 | Kişi adı kural ya da onay zincirine yazılmaz; unvan ve pozisyon kodu yazılır. |

### Nasıl okunur

Bölüm 1 bağlamı, 2 mimariyi, 3–5 MDORM'un içini, 6 Nexus ile sözleşmeyi, 7–8 entegrasyonu, 9 kod düzeyinde tanımları, 10 güvenliği verir. Bölüm 11 iş paketleri ve kabul ölçütleridir; Grok işe oradan başlar. Bölüm 12 açık kararları listeler: açık karara bağlı kod parametreyle yazılır, karar gelince yalnız değer değişir.

| Terim | Anlamı |
| --- | --- |
| MDORM | Anaveri + kural motoru yazılımı (bu belgenin konusu) |
| KEO | Koyuncu Entegrasyon Omurgası: olay yolu + bağlayıcılar + entegrasyon kataloğu |
| `decide` | İşlem anında kural çağrısı; tek uç, tüm sistemler için aynı sözleşme |
| Altın kayıt | Bir gerçek ya da tüzel kişinin, ürünün veya birimin grup genelindeki tek kaydı |
| Tip 1 / 2 / 3 | Değişiklik ve karar tipi: yapısal / onaylı / rutin (Karar İşletim Sistemi) |
| Gölge → Uyarı → Kesin | Kuralın devreye alma kipi (KD-08) |

## 1. Bağlam

MDORM, KycNext programında ERP'den bağımsız kontrol düzleminin yazılımıdır: altın kaydı tutar, kuralı tek yerden verir, her kararın izini saklar. ERP kararı Ocak–Mart 2027'de verilecek; MDORM bu kararı beklemeden Logo Tiger üzerinde gölge kipte çalışmaya başlar, hedef ERP geldiğinde aynı kurallarla ona bağlanır.

### 1.1 Tüzel kişilikler ve Logo firmaları

Grupta 21 şirket ve 7 tüzel kişilik, 400 beyaz yaka çalışan ve 160 Logo kullanıcısı vardır. Logo'daki aktif firmalar aşağıdadır. Proje kuralı gereği bu liste koyuncu.com ile teyit edilmelidir; site otomatik erişime kapalı olduğu için bu teyit yapılamadı (Bölüm 12, A-11).

| Logo firma | Unvan | Vergi dairesi | Not |
| --- | --- | --- | --- |
| 701 | Koyuncu Akaryakıt Otom. Tic. San. A.Ş. | Meram | Akaryakıt (01) |
| 702 | Koyuncu Nakliye Pazarlama ve Tic. A.Ş. | Meram | Tek firmada 9 iş kolu; ISO/IEC 27001 belgeli |
| 705 | İbrahim Koyuncu | Kadınhanı | Şahıs; akaryakıt |
| 707 | Koyuncu Motorlu Araçlar A.Ş. | Selçuk | Otomotiv (02) |
| 718 | Nox Madencilik Yatırım A.Ş. | Selçuk |  |
| 719 | KYNC Teknoloji Enerji A.Ş. | Meram | GES (11), Tarım (18) |
| 734 | Gasterm Madencilik San. ve Tic. A.Ş. | Meram |  |

Pasif firmalar (703, 704, 711, 716, 717, 737, 738, 742, 744), 2016 öncesi veritabanları (501–604) ve deneme şirketi (787) yalnız geçmiş eşlemesi için okunur. 700 raporlama şirketi ve 748 Koyuncu Germany Logo firma listesinde yoktur; konsolide rakamlar ayrı kaynak olarak işaretlenir.

### 1.2 Firma ≠ iş kolu

Logo'da tüzel kişilik (firma no) ile iş kolu (sektör) ayrı eksenlerdir. Sektör, hesap ve masraf merkezi kodunun ikinci parçasından okunur: `KEBİR.SEKTÖR.BİRİM.DEVAM`, örnek `760.04.0601.0000`. MDORM bu kuralı referans veri olarak taşır ve Nexus'un `logo_sektor.yaml` dosyasının yerini alır (Bölüm 6, N-09).

| Kod | Sektör | Logo firma | Nexus dikeyi |
| --- | --- | --- | --- |
| 01 | Akaryakıt | 701 / 705 | akaryakit |
| 02 | Otomotiv | 707 | otomotiv |
| 03 | Araç Muayene (45 birim; TÜVTÜRK alt yüklenici noktaları) | 702 | arac\_muayene |
| 04 | Tuz | 702 / 744 | kimya |
| 05 | Sıvı Tuz | 702 | kimya |
| 07 | Lojistik (teyit bekliyor) | 702 (muhtemel) |  |
| 09 | Araç Kiralama (Muhasebe teyidi bekliyor) | Muhasebe teyidi bekliyor |  |
| 10 | Mermer | 702 | mermer |
| 11 | GES | 702 / 719 | enerji |
| 13 | Sera | 702 | tarim |
| 14 | Klor Alkali | 702 | kimya |
| 16 | Sodyum Sülfat | 702 | kimya |
| 18 | Tarım | 719 | tarim |
| 90 | Merkez | tüm firmalar |  |

06, 08, 12, 15 ve 17 boştur. Grubun kendi araç muayene istasyonu yoktur; 03 kodlu birimler alt yüklenici olarak işletilen noktaların masraf merkezleridir. Nexus 1.15.1 cevabında (23 Kasım 2026) 07, 09 ve 90 için dikey boştur. 09 notu `Muhasebe teyidi bekliyor` dur. Geçerli dikeyler `kimya`, `otomotiv`, `arac_muayene`, `akaryakit`, `enerji`, `tarim`, `mermer` dir. Gölge ve kesinti kipi Nexus'ta yoktur; kip yalnız MDORM kuralındadır.

### 1.3 Bu tasarımı bağlayan program kararları

| Karar | İçerik | Kaynak |
| --- | --- | --- |
| Kontrol düzlemi ERP'den bağımsız | Kural ve anaveri ERP değişse de aynı kalır; ERP, CRM ve sektör sistemleri anaveriyi yazmayan, kuralı içinde taşımayan işlem motorlarıdır | 41, 45, 46 |
| Başlangıç yolu | MIN senaryosunun kontrol düzlemi paketiyle başla, ERP netleşince OPT'ye geç | 46 karar önerisi |
| Barındırma | MDM, kural motoru ve CRM için varsayılan Koyuncu veri merkezi; üretim verisi Türkiye'de | 76, ADR-7 |
| Ortamlar | DEV, TEST, PROD; UAT, TEST'in ikinci kopyası (aynı boyut); DR ayrı plan | 76 §9 |
| Bilgi güvenliği | ISO/IEC 27001 Koyuncu Nakliye'de belgeli; tek veri merkezi olduğu için kontroller tüm grup için geçerli | 76 K1 |
| Nexus platformu | Nexus 1.15.1, Windows Server 2022, `C:\Nexus`, Python, FastAPI, port 8800; Logo ve Sera'ya salt okur | 70, 03 |
| E-posta ve ortak disk | Tüm e-posta Google Workspace'te kalır; Z: ortak diski Google Workspace'e taşınır (8 Kasım) | Program kararı |
| Şimdiki karar | MDORM içeride, Grok ile yazılır; entegrasyon katmanında hazır ürün varsa konumlandırılır | Bu belge |

Son karar, 40 numaralı belgenin "tedarikçi seçimi sürüyor" durumunu değiştirir. 86 gereksinim geçerliliğini korur ve iç geliştirmenin kabul ölçütü olur; MDM-D (teslimat ve ticari) maddelerinin çoğu iç ekip için uyarlanır. "ERP içi mi, bağımsız mı" sorusu (45 açık karar 6) Veri Konseyi → Komite yolundan Tip 2 karar olarak kapatılmalıdır (Bölüm 12, A-01).

## 2. Hedef mimari

Beş katman vardır ve her veri türünün tek bir gerçek kaynağı bulunur: anaveri ve kural MDORM'da, işlem ERP'de, karar paketi Nexus'ta, sözleşme belgesi CLM portalında. Katmanlar birbirine yalnız API ve KEO olaylarıyla bağlanır; hiçbir katman diğerinin veritabanına yazmaz.

```mermaid
flowchart TB
  N["Nexus (KKDM): okur, önerir, izler"] -->|"API: okuma, öneri, kural talebi"| M
  subgraph M["MDORM · anaveri ve kural motoru"]
    m1[mdm-core]; m2[rules / decide]; m3[workflow]; m4[quality]; m5[refdata]; m6[contract-card]; m7[audit]; m8[Yönetim UI]
  end
  M -->|outbox olayları| K["KEO: RabbitMQ olay yolu · Camel rotaları · katalog"]
  K -->|"bağlayıcılar (okuma / yazma)"| S
  subgraph S["Kaynak ve işlem sistemleri"]
    s1[Logo Tiger]; s2[Logo HR]; s3[Sera Panel]; s4[e-Fatura]; s5[CLM portalı]; s6[Hedef ERP]; s7[Koyuncu CRM]; s8[MES / SCADA]
  end
  S -->|"decide (senkron API)"| M
  I["Kimlik ve gözlem: OIDC IdP, servis hesapları, SIEM"] -.- N & M & S
```

İşlem sistemleri kuralı `decide` ile doğrudan MDORM'dan alır; anaveri ve kural değişiklikleri outbox üzerinden KEO'ya, oradan Logo, ERP, CRM ve Nexus'a gider. Nexus'un onaylanan aksiyonları da KEO olayıdır.

### 2.1 Katmanlar

| Katman | Bileşenler | Sorumluluk |
| --- | --- | --- |
| 1. Kaynak ve işlem sistemleri | Logo Tiger (SQL Server 2014, firmalar 7xx), Logo HR (JHR), Sera Panel (MySQL), e-fatura entegratörü, sözleşme takip portalı, ileride hedef ERP, Koyuncu CRM, MES/SCADA | İşlemi kaydeder; anaveriyi MDORM'dan alır; işlem anında `decide` çağırır |
| 2. KEO entegrasyon omurgası | RabbitMQ (olay yolu), Apache Camel rotaları (bağlayıcılar), entegrasyon kataloğu | Olay taşır, dönüştürür, yeniden dener; iş kuralı içermez |
| 3. MDORM | `mdm-core`, `rules` (decide), `workflow` (onay), `quality` (kalite ve eşleme), `refdata`, `contract-card`, `audit`, yönetim arayüzü | Altın kayıt, kural deposu, onay, kalite skoru, karar izi |
| 4. Nexus (KKDM) | Karar paketi, SWOT ve En iyi / Optimum / En kötü senaryo, izleme kuralları, Asistan, Cockpit, Gemba | Okur, önerir, izler; MDORM'a kural talebi ve değişiklik önerisi açar |
| 5. Kimlik ve gözlem | OIDC kimlik sağlayıcı (Google Workspace ya da Entra ID; açık karar A-03), servis hesapları, merkezi log ve SIEM | Kimlik doğrulama, rol eşlemesi, izleme |

### 2.2 Gerçeğin kaynağı (system of record)

| Veri | Gerçeğin kaynağı | Diğerleri ne yapar |
| --- | --- | --- |
| İş ortağı altın kaydı (müşteri, tedarikçi, banka, kamu) | MDORM | Logo / ERP cari kartı bağlı kopyadır; CRM'den gelen değişiklik öneri kaydıdır, çakışmada MDORM kazanır (MDM-I-004) |
| Şirket cari kartı, stok kartı, masraf merkezi | Geçişte Logo, sonra hedef ERP | MDORM'dan beslenir; MDORM çapraz referansı tutar |
| Ürün: temel ürün, ambalaj, SKU, kategori | MDORM | ERP malzeme kartı SKU'dan üretilir |
| Organizasyon birimi (ORG-nnnnnn, dört eksen) | MDORM | İK sistemi pozisyonu, ERP masraf merkezini alır |
| Kural, karar tablosu, parametre (PRM-\*) | MDORM | Kimse kopyalamaz; `decide` çağırır ya da sürüm etiketiyle önbelleğe alır |
| Sözleşme ana kartı ve hüküm↔kural bağı | MDORM | Belge CLM portalında kalır; kart belgeye referans tutar |
| Fatura, sipariş, ödeme, stok hareketi | Logo / hedef ERP | MDORM ve Nexus okur |
| KPI, bulgu kartı, karar paketi, senaryo | Nexus | MDORM, karar paketinin kimliğini kural talebinde taşır |
| Tesis telemetrisi, duruş, üretim sayımı | MES / historian | Nexus Gemba okur; MDORM yalnız ekipman anaverisini tutar (ileride) |
| E-fatura belgesi (UBL-TR 1.2) | Entegratör ve GİB | MDORM taraf verisini çıkarır, eşler |

### 2.3 Dağıtım

Üç sanal makine Koyuncu veri merkezinde başlangıç için yeterlidir. Sayılar MDM-N-008 kapasite varsayımına (≥ 1 milyon altın kayıt, ≥ 10 milyon sürüm satırı, 100 eş zamanlı kullanıcı) göre ilk tahmindir; BT boyutlandırmayı Veri Hazırlık Faz 1 taban ölçümüyle kesinleştirir.

| Sunucu | İçerik | İlk boyut (her ortam) |
| --- | --- | --- |
| `mdorm-app` | MDORM API, işçiler, yönetim arayüzü | 8 vCPU, 16 GB RAM, 100 GB |
| `mdorm-db` | PostgreSQL 16+ (ICU, `pg_trgm`, `unaccent`) | 8 vCPU, 32 GB RAM, 500 GB SSD |
| `keo` | RabbitMQ 4.x, Apache Camel rotaları, katalog servisi | 4 vCPU, 16 GB RAM, 200 GB |

Ortamlar DEV, TEST, UAT (TEST kopyası) ve PROD'dur. Nexus ayrı sunucusunda kalır. DR, bulut / yerinde dağılım kararından sonra planlanır (76 K8).

## 3. Anaveri alan modeli

MDORM bir çok alanlı modeldir: her alan aynı ortak çekirdeği (kimlik, durum, sürüm, geçerlilik, kapsam, veri sınıfı) paylaşır, alana özgü öznitelikler konfigürasyonla eklenir (MDM-F-001). Ana Veri Yapısı v2'deki 13 alanın listesi bu oturuma gelmedi; aşağıdaki alanlar 40, 44, 57, 65, 67 ve 75 numaralı belgelerden derlendi ve Grok'a verilmeden önce o listeyle eşlenmelidir (A-12).

### 3.1 Ortak çekirdek (tüm alanlar)

| Alan | Tip | Kural |
| --- | --- | --- |
| `id` | ULID | Anlamsız, kalıcı, yeniden kullanılmaz. İnsan okur kodu ayrı alanda (ör. `BP-0000123`, `ORG-000118`) |
| `status` | enum | `TASLAK`, `ONAY_BEKLIYOR`, `AKTIF`, `BLOKE`, `PASIF`, `ARSIV` (MDM-F-021). Silme yok |
| `version` | int | Her onaylı değişiklik +1; tam anlık görüntü `entity_version` tablosunda |
| `valid_from`, `valid_to` | tarih | İş geçerliliği (tarih etkin). Kayıt zamanı ayrıca `recorded_at` ile tutulur: zaman noktası sorgusu ikisini birlikte kullanır (MDM-F-020) |
| `source` | enum | `KULLANICI`, `API`, `DIS_KAYNAK`, `GOC`, `NEXUS_ONERI` |
| `data_class` | enum | `ACIK`, `IC`, `GIZLI`, `KISISEL` (MDM-F-023) |
| `scope` | dizi | Kaydı kullanabilecek firma no ve sektör kodları (kullanım kapsamı, EWC-18 adım 5) |
| `critical_fields` | meta | Alan kartında kritik işaretli alanlar; değişimi yeniden onay tetikler (MDM-F-018) |

### 3.2 Alanlar

| Alan | Anahtar | Temel öznitelikler | Gereksinim |
| --- | --- | --- | --- |
| İş ortağı (party) | Resmi kimlik: VKN, TCKN, MERSİS; yabancıda ülke + yerel vergi no | Unvan (ham ve normalize), roller, adresler, iletişim, e-belge profili, risk sınıfı, şirket bağlantıları | F-002…F-004 |
| Rol | party + rol tipi | `MUSTERI` (satış org., ödeme koşulu, kredi limiti bağı, segment A–D), `TEDARIKCI` (satınalma org., kategori, kalite sınıfı, Kraljic segmenti), `LOJISTIK`, `BANKA`, `KAMU` | F-004 |
| Şirket bağlantısı (xref) | party + firma no + sektör | Logo cari kodu ve `LOGICALREF`, kullanım kapsamı, durum (bloke / pasif) | F-003, I-003 |
| Banka hesabı | IBAN | Sahip party, para birimi, bağımsız teyit kaydı (kanal, kişi, tarih); teyitsiz hesap etkinleşmez | F-019 |
| Temel ürün | Ürün kodu | Teknik veri, birimler ve dönüşümler, tehlikeli madde sınıfı ve UN no, GTİP, raf ömrü, belge bağı, reçete (BOM) referansı | F-005, F-007 |
| Ambalaj | Ambalaj malzeme kodu | Tek malzeme kartı (satınalma kategorisi 02), ağırlık, tip | F-005 |
| SKU (satılabilir birim) | Kuralla türetilir: temel ürün × ambalaj | GTIN (GS1, STD-038), satış birimi; elle kod verilmez | F-005 |
| Müşteri-ambalaj spesifikasyonu | party + SKU | Müşteri ya da marka adı taşıyan ambalajlar ürün koduna değil bu kayda gider (67 T-05) | F-005 |
| Kategori | 4 seviyeli ağaç | Seviye 1–3 grup ortak, 4 iş koluna özgü; atama zorunlu ve sürümlü | F-006 |
| Organizasyon birimi | `ORG-nnnnnn` | Dört eksen: yönetsel (üst birim, kademe, pozisyon, fonksiyon), yasal (tüzel kişilik), finansal (kâr merkezi, masraf merkezi, bütçe kodu, dağıtım anahtarı), fiziksel (şube, tesis, depo, lokasyon); öncül / ardıl | F-008, F-009 |
| Logo yapı eşlemesi | ORG + firma no | İşyeri, bölüm, fabrika, ambar, masraf merkezi kodu | F-028, I-003 |
| Sektör / İş Alanı | Sektör kodu (01…90), `BAxx` | Firma–sektör eşlemesi, Nexus dikeyi, birim listesi | 65, 75 |
| Lokasyon | Lokasyon kodu | İl, ilçe, mahalle, cadde, bina, posta kodu ayrı alanlarda; koordinat; UAVT isteğe bağlı | F-030 |
| Araç (otomotiv) | VIN | Marka başına tek stok kartı + VIN; tarihli sahiplik; açık güvenlik kampanyası bayrağı | 44 OTO-03 |
| Sözleşme ana kartı | Sözleşme no | Taraflar (altın kayda bağlı), tür (CT, 28 tür), tüzel kişilik ve birim, başlangıç / bitiş, kritik tarih takvimi, yükümlülükler, teminat bağı, belge referansı | F-029 |
| Sözleşme hükmü | Sözleşme + madde | Madde tipi (CL, 67 madde), madde no, metin alıntısının SHA-256'sı, belge sürümü, kural bağı | F-033 |
| Belge / sertifika (BLG) | Belge no | Konu (party, ekipman, araç, kişi, şube), standart, geçerlilik başlangıç / bitiş | 57, 57c |
| Referans veri | Liste kodu + değer kodu | Sürümlü kod listeleri: ülke, il / ilçe, NACE Rev.2, para birimi, ödeme koşulu, birim, kademe, fonksiyon, CT, CL | F-010 |
| Hesap planı (TO-BE) | Grup hesap kodu | TDHP kebiri + grup alt hesabı; 11 boyut (şirket, İş Alanı, kâr ve masraf merkezi, fonksiyon alanı, karşı grup şirketi, proje, varlık, kalite kategorisi Q1–Q4, satınalma kategorisi + Kraljic, düzeltme neden kodu) | 75 |

### 3.3 Kodlama ve doğrulama kuralları

- **Masraf merkezi çözümü.** `KEBİR.SEKTÖR.BİRİM.DEVAM`; gider hesabı = masraf merkezinin ilk 11 hanesi + hizmet kartı (`760.04.0601.20.001.005`); diğer hesaplar `KEBİR.SEKTÖR.BİRİM.DÖVİZ.DEVAM` (01 = TL). Sektör T-SQL'de `SUBSTRING(CODE,5,2)` ile okunur. MDORM bunu `refdata.parse_account_code()` olarak verir.
- **TCKN.** 11 hane, ilk hane 0 değil; 10. hane = ((1, 3, 5, 7, 9. haneler toplamı × 7) − (2, 4, 6, 8. haneler toplamı)) mod 10; 11. hane = ilk 10 hane toplamı mod 10.
- **VKN.** 10 hane. i = 1…9 için t = (dᵢ + 10 − i) mod 10; t = 9 ise v = 9, değilse v = (t × 2⁽¹⁰⁻ⁱ⁾) mod 9; kontrol hanesi = (10 − (Σv mod 10)) mod 10. Her iki algoritma, Hukuk ya da Muhasebe'den alınacak gerçek test vektörleriyle doğrulanır; gerçek numara koda ve teste yazılmaz.
- **IBAN.** ISO 13616 mod-97 kontrolü; TR için 26 karakter.
- **SKU türetme.** SKU = temel ürün kodu + ambalaj kodu kuralı (karar tablosu `DT-SKU-01`). Tuzun bugünkü 8 seviyeli akıllı kod anahtarı (409 ambalaj kodu) göçte özniteliklere açılır: numara, işlem, anticake, iyot, renk, ambalaj ayrı alanlardır; temizlik listesi `67b`'dir.
- **Unvan normalizasyonu (eşleme için).** `tr-TR` büyük harf; noktalama ve fazla boşluk atılır; hukuki ekler kanonik kısaltmaya çevrilir (ANONİM ŞİRKETİ → AŞ, LİMİTED ŞİRKETİ / LTD. ŞTİ. → LTDŞTİ, SANAYİ VE TİCARET → SANTİC); şube eki ve başa yazılmış cari kodu ayrılır. Ham unvan her zaman saklanır.
- **Grup içi taraf.** Bir party'nin VKN'si 7 grup tüzel kişiliğinden biriyse `grup_ici = true` olur; konsolide eliminasyon ve iki taraf kuralı buna dayanır.
- **Türkiye içi alım.** Türkiye'deki grup şirketinin Türkiye'deki bir firmadan alımı ithalat sayılmaz; ithalat bayrağı yalnız tedarikçinin ülke kodu TR dışıysa ya da gümrük beyannamesi varsa konur (Nexus ekran kuralı, 26 Ekim).

## 4. Yaşam döngüsü ve yönetişim

Her anaveri değişikliği tek kapıdan girer: değişiklik talebi → kural kontrolü → tip ve kritik alan yönlendirmesi → dört göz onayı → sürümlü yazım → olay yayını. Doğrudan tablo güncellemesi yoktur; API dahil her yol `change_request` nesnesinden geçer.

### 4.1 Durum geçişleri

| Geçiş | Kim | Koşul |
| --- | --- | --- |
| — → `TASLAK` | Talep eden, API, dış kaynak önerisi, Nexus önerisi | Giriş kuralları çalıştı (MDM-F-013) |
| `TASLAK` → `ONAY_BEKLIYOR` | Veri sorumlusu | Zorunlu alanlar tam, mükerrer taraması temiz ya da gerekçeli |
| `ONAY_BEKLIYOR` → `AKTIF` | Bağımsız kontrol (Ana Veri Birimi) + gerekiyorsa alan sahibi | Dört göz; banka hesabında teyit kaydı var |
| `ONAY_BEKLIYOR` → `TASLAK` | Kontrol eden | Gerekçeli iade |
| `AKTIF` ↔ `BLOKE` | Alan sahibi ya da kural sonucu (tasfiye, risk) | Sipariş ve ödeme bloğu ayrı bayraklardır |
| `AKTIF` → `PASIF` | Alan sahibi onayı | Hareketsizlik (PRM-MDM-02) ve açık işlem kontrolü temiz (BRM18-016) |
| `PASIF` → `ARSIV` | Veri platform sahibi | Saklama süresi kuralı |
| Birleştirme / ayırma | Ana Veri Birimi | Kaynak kayıtlar pasif, çapraz referans korunur; ayırma sürüm geçmişinden yapılır (MDM-F-016) |

Değişiklik tipi yönlendirmeyi belirler: **Tip 1** (yeni alan, hiyerarşi değişikliği, grup KPI) Veri Konseyi → Komite → İcra Kurulu; **Tip 2** alan sahibi onayı; **Tip 3** rutin alan, kuraldan geçerek kaynak etiketiyle otomatik. Tip, parasal limite değil geri alınabilirlik ve etki alanına göre belirlenir.

### 4.2 Kesin engeller ve kontroller (Grup Finans PR-18 / BRM-18)

| Kod | Kural | MDORM davranışı |
| --- | --- | --- |
| BRM18-002 | Aynı resmi kimlikle ikinci altın kayıt | Veritabanı katı tekil indeks + API'de gerekçeli ret |
| BRM18-003 | E-posta, telefon ya da sözlü talimatla hesap değişikliği | Talep kanalı alanı zorunlu; bu kanallar banka alanında reddedilir |
| BRM18-004 / 011 | Banka hesabı bağımsız teyit olmadan etkinleşmez | Teyit kaydı (kanal, kişi, tarih) zorunlu; talepteki iletişim bilgisi teyit kanalı olamaz |
| BRM18-006 | Ana kayıt silinmez | `DELETE` yetkisi uygulama kullanıcısında yok; yalnız durum değişir |
| BRM18-007 | Kaydı açan kontrol edemez | Onay görevi, talep eden ve son değiştiren dışında birine atanır |
| BRM18-008 | Hesabı değiştiren o lehtara ödemede rol alamaz | `sod.signal` olayı ERP yetki eşlemesine gider |
| BRM18-009 / 012 | Kritik alan değişikliği bekleyen onayları geçersiz kılar | `party.critical_changed` olayı; aboneler bekleyen ödemeyi yeniden kontrole alır |
| BRM18-013 | Değişiklik sonrası ilk ödemeler işaretlenir | Süre PRM-PAY-04 |
| BRM18-022 | Göçte teyitsiz aktarılan banka hesabı | Son ödeme dönemi kuralı PRM-MDM-04 |
| BRM18-005 / 017 | Anaveri birimi kullanıcısına ödeme yetkisi verilmez | ERP yetki matrisiyle çakışma taraması (gece) |

### 4.3 Roller

| Rol | Kim (öneri, 51 ve 40'tan) | MDORM yetkisi |
| --- | --- | --- |
| Veri sponsoru | İcra Kurulu üyesi | Tip 1 kararını görür |
| Alan sahibi (Data Owner) | Alan başına isimli yönetici (ÖK-c atamaları) | Tip 2 onay, kalite eşiği, alan kartı |
| Veri sorumlusu | Birimin Merkez Uzmanı (anahtar kullanıcı) | Talep açar, düzeltir |
| Ana Veri Birimi | Merkez, bağımsız kontrol | Dört göz kontrolü, birleştirme |
| Kural sahibi | İş sahibi (ör. Finans, Hukuk, Kalite) | Kural taslak ve onayı (yazan onaylayamaz) |
| Bağımsız gözden geçiren | Finans kurallarında İç Kontrol (açık karar A-08) | Kural yayın onayı |
| Hukuk onayı | Hukuk Müşavirliği | Sözleşme kaynaklı kurallarda Kapı 1 |
| Veri Konseyi | Aylık | Tip 1 hazırlığı, kalite karnesi |
| Veri platform sahibi | Veri ve Kurumsal Çözümler Müdürlüğü | Konfigürasyon, entegrasyon kataloğu |
| KVKK sorumlusu | Hukuk | Kişisel alan erişim logu, imha onayı |
| İç Denetim | — | Her şeyi okur, hiçbir şeyi değiştirmez |
| BT yöneticisi | BT Grup Müdürlüğü | Platformu işletir; iş verisini görmez |

### 4.4 Veri kalitesi

Kalite kuralları altı boyuttadır: tamlık, teklik, doğruluk, tutarlılık, güncellik, geçerlilik. Alan skoru 0–100 ağırlıklı ortalamadır: tamlık ve teklik %25'er, diğerleri %12,5'er; 90 üstü yeşil, 75–90 sarı, altı kırmızı (MDM-F-012). Ağırlık ve eşikler parametredir.

1. Giriş anında kurallar senkron çalışır, p95 ≤ 500 ms (MDM-F-013, N-007).
2. Gece taraması ihlali istisna listesine yazar ve sorun kaydı açar: açık → atandı → düzeltildi → doğrulandı → kapalı; SLA ve eskalasyon parametre (MDM-F-014).
3. Kök neden sınıfı zorunludur: veri, kural, süreç, erişim (KD-06).
4. Skor `GET /v1/quality/trust` ile Nexus'a "veri güveni" olarak verilir; kırmızı alan karar notunda belirsizlik olarak görünür (MDM-F-027, I-015).
5. Mükerrer eşleme deterministik (resmi kimlik) ve bulanık (unvan, adres, telefon, IBAN) birlikte çalışır. İki eşik (otomatik öneri, inceleme) parametredir ve PoC-1'de e-fatura unvan listesiyle ayarlanır; "mükerrer değil" kararı saklanır (MDM-F-015).

### 4.5 KVKK ve veri sınıfı

- Dört sınıf: Açık, İç, Gizli, Kişisel. Gizli ve Kişisel sınıfta her erişim ayrı loglanır; TCKN, telefon, e-posta, IBAN rol yoksa maskelenir.
- İş kolu izolasyonu varsayılan: sektör kullanıcısı yalnız kendi sektörünün kapsamındaki kaydı görür; grup rolleri çapraz görür (Logo GENEL YETKİ işleyişiyle aynı).
- Saklama süresi alan kartındadır; süre dolunca imha ya da anonimleştirme akışı çalışır ve imha tutanağı üretilir. İlgili kişi başvurusu 30 günde cevaplanır (MDM-F-022).
- Karar izinin 10 yıllık saklaması (TTK m.82, VUK) ile KVKK imhası çatışırsa iz kaydındaki kişisel alanlar takma adla değiştirilir, iz silinmez (açık karar A-09).
- Nexus'un KVKK kararları MDORM'da da geçerlidir: kişisel kullanıcı klasörleri ve anahtar kullanıcı aday formları anaveriye alınmaz; İK verisi MDORM'da yalnız pozisyon ve unvan düzeyinde tutulur.

### 4.6 Süreç haritası eşlemesi

| BPMN (40b, 45b) | MDORM modülü |
| --- | --- |
| MDM-01 alan tanımlama, KD-01 yönetişim | `mdm-core` alan kartı, `workflow` Tip 1 yolu |
| MDM-02 iş ortağı, MDM-03 değişiklik, KD-02 | `mdm-core` + `workflow` + `quality` |
| MDM-04 ürün, MDM-05 organizasyon | `mdm-core` (ürün, org) + `refdata` |
| MDM-06 kalite, KD-06 kontrol izleme | `quality` |
| MDM-07 mükerrer | `quality.matching` |
| MDM-08 dış kaynak | `connectors` (MERSİS, GİB, KPS, e-fatura) |
| MDM-09 yaşam döngüsü, KD-07 erişim ve KVKK | `mdm-core` + `audit` |
| MDM-10 referans veri ve kural, KD-03 kural yaşam döngüsü | `refdata` + `rules` |
| MDM-11 sözleşme → kural | `contract-card` + `rules` |
| KD-04 işlem anında karar, KD-08 kademeli devreye alma | `rules.decide` |
| KD-05 Nexus karar paketi → yürütme | Bölüm 6 |

## 5. Kural motoru

Kural motoru tüm işlem sistemlerinin ortak karar servisidir: ERP, CRM, e-fatura kontrolü, Excel şablonları ve Nexus aynı `decide` ucunu çağırır, aynı girdiye aynı sürümle aynı sonucu alır (MDM-F-031). Değerlendirme çekirdeği olarak GoRules **zen-engine** (MIT lisanslı, Rust çekirdekli, Python bağlamalı) gömülü kullanılır; kural deposu, yaşam döngüsü, iz ve yönetişim MDORM'un kendi kodudur.

### 5.1 Kavramlar

| Kavram | Tanım |
| --- | --- |
| Kural ailesi | Kuralların işlevsel grubu: R1–R10 (41a kataloğu), R11–R13 (otomotiv: KVKK aktarımı, araç, açık kampanya), R-Q01…Q15 (kalite ve uyum), R-HSP-01…13 ve R-KAL-01…07 (hesap planı, kalite maliyeti), CLM (sözleşme) |
| Karar anahtarı | `decision_key`: çağrının sorduğu karar, ör. `FATURA_ONAY`, `SIPARIS_KREDI`, `ODEME_LISTESI`, `PARTY_GIRIS`, `SEVKIYAT_ADR` |
| Olay sınıfı | `fatura`, `odeme`, `siparis`, `sevkiyat`, `hakedis`, `teslim_kabul`, `fiyat_guncelleme`, `fesih`, `sozlesme_kaydi`, `varlik_kaydi`, `termin`, `belge`, `takvim`, `diger` (69) |
| Kural sürümü | Değişmez nesne: koşul grafiği (JDM), kapsam, sonuç, kip, yürürlük. Yayından sonra düzenlenmez; yeni sürüm açılır |
| Parametre | `PRM-*` kodlu, sürümlü, tarihli değer; işlem ekranından değiştirilemez (EWC18-C018) |
| Kural seti sürümü | Yayındaki tüm sürümlerin anlık etiketi (`rs-2026-11-20.3`); istemci önbelleği bunu taşır |

### 5.2 Sonuç türleri ve birleştirme

Bir çağrı birden çok kurala takılabilir; dönen tek sonuç en ağır olanıdır. Sıra: `KESIN_ENGEL` > `UST_YETKI` > `YENIDEN_ONAY` > `ISTISNA_RAPORU` > `UYARI` > `KONTROL` > `TEMIZ`. `KONTROL`, B seviyesi sözleşme kurallarının kontrol listesine düşmesidir; işlemi durdurmaz. Gerekli alan gelmediyse sonuç `BILGI_EKSIK` olur ve yanlış alarm üretilmez (69).

Çelişen kurallarda öncelik katmanı uygulanır: sözleşme > iş kolu politikası > grup politikası (konfigüre edilir). Çözümsüz çelişki yayını engeller (MDM-F-034).

### 5.3 Kural nesnesi (JSON şeması özeti)

```json
{
  "rule_id": "R-Q02-001",
  "version": 3,
  "family": "R-Q02",
  "title": "ADR geçerli değilse tehlikeli madde sevkiyatı engellenir",
  "decision_key": "SEVKIYAT_ADR",
  "event": "sevkiyat",
  "owner": {"position_code": "POZ-KIMYA-KALITE-01"},
  "source": {"type": "MEVZUAT", "ref": "ADR 2025", "clause": null, "quote_sha256": null, "doc_version": null},
  "scope": {"firma": ["702"], "sektor": ["04", "05", "14", "16"], "birim": []},
  "layer": "GRUP",
  "inputs": ["arac.adr_gecerli", "surucu.src5_gecerli", "urun.un_no"],
  "graph": {"$ref": "jdm/R-Q02-001-v3.json"},
  "outcome": "KESIN_ENGEL",
  "mode": "GOLGE",
  "fail_policy": "CLOSED",
  "valid_from": "2027-01-04", "valid_to": null,
  "status": "YAYINDA",
  "approvals": [{"role": "KURAL_SAHIBI", "by": "u-123", "at": "..."}, {"role": "BAGIMSIZ_GOZDEN_GECIREN", "by": "u-456", "at": "..."}],
  "tests": ["tc/R-Q02-001/*.json"],
  "simulation_ref": "sim-2026-11-18-0042",
  "visibility": "STANDART"
}
```

Kurallar: `source.type` ∈ {`POLITIKA`, `SOZLESME`, `MEVZUAT`, `YONETISIM_KARARI`, `KKDM_ONERISI`}. `SOZLESME` ise `clause`, `quote_sha256` ve `doc_version` zorunludur. `visibility = SOZLESME_YETKILI` olan kurallar ve sonuçları yalnız sözleşme yetkilisi altı kişiye görünür (69). `owner` kişi değil pozisyon kodudur (G-12).

### 5.4 Değerlendirme

- **Çekirdek.** zen-engine JDM grafiği: karar tablosu, ifade, switch ve alt karar düğümleri. **Function (JavaScript) düğümü yasaktır**: belirlenimcilik ve güvenlik için yayın doğrulayıcısı bu düğümü reddeder.
- **DMN uyumu.** DMN 1.x karar tablosu içe ve dışa aktarılır (MDM-F-011). zen-engine `first` ve `collect` vuruş politikalarını destekler; dönüştürücü `UNIQUE` için yayında çakışma testi yapar ve `first` olarak çalıştırır, `PRIORITY` için satırları çıktı önceliğine göre sıralayıp `first` kullanır. Desteklenmeyen DMN öğesi içe aktarımda açık hata verir.
- **Okunabilir metin.** Her kuralın otomatik üretilen Türkçe cümlesi vardır ("Şu işlemde, şu koşulda, şu sonuç"); iş kullanıcısı bunu onaylar.
- **Performans.** Senkron p95 ≤ 300 ms, toplu ≥ 10.000 çağrı / dakika (MDM-I-018). Derlenmiş grafikler bellekte, kural seti sürümüyle anahtarlanır.
- **Kesinti.** İstemci SDK'si son geçerli kural seti sürümünü yerel olarak tutar. Servis yoksa: `fail_policy = CLOSED` ailelerde işlem bekler, `OPEN` ailelerde işlem geçer ve `CEVRIMDISI` iziyle sonra senkronlanır. Hangi ailenin kapalı olduğu ERP Komitesi kararıdır (YK-09, açık karar A-05); karar gelene kadar her aile için alan zorunludur ve varsayılan atanmaz.

### 5.5 Yaşam döngüsü (KD-03, MDM-10, MDM-11)

1. **Talep.** Dört kaynak: mevzuat, sözleşme, yönetişim kararı, KKDM önerisi. Talep, kaynak bağlantısını taşımadan açılmaz.
2. **Taslak.** Kural sahibi grafiği ya da karar tablosunu yazar, örnek vakaları (en az bir geçen, bir takılan, bir sınır vakası) ekler.
3. **Test.** Örnek vakalar, tamlık, çakışma ve geriye etki.
4. **Simülasyon.** Son 12 ayın işlemleri Logo replikası üzerinde: "bu kural geçen ay hangi faturaları engellerdi" raporu. Kanıt olmadan yayın yoktur (YK-04).
5. **Çelişki ve kapsama.** Aynı taraf, ürün ya da birimde aynı dönemde çakışan kural; kuralı olmayan işlem raporu.
6. **Onay.** Kural sahibi + bağımsız gözden geçiren; sözleşme kuralında ayrıca Hukuk. Yazan onaylayamaz (YK-03).
7. **Yayın.** Tarihli yürürlük; `rule.published` olayı ve yeni kural seti sürümü. Canlıda A/B yoktur.
8. **Kip yükseltme (KD-08).** Gölge (işlemi etkilemez, ölçer) → Uyarı → Kesin. Yükseltme ERP Komitesi kararıyla yapılır; ölçüm penceresi ve yanlış engel eşiği parametredir (YK-10, açık karar A-06).
9. **Geri alma.** Hatalı sürüm tek adımda önceki sürüme döner; geri alma da onaylı ve izlidir.
10. **Emeklilik.** Sözleşme bitince ya da feshedilince kural tarihli kalkar; `rule.retired` olayı ERP'ye ve Nexus'a gider.

Yalnız sürüm paketiyle ortamlar arası taşınır (DEV → TEST → UAT → PROD); canlıda elle değişiklik yoktur (MDM-N-020).

### 5.6 Sözleşme → kural derlemesi

Nexus'taki sözleşme kütüğü 1.844 kural taslağı taşır: A (çalıştırılabilir) 52, B (kontrollü) 1.306, T (takvim) 486. MDORM bunları aşağıdaki gibi alır; kütük Nexus'ta kalmaz, MDORM'a taşınır (N-06).

| Seviye | MDORM karşılığı | Sonuç |
| --- | --- | --- |
| A | Olay + güvenli koşul ifadesi: tek tutar eşiği, kümülatif tavan, tarih eşiği, kapalı sözlükten tek belge yokluğu | Kesin Engel / Yeniden Onay / Uyarı / İstisna |
| B | Olay eşleşir, koşulu insan yorumlar; ilgili şart ve kaynak madde işlem sırasında gösterilir | `KONTROL` |
| T | Takvim olayı ve hatırlatma; alıcı pozisyon kodu zorunlu | Takvim görevi |

İki kapı: **Kapı 1 Hukuk onayı** (onay, hüküm metninin özetine bağlıdır; metin değişirse onay düşer) ve **Kapı 2 yürürlük** (sözleşme yürürlükte, 90 gün içinde bitiyor, süresiz ya da otomatik uzamış). Karşı taraf eşlemesi bugün ad benzerliğiyle (Jaccard ≥ 0,34) yapılıyor; MDORM'da taraf, altın kayıt kimliğiyle bağlanır ve benzerlik yalnız göç önerisinde kullanılır.

### 5.7 Onay zincirleri (Logo Yetki Matrisleri, "Nexus anayasası")

Fatura onay limitleri `DT-ONAY-ZINCIRI` karar tablosudur. Girdi: sektör, masraf merkezi özel kodu, fatura toplamı (TL); çıktı: sıralı unvan listesi. Dört desen desteklenir.

| Desen | Örnek | Davranış |
| --- | --- | --- |
| Eşikli zincir | Sıvı Tuz: Üretim Yöneticisi → >10.000 Kimya GM → >200.000 Sanayi ve Enerji GB | Tutar eşiği aşıldıkça kademe eklenir |
| Eşiksiz zincir | Tuz-FF: Yurt İçi Satış Md. → GM → GB, her faturada üç imza | Tutar bazlı istisna raporu bu deseni ayrıca yakalar |
| İki fazlı | Tuz, Otomotiv: 1. faz masraf merkezi özel koduna göre limitsiz sorumlu, 2. faz tutara göre | İki tablo zincirlenir |
| Merkez üzerinden | Otomotiv – Rent a Car: Satınalma ve İdari İşler → Merkez Satınalma ve İdari İşler Grup Md. → >150.000 Otomotiv GB | Zincir sektör dışına çıkabilir |

GES satırında unvan tanımlı değil ve üst limit yok; Klor Alkali ve Tuz zincirlerinde eski genel müdür adları geçiyor. Bu satırlar yayın öncesi Muhasebe teyidi ister (A-13). Dönem kilidi de kuraldır: sektörler izleyen ayın 10'una kadar kayıt girer; sonrası kilitli, istisnayı Muhasebe Grup Müdürü ve ERP Yetkilisi kişi bazlı ve günlük açar.

### 5.8 Başlangıç kütüphanesi

| Kural | Kaynak | Başlangıç kipi |
| --- | --- | --- |
| R8 anaveri tekilliği (aynı resmi kimlik) | BRM18-002, 45 pilot | Gölge → Kesin |
| R3 görevler ayrılığı (açan onaylayamaz; hesap değiştiren ödemede rol almaz) | BRM18-007/008, 45 pilot | Gölge |
| Fatura onay istisnası (Tuz pilotu, Logo Flow verisi) | 65 §5 | Gölge |
| Müşteri kredi limiti ve teminat kabul oranı (segment A açık hesap, B sınırlı, C teminatlı, D peşin; çek/senet kabul oranları parametre) | Merkez Finans Bilgi Notu, 90.FN.PRO-07 | Gölge |
| Ödeme listesi "yalnız eksiltme" (finans ve satınalma ekleyemez) | Ödemeler TO-BE (14 Mayıs 2026) | Gölge |
| R-Q02 tehlikeli madde sevkiyatı, R-Q05 ekipman geçerliliği, R-Q08 kimyasal ürün kartı, R-Q12 sera hasat kilidi | 57 §5 | Gölge |
| CL-14 ihtirazi kayıt, CL-36 kantar / irsaliye | 48, 42c | Gölge |
| 26 karar tablosu adayı ve Finans Parametre Kataloğu (PRM-\*) | D8 v0.6, EWC18-C018 | İçe aktarım (17'si boş) |

## 6. Nexus entegrasyon kuralları

Nexus okur, önerir ve izler; MDORM yazar, karar verir ve iz tutar. Nexus hiçbir anaveriyi, kuralı ya da işlemi doğrudan değiştirmez: onaylanan bir karar paketi MDORM'da kural talebine ve KEO'da aksiyon olayına dönüşür, hedef sistem işlemi açarken yine `decide` çağırır (YK-11).

```mermaid
flowchart LR
  subgraph NX[Nexus]
    n1["Karar paketi (SWOT, 3 senaryo)"] --> n2["Onay (3 hat, dört göz)"] --> n3["KPI kuralı (Nexus'ta kalır)"] --> n4["Bulgu kartı (KCI, sapma)"]
  end
  subgraph KH[KEO ve hedef sistem]
    k1["Aksiyon olayı (nexus.actions)"] --> k2["Hedef sistem (ERP, CRM, e-posta)"]
  end
  subgraph MD[MDORM]
    m1["Kural talebi (KKDM_ONERISI)"] --> m2["Simülasyon (test + 12 ay)"] --> m3["Onay ve yayın (yazan onaylamaz)"] --> m4["decide + iz (gölge → kesin)"]
  end
  n2 --> k1
  n2 --> m1
  k2 -->|decide çağrısı| m4
  m4 -->|karar izi| n4
  n4 -->|yeni karar döngüsü| n1
```

Onaylanan karar paketi iki yol açar: işlem kısıtı MDORM'da kural talebi olur ve onaydan geçmeden yürümez; aksiyon KEO olayı olur ve hedef sistem yine `decide` çağırır. Karar izi Nexus'a bulgu kartı olarak döner.

### 6.1 Kurallar (N-01…N-16)

| Kod | Kural | Yön ve kanal |
| --- | --- | --- |
| N-01 | Nexus altın kaydı, sürüm geçmişini ve referans veriyi yalnız okur. | Nexus → MDORM, `GET /v1/parties`, `/v1/products`, `/v1/org-units`, `/v1/refdata` |
| N-02 | Nexus'un anaveri düzeltmesi bir değişiklik önerisidir (`source = NEXUS_ONERI`); insan onayı olmadan yazılmaz. | Nexus → MDORM, `POST /v1/change-requests` |
| N-03 | Her Nexus göstergesi, kullandığı alanın veri güveni skorunu taşır. Kırmızı alana dayanan kritik girdi karar paketini "Karar hazır değil" kapısına düşürür. | Nexus → MDORM, `GET /v1/quality/trust` |
| N-04 | Onaylanan karar paketinin izleme kuralları MDORM'da **kural talebi** olarak açılır (`source.type = KKDM_ONERISI`, karar paketi kimliğiyle). Nexus kural yayınlayamaz; KD-03 yaşam döngüsü aynen işler. | Nexus → MDORM, `POST /v1/rule-requests` |
| N-05 | Nexus'un `config/rules.yaml` dinamik kuralları iki türdür. KPI izleme kuralı (DSO, çalışma sermayesi açığı, yoğunlaşma) Nexus'ta kalır, çünkü işleme değil göstergeye bakar. İşlem kuralı (fatura, ödeme, sipariş) MDORM'a taşınır. | Göç, bir kez |
| N-06 | Sözleşme kütüğü (`nexus/legal`, 1.844 taslak) MDORM'a taşınır; `POST /api/legal/olay` ucu yerine `decide` kullanılır. Geçişte Nexus ucu MDORM'a yönlendiren ince bir vekil olur. | Göç + vekil |
| N-07 | Onaylanan aksiyon dosya outbox'ı (`data/outbox/<hedef>/`) yerine KEO olayı olur: `nexus.action.approved`. Her olay karar paketi kimliği, onay hatları (yönetsel, fonksiyonel, icra) ve hedef sistemi taşır. Bir kişi iki hattı imzalayamaz. | Nexus → KEO exchange `nexus.actions` |
| N-08 | Hedef sistem aksiyonu yürütürken `decide` çağırır; sonuç `KESIN_ENGEL` ise aksiyon `nexus.action.blocked` olur ve Nexus bulgu kartı açar. | Hedef → MDORM; KEO → Nexus |
| N-09 | Logo yetki matrisleri ve sektör eşlemesi (`logo_sektor.yaml`) MDORM referans verisine taşınır. Nexus `onay_zinciri()`, `coz()` ve `veri_kesin_mi()` işlevlerini MDORM'dan okur; yerel dosya yalnız önbellek olur. | Nexus → MDORM, `/v1/refdata/sectors`, `/v1/decide` (`DT-ONAY-ZINCIRI`) |
| N-10 | Nexus karar izini okur: "bu fatura neden engellendi" sorusu Asistan'da karar izinden cevaplanır; KCI'lar (yanlış engel oranı, gölge isabeti) izden hesaplanır. | Nexus → MDORM, `GET /v1/decision-traces` |
| N-11 | Nexus `rule.published`, `rule.retired`, `party.*`, `quality.score_published` olaylarına abone olur ve kendi önbelleğini yeniler. | KEO → Nexus |
| N-12 | Kimlik: iki sistem aynı OIDC kimlik sağlayıcısını kullanır. Nexus MDORM'u kendi servis hesabıyla (`svc-nexus`, OAuth2 client credentials) çağırır; kullanıcıya özel veri istendiğinde kullanıcı belirteci aktarılır ve MDORM kapsamı yeniden uygular. | — |
| N-13 | Kapsam eşleşmesi: Nexus'un üç ekseni (dikey, yatay, veri sınıfı) MDORM'un kapsamına (sektör, firma, veri sınıfı) eşlenir. Sözleşme kaynaklı sonuçlar yalnız altı sözleşme yetkilisine, İK verisi yalnız İK direktörü ve CEO'ya görünür. | — |
| N-14 | İz eşleştirme: her çağrı ve olay `correlation_id` taşır; karar paketi kimliği (`kkdm_package_id`) kural talebine, aksiyona ve karar izine kadar taşınır. İki sistemin hash zinciri ayrıdır ve birbirine kimlikle bağlanır. | — |
| N-15 | MDORM erişilemezse Nexus son anlık görüntüyü "veri tazeliği: \<zaman>" etiketiyle gösterir; hiçbir durumda yazım yoluna geçmez. | — |
| N-16 | Sürüm uyumu: Nexus API'yi `/v1` ile, olayları `schema_version` ile sabitler. Kırıcı değişiklik yeni sürümle gelir; eski sürüm en az 12 ay desteklenir (MDM-N-014). | — |

### 6.2 Karar paketinden kurala: senaryo bantlarının eşlemesi

Nexus her karar önerisi için kanıtlı SWOT ve Monte Carlo ile En iyi / Optimum / En kötü bantları üretir (P10 / P50 / P90). Karar onaylanınca bantlar izleme kurallarına şu kuralla dönüşür:

| Bant | İzleme kuralı | Nerede çalışır | Sonuç |
| --- | --- | --- | --- |
| Optimum (P50) | KPI hedef değeri ve toleransı | Nexus (KPI kuralı) | Sapma bulgu kartı |
| En kötü (P90) eşiği aşıldı | Erken uyarı + karar gözden geçirme | Nexus (KPI kuralı) | Karar sahibine Üst Yetkiye Yönlendirme |
| Kararın işlem kısıtı (ör. "müşteri X'e vade 60 günü geçmez", "ithal kostik alımında üst fiyat") | İşlem kuralı talebi | MDORM (`decide`) | Kural kipi gölgeden başlar |
| Koşullu uygula koşulları (`KOSULLU_UYGULA`) | Koşul başına kontrol kuralı ya da takvim görevi | Koşulun türüne göre | Koşul yerine gelmezse aksiyon beklemeye düşer |

Persona eşikleri (ör. Rahim Oflaz için pozitif NPV olasılığı ≥ %70, en kötü kayıp ≤ %25) Nexus'ta kalır; MDORM'a yalnız onaylanmış kararın işlem kısıtları gelir.

### 6.3 Nexus'ta neyin değişeceği (Nexus 1.x paketi)

| Nexus bileşeni | Bugün | MDORM sonrası |
| --- | --- | --- |
| `nexus/rules/`, `config/rules.yaml` | KPI koşulu → aksiyon → onay → dosya outbox | KPI kuralları kalır; aksiyon KEO olayına döner (N-05, N-07) |
| `nexus/legal/derle.py`, `kutuk.py` | 1.844 taslak, `POST /api/legal/olay` | MDORM'a göç; uç vekil olur (N-06) |
| `nexus/logo`, `logo_sektor.yaml` | Anayasa verisi yerel YAML | MDORM referans verisi; YAML önbellek (N-09) |
| Karar Paketi onay akışı | Nexus içinde | Kalır; onaydan sonra `POST /v1/rule-requests` çağrısı eklenir (N-04) |
| Asistan | Logo ve Sera'dan canlı sorgu | Ek araç: karar izi ve altın kayıt sorgusu (N-10) |
| Kimlik | API anahtarı + oturum; Entra ID ertelendi | OIDC'ye geçiş MDORM ile birlikte (N-12, A-03) |
| Denetim | `logs/audit-YYYYMM.jsonl`, hash zinciri | Kalır; `correlation_id` alanı eklenir (N-14) |

Nexus değişiklikleri ayrı iş paketidir (Bölüm 11, WP-09) ve `Guncelle-Nexus.ps1` ile 1.x.y paketi olarak `C:\TEMP`'ten kurulur.

## 7. Entegrasyon katmanı: hazır ürün kararı

Hazır ürün vardır ve sıfırdan entegrasyon katmanı yazılmamalıdır. Öneri: **Apache Camel 4.x LTS** (bağlayıcı ve dönüşüm çalışma zamanı, Apache 2.0) + **RabbitMQ 4.x** (olay yolu, MPL 2.0). İkisi de Koyuncu veri merkezinde, Windows Server'da çalışır ve lisans bedeli yoktur. Grok yalnız Koyuncu'ya özgü ince katmanı yazar: olay sözleşmeleri, outbox yayıncısı, Logo bağdaştırıcı eşlemeleri ve entegrasyon kataloğu.

### 7.1 Değerlendirilen seçenekler

| Seçenek | Lisans ve maliyet | Yerinde / Türkiye'de | Koyuncu'ya uyum | Karar |
| --- | --- | --- | --- | --- |
| **Apache Camel 4.x LTS + RabbitMQ 4.x** | Apache 2.0 + MPL 2.0; lisans bedeli yok | Evet; JVM ve Erlang Windows'ta destekli | 300'ü aşkın bileşen: JDBC / SQL Server, REST, SOAP (e-belge entegratörleri), SFTP, RabbitMQ, MQTT ve OPC-UA (Gemba için ileride), Google API'leri. YAML DSL rotaları Grok'un yazmasına uygun | **Seçildi** |
| WSO2 Micro Integrator | Apache 2.0; güncelleme ve destek abonelikle | Evet | Güçlü ESB; ayrı ürün ailesi, ekipte deneyim yok | Yedek |
| n8n | Sürdürülebilir Kullanım Lisansı (açık kaynak değil) | Evet | Bildirim ve hafif otomasyon için iyi; işlem anı ve idempotent entegrasyon için zayıf | Yalnız bildirim için isteğe bağlı |
| MuleSoft, Boomi, SAP Integration Suite (iPaaS) | Yıllık abonelik | Bulut ağırlıklı; veri yerleşimi ve Ek-4 uyumu ayrı iş | Kurumsal ve pahalı; MAX senaryosunun parçası | Hayır (şimdilik) |
| Kafka + Debezium (CDC) | Apache 2.0 | Kafka üretimde Linux ister | Debezium SQL Server bağlayıcısı SQL Server 2016 SP1 ve sonrasını ister; Logo Tiger SQL Server 2014'te | Hayır (SQL Server yükseltmesine kadar) |
| Sıfırdan Python entegrasyon katmanı | Geliştirme ve bakım maliyeti | Evet | Her bağlayıcı, yeniden deneme ve hata kuyruğu yeniden yazılır | Hayır; yalnız Java işletimi mümkün olmazsa B planı |

Kural motoru ve iş akışı için de hazır ürünlere bakıldı. Camunda 7 Community Edition Ekim 2025'te ömür sonuna ulaştı; Camunda 8.6 ve sonrası üretimde ücretli lisans ister. Flowable (Apache 2.0, Java; BPMN, CMMN, DMN) iyi bir yedektir. Onay akışları bu yüzden MDORM içinde basit bir durum makinesi olarak yazılır; BPMN çizimleri (40b, 45b) belge olarak kalır. Kural değerlendirme çekirdeği zen-engine'dir (Bölüm 5).

B planının anlamı: KEO sözleşmeleri (olay zarfı, yönlendirme anahtarları, idempotency, outbox) çalışma zamanından bağımsızdır. BT, JVM işletimini üstlenemezse aynı sözleşmeler Python işçileriyle uygulanır; MDORM ve Nexus tarafında hiçbir şey değişmez.

### 7.2 KEO tasarımı

- **Olay zarfı.** CloudEvents 1.0 JSON: `id` (ULID), `source` (`mdorm`, `nexus`, `logo-adapter`), `type` (ör. `party.updated`), `time`, `subject` (kayıt kimliği), `dataschema` (sürümlü şema URI), `correlationid`, `kkdmpackageid` (varsa), `data`.
- **Exchange'ler.** `mdorm.events` (topic; `party.*`, `product.*`, `org.*`, `rule.*`, `quality.*`, `contract.*`), `nexus.actions` (topic; `nexus.action.*`), `erp.signals` (topic; açık bakiye, hareket tarihi, bekleyen ödeme), `dlx` (ölü mektup).
- **Kuyruklar.** Abone başına kalıcı quorum kuyruğu: `q.logo-adapter.party`, `q.nexus.cache`, `q.erp-adapter.*`, `q.notify`. Her kuyruğun DLQ'su vardır.
- **Teslim garantisi.** En az bir kez. Yayıncı tarafta **transactional outbox**: MDORM iş tablosu ve `outbox_event` aynı veritabanı işleminde yazılır; yayıncı işçi onaylanan yayını işaretler. Tüketici tarafta `id` ile idempotency tablosu.
- **Yeniden deneme.** Üstel geri çekilme 1 dk, 5 dk, 30 dk, 2 sa; sonra DLQ ve katalogda kırmızı durum. Sayılar parametredir.
- **Entegrasyon kataloğu (MDM-I-014).** Her akış tek kayıt: kod, yön, karşı taraf, biçim, sıklık, sahip, son çalışma, hata sayısı, DLQ derinliği. Ekrandan görülür, dışa aktarılır; DLQ'dan tekrar oynatma yetkiyle yapılır ve izlenir.
- **Bildirim.** Bildirim bağdaştırıcısı soyuttır: e-posta (Google Workspace), Google Chat ya da Teams web kancası. Hangisinin kullanılacağı açık karardır (A-04). WhatsApp Business yalnız hatırlatma içindir; veri değişikliği kanalı değildir (BRM18-003).
- **OT sınırı.** OT'den IT'ye yalnız okuma; IT'den kontrol katmanına yazma yoktur (IEC 62443 bölge ve kanal, EG-04). Gemba bağlantıları KEO'nun ayrı DMZ rotasıdır ve bu belgenin kapsamı dışındadır.

### 7.3 Akış kataloğunun ilk satırları

| Kod | Akış | Yön | Desen | Sıklık |
| --- | --- | --- | --- | --- |
| KEO-01 | Logo cari, stok, masraf merkezi okuma | Logo → MDORM | SQL yoklama (polling), salt okur | 15 dk (parametre) |
| KEO-02 | Altın kayıt → Logo cari kartı | MDORM → Logo | Olay → Logo REST ya da Logo Objects | Olay anında (yazma yetkisi açılınca) |
| KEO-03 | e-Fatura taraf verisi | Entegratör → MDORM | UBL-TR 1.2 alımı, gece toplu | Günlük, 300–500 belge |
| KEO-04 | MERSİS, GİB, KPS sorgusu | MDORM → kamu servisi | İstek / yanıt | Talep anında + periyodik izleme |
| KEO-05 | Nexus aksiyonları | Nexus → hedef sistem | Olay | Onay anında |
| KEO-06 | Kural ve anaveri olayları | MDORM → Nexus, ERP, CRM | Olay | Anında |
| KEO-07 | Sözleşme portalı listesi | Portal → MDORM | Excel / CSV alımı, SFTP | Günlük |
| KEO-08 | ERP işlem sinyalleri | ERP → MDORM | Olay ya da yoklama | Hedef ERP ile |

Kaynaklar: [Apache Camel 4.22 LTS](https://blogs.apievangelist.com/blogs/apache-camel-2026-08-11-apache-camel-4-22-what-s-new/), [RabbitMQ Windows kurulumu](https://www.rabbitmq.com/docs/install-windows), [Debezium SQL Server bağlayıcısı](https://debezium.io/documentation/reference/connectors/sqlserver.html), [Camunda 7 CE ömür sonu](https://forum.camunda.io/t/camunda-7-community-edition-end-of-life/48995/2), [Camunda 8.6 lisans değişikliği](https://camunda.com/blog/2024/10/camunda-licensing-what-you-need-to-know/), [Flowable açık kaynak](https://flowable.com/open-source), [zen-engine](https://pypi.org/project/zen-engine/0.50.1/).

## 8. Logo Tiger ve diğer sistem bağlantıları

Geçiş döneminde Logo Tiger hem kaynak hem hedeftir: MDORM önce Logo'yu salt okur ve göç eşlemesini kurar, yazma yetkisi açılınca altın kaydı Logo cari ve stok kartlarına yazar. Logo Tiger Enterprise SQL Server 2014 üzerindedir (veritabanı adı `2015`); bu sürümün Microsoft genişletilmiş desteği Temmuz 2024'te bitti ve CDC tabanlı araçları dışlar (A-10).

### 8.1 Okuma (KEO-01)

- **Kullanıcı.** Nexus ile aynı desen: `db_datareader` + yazmaya açık DENY; `ApplicationIntent=ReadOnly`; Logo kullanıcılarını kilitlememek için `READ UNCOMMITTED`. Kirli okuma riski bir sonraki döngüdeki uzlaştırmayla kapanır. MDORM ayrı bir okuma kullanıcısı alır; Nexus'un kimliği paylaşılmaz.
- **Tablo adlandırması.** Seviye 0 `L_…` (sistem), seviye 1 `LG_<FFF>_…` (firma), seviye 2 `LG_<FFF>_<DD>_…` (firma + dönem). Firma ve dönem parametredir; 001/002 sabiti yasaktır.
- **Okunacak tablolar (ilk set).** `LG_<FFF>_CLCARD` (cari), `LG_<FFF>_CLRNUMS` (risk limiti; `CLCARD`'da değil), `LG_<FFF>_CLBNACCNTS` (cari banka hesapları), `LG_<FFF>_ITEMS` (malzeme), `LG_<FFF>_EMCENTER` (masraf merkezi), `L_CAPIFIRM`, `L_CAPIDIV`, `L_CAPIDEPT`, `L_CAPIFACTORY`, `L_CAPIWHOUSE` (firma, işyeri, bölüm, fabrika, ambar). Fiziksel adlar ve sütunlar, LDDS'in eski sürüm olduğu için canlı `INFORMATION_SCHEMA` ile doğrulanır; araç `59c_ldds_dogrula.py`.
- **Değişiklik yakalama.** CDC kullanılamadığı için değişiklik tarihi sütunlarıyla (`CAPIBLOCK_MODIFIEDDATE`, `CAPIBLOCK_CREADEDDATE`; sütun adları doğrulanacak) yoklama yapılır. Günde bir tam karşılaştırma (satır özeti) kaçan değişikliği yakalar.
- **Doğrulanacak semantikler.** `INVOICE.TRCODE` değer listesi, `NETTOTAL`'ın KDV dahil / hariç olması, `PAYTRANS.SIGN` yönü (59 §6). Kural simülasyonu bunlara dayandığı için WP-07'den önce kapanır.

### 8.2 Göç eşlemesi

Her Logo kodu bir altın kayda bağlanır ve izlenir (MDM-F-028): `logo_xref(firma_no, tablo, logicalref, kod) → (entity_type, entity_id)`. Aynı müşterinin üç şirketteki üç kodu tek party'ye, üç şirket bağlantısına döner. Tuzun ambalaj içeren 409 kodu temel ürün × ambalaj × müşteri spesifikasyonuna açılır. Organizasyon göçü JVO Logo Eşleme şablonuyla yapılır (PoC-3). Teyitsiz göçen banka hesabı PRM-MDM-04 süresi sonunda ödemeye kapanır.

### 8.3 Yazma (KEO-02, geçiş dönemi)

- Yazma yolu ERP Komitesi kararıyla açılır ve ayrı yazma yetkili entegrasyon kullanıcısı ister (G-08). Nexus bu yolu hiçbir zaman kullanmaz.
- Tercih edilen yol Logo REST servisidir: önce `/api/v1/token` (Basic kimlik + `grant_type=password`, kullanıcı, parola, `firmno`), sonra Bearer belirteciyle `/api/v1/Arps` (cari) ve malzeme uçları. Dönen `INTERNAL_REFERENCE` çapraz referansa yazılır. Servisin kurulu sürümde lisanslı ve açık olduğu BT ile doğrulanır (A-10). Yedek yol Logo Objects (COM) ya da XML aktarımıdır.
- Doğrudan SQL `INSERT` ve `UPDATE` yasaktır; Logo'nun iş kurallarını ve dönem kilidini atlar.
- Bloke ve pasifleştirme Logo'da cari kartın durum alanına yansır; silme yapılmaz.

### 8.4 İşlem anı kancası

Logo Tiger'da fatura, sipariş ve ödeme girişinde `decide` çağıracak kanca yoksa kural telafi edici kontrolle çalışır (KD-08): Logo Flow onay adımı (bugün yalnız Tuz ve Sıvı Tuz'da) ve MDORM'un yakın gerçek zamanlı ihlal taraması (yoklamayla gelen yeni belgeye `decide` uygulanır, sonuç istisna raporu ve bulgu kartı olur). Hedef ERP geldiğinde aynı kural, ERP'nin işlem kancasına bağlanır; kural değişmez.

### 8.5 Diğer sistemler

| Sistem | Yön | Not |
| --- | --- | --- |
| Logo HR (192.0.2.2, `JHR`) | Okuma | Yalnız pozisyon, unvan, birim bağı; ücret ve özel nitelikli alanlar izin listesi dışında |
| Sera Panel (MySQL) | Okuma | Tedarikçi ve ürün eşlemesi; Sera pilotunun ilk 20 tedarikçisi |
| e-Fatura entegratörü | Okuma | UBL-TR 1.2 taraf verisi; eşleşmeyen taraf "yeni iş ortağı adayı" önerisi; trafiğin %31'i saat 00'da |
| MERSİS, GİB, KPS | İstek / yanıt | Erişim yolu, dayanağı ve maliyeti Hukuk ve BT'de açık; DEV'de sahte servis. KPS yalnız yazılı dayanak ve kurumsal üyelikle |
| Sözleşme takip portalı | Okuma | Bugün Excel listesi; CLM ürünü gelince olay (`contract.signed`, `renewed`, `changed`, `terminated`) |
| Koyuncu CRM (ihale sürüyor) | İki yönlü | Altın kayıt MDORM'da; CRM değişikliği öneri kaydıdır; ETK onayı FigenSoft'ta, CRM sorgular |
| Hedef ERP (IFS Cloud, canias, SAP S/4HANA Public; karar 2027) | İki yönlü | Kanonik olay sözleşmesi ERP'den bağımsızdır; yalnız bağdaştırıcı rota yazılır |
| OEM / marka sistemleri | CRM üzerinden | Kişisel veri aktarımı R11 kesin engeline tabidir |

## 9. Teknik yığın, veritabanı, API ve olaylar

MDORM, Nexus ile aynı dilde yazılır: Python 3.12 + FastAPI + PostgreSQL. Bu, Nexus ekibinin bakımını kolaylaştırır ve Nexus'un ertelenmiş PostgreSQL geçişine ortak zemin verir.

### 9.1 Yığın

| Katman | Seçim |
| --- | --- |
| Dil ve API | Python 3.12, FastAPI, Pydantic v2, Uvicorn (Windows hizmeti olarak; NSSM ya da `pywin32`) |
| Veritabanı | PostgreSQL 16+; ICU `tr-TR` collation; `pg_trgm`, `unaccent`, `btree_gist` uzantıları |
| ORM ve göç | SQLAlchemy 2.x, Alembic (her göç geri alınabilir) |
| Kural çekirdeği | `zen-engine` (Python, MIT); DMN dönüştürücü MDORM içinde |
| İşçiler ve zamanlayıcı | Ayrı süreç: outbox yayıncısı, gece kalite taraması, SLA hatırlatıcı, dış kaynak izleme (APScheduler) |
| Olay yolu ve entegrasyon | RabbitMQ 4.x, Apache Camel 4.x LTS (YAML DSL rotaları) |
| Arayüz | Sunucu tarafında işlenen yönetim arayüzü (Jinja2 + HTMX) ya da Nexus ile aynı statik ön yüz; tamamen Türkçe, mobil uyumlu |
| Kimlik | OIDC (Authlib), OAuth2 client credentials servis hesapları |
| Test | pytest, Hypothesis (özellik testleri), Schemathesis (OpenAPI sözleşme testi), Locust (yük) |
| Gözlem | Yapılandırılmış JSON log, OpenTelemetry izleri, Prometheus ölçümleri |

### 9.2 Depo yapısı

```text
mdorm/
  api/            FastAPI yönlendiricileri (v1)
  core/           ortak çekirdek: kimlik, durum, sürüm, kapsam
  mdm/            party, product, org, location, vehicle, contract_card, blg
  refdata/        kod listeleri, sektör ve hesap kodu çözümü
  rules/          depo, decide, jdm, dmn_import, simulation, conflicts
  workflow/       change_request, approval, sla, sod
  quality/        kurallar, skor, eşleme (matching), sorun kaydı
  connectors/     logo_read, logo_rest, efatura, mersis, gib, kps (sahte + gerçek)
  outbox/         yayıncı, şema kayıt defteri
  audit/          hash zinciri, doğrulayıcı
  ui/
keo/routes/       Camel YAML rotaları (KEO-01…KEO-08)
schemas/events/   CloudEvents data şemaları (JSON Schema, sürümlü)
openapi/          openapi.yaml (üretilir ve depoya işlenir)
deploy/windows/   Kur-MDORM.ps1, Guncelle-MDORM.ps1 (C:\TEMP konvansiyonu)
tests/            birim, sözleşme, simülasyon, yük, güvenlik
traceability/     gereksinim ↔ kod ↔ test raporu (MDM-F/I/N)
```

### 9.3 Veritabanı çekirdeği (DDL özeti)

```sql
CREATE TABLE party (
  id            char(26) PRIMARY KEY,           -- ULID
  code          text UNIQUE NOT NULL,           -- BP-0000123
  party_type    text NOT NULL CHECK (party_type IN ('TUZEL','GERCEK')),
  title_raw     text NOT NULL,
  title_norm    text NOT NULL,                  -- eşleme için
  country       char(2) NOT NULL DEFAULT 'TR',
  grup_ici      boolean NOT NULL DEFAULT false,
  status        text NOT NULL,
  version       int NOT NULL DEFAULT 1,
  data_class    text NOT NULL,
  valid_from    date NOT NULL, valid_to date,
  recorded_at   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX party_title_trgm ON party USING gin (title_norm gin_trgm_ops);

CREATE TABLE party_identifier (
  party_id  char(26) REFERENCES party(id),
  id_type   text NOT NULL CHECK (id_type IN ('VKN','TCKN','MERSIS','YABANCI_VERGI')),
  id_value  text NOT NULL,
  country   char(2) NOT NULL DEFAULT 'TR',
  active    boolean NOT NULL DEFAULT true
);
-- BRM18-002: aynı resmi kimlikle ikinci aktif altın kayıt açılamaz
CREATE UNIQUE INDEX uq_party_identifier_active
  ON party_identifier (id_type, country, id_value) WHERE active;

CREATE TABLE party_company_link (            -- çapraz referans
  party_id char(26) REFERENCES party(id),
  firma_no text NOT NULL, sektor char(2),
  logo_clcard_code text, logo_logicalref bigint,
  usage_scope text[] NOT NULL, status text NOT NULL,
  PRIMARY KEY (party_id, firma_no, sektor)
);

CREATE TABLE bank_account (
  id char(26) PRIMARY KEY, party_id char(26) REFERENCES party(id),
  iban text NOT NULL, currency char(3) NOT NULL,
  status text NOT NULL CHECK (status IN ('TEYIT_BEKLIYOR','AKTIF','BLOKE','PASIF')),
  verified_channel text, verified_by text, verified_at timestamptz,
  CHECK (status <> 'AKTIF' OR (verified_channel IS NOT NULL AND verified_at IS NOT NULL))  -- BRM18-011
);

CREATE TABLE entity_version (                 -- tam sürüm geçmişi (MDM-F-020)
  entity_type text, entity_id char(26), version int,
  snapshot jsonb NOT NULL, diff jsonb, reason text NOT NULL,
  changed_by text NOT NULL, approved_by text, source text NOT NULL,
  valid_from date NOT NULL, recorded_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (entity_type, entity_id, version)
);

CREATE TABLE change_request (
  id char(26) PRIMARY KEY, entity_type text, entity_id char(26),
  change_type smallint CHECK (change_type IN (1,2,3)), critical boolean,
  payload jsonb NOT NULL, channel text NOT NULL,     -- BRM18-003 kontrolü
  requested_by text NOT NULL, status text NOT NULL, kkdm_package_id text
);

CREATE TABLE rule_version (
  rule_id text, version int, family text, decision_key text,
  definition jsonb NOT NULL,                    -- Bölüm 5.3 nesnesi
  graph_sha256 char(64) NOT NULL, mode text NOT NULL, fail_policy text,
  status text NOT NULL, valid_from date NOT NULL, valid_to date,
  author text NOT NULL, PRIMARY KEY (rule_id, version)
);

CREATE TABLE decision_trace (                 -- salt ekleme, 10 yıl (MDM-F-035, N-006)
  id char(26) PRIMARY KEY, decided_at timestamptz NOT NULL,
  decision_key text NOT NULL, ruleset_version text NOT NULL,
  caller text NOT NULL, transaction_ref text, correlation_id text,
  input jsonb NOT NULL, outcome text NOT NULL, fired jsonb NOT NULL,
  mode text NOT NULL, prev_hash char(64), row_hash char(64) NOT NULL
) PARTITION BY RANGE (decided_at);

CREATE TABLE audit_log (
  seq bigserial PRIMARY KEY, at timestamptz NOT NULL DEFAULT now(),
  actor text NOT NULL, action text NOT NULL, object_ref text,
  detail jsonb, prev_hash char(64), row_hash char(64) NOT NULL
);

CREATE TABLE outbox_event (
  id char(26) PRIMARY KEY, type text NOT NULL, subject text,
  payload jsonb NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
  published_at timestamptz
);
```

Uygulama veritabanı kullanıcısının hiçbir anaveri tablosunda `DELETE` yetkisi yoktur (BRM18-006). `entity_version`, `decision_trace` ve `audit_log` salt eklemedir: `UPDATE` ve `DELETE` yetkisi yoktur, yalnız `INSERT`. Hash zinciri: `row_hash = SHA-256(prev_hash || kanonik_json(satır))`; zincir başı her gün sunucu dışına yazılır.

### 9.4 API (OpenAPI 3, `/v1`)

| Uç | İşlev | Gereksinim |
| --- | --- | --- |
| `GET /v1/parties?q=&vkn=&firma=` | Bulanık arama, kimlikle arama | F-024, N-007 |
| `GET /v1/parties/{id}` (`?as_of=`) | 360° görünüm; zaman noktası sorgusu | F-020, F-024 |
| `POST /v1/change-requests` | Oluşturma ve değişiklik talebi (tek kapı) | F-017, I-001 |
| `POST /v1/validate` | Senkron kural kontrolü, yazmadan | F-013 |
| `POST /v1/approvals/{task}/decision` | Onay / ret, gerekçe zorunlu | F-017 |
| `POST /v1/merges`, `POST /v1/merges/{id}/unmerge` | Birleştirme ve ayırma | F-016 |
| `GET /v1/products`, `/v1/org-units`, `/v1/refdata/{list}` | Okuma | F-005…F-010 |
| `POST /v1/decide`, `POST /v1/decide:batch` | İşlem anında karar | F-031, I-018 |
| `POST /v1/rule-requests`, `/v1/rules/{id}/versions` | Kural talebi, taslak, test, yayın, geri alma | F-032 |
| `POST /v1/rules/{id}/simulate` | Geçmiş işlemlerde simülasyon | F-032 |
| `GET /v1/decision-traces?transaction_ref=` | "Bu işlem neden engellendi" | F-035 |
| `GET /v1/quality/trust?entity=&field=` | Veri güveni skoru | F-027, I-015 |
| `GET /v1/integration-catalog` | Akış kataloğu | I-014 |

Tüm yazan uçlar `Idempotency-Key` başlığı ister; aynı anahtarla ikinci çağrı ilk sonucu döner.

### 9.5 `decide` sözleşmesi

```json
POST /v1/decide
{
  "decision_key": "FATURA_ONAY",
  "transaction": {"system": "logo", "type": "fatura", "ref": "702-01-INV-778812", "at": "2026-11-20T10:14:00+03:00"},
  "context": {"firma": "702", "sektor": "04", "masraf_merkezi": "760.04.0601.0000", "party_id": "01J…"},
  "facts": {"tutar_tl": 184500.00, "kumulatif_tutar_tl": 950000.00, "belgeler": ["irsaliye"]},
  "mode_override": null
}

200 OK
{
  "decision_id": "01J…",
  "outcome": "UST_YETKI",
  "effective_mode": "GOLGE",
  "ruleset_version": "rs-2026-11-20.3",
  "fired": [
    {"rule_id": "FTR-ONAY-TUZ-001", "version": 2, "outcome": "UST_YETKI",
     "reason": "Tutar 100.000 TL üzerinde; GM onayı gerekir",
     "source": {"type": "POLITIKA", "ref": "Logo Yetki Matrisleri §5"},
     "obligations": {"approval_chain": ["GMY_OPERASYONLAR", "GENEL_MUDUR"]}}
  ],
  "missing_facts": [],
  "data_trust": {"party": 93},
  "correlation_id": "…"
}
```

`effective_mode = GOLGE` ise çağıran sistem sonucu uygulamaz, yalnız kaydeder. `UYARI` kipinde kullanıcıya gösterir. `KESIN` kipinde `KESIN_ENGEL` işlemi durdurur.

### 9.6 Olay kataloğu (ilk sürüm)

| Olay tipi | Üreten | Tipik abone |
| --- | --- | --- |
| `party.created`, `party.updated`, `party.merged`, `party.unmerged`, `party.deactivated` | MDORM | Logo bağdaştırıcı, ERP, CRM, Nexus |
| `party.critical_changed` | MDORM | ERP ödeme (yeniden onay), Nexus |
| `bank_account.verified`, `bank_account.blocked` | MDORM | ERP ödeme |
| `product.sku_created`, `product.updated` | MDORM | ERP, CRM |
| `org.unit_changed` | MDORM | ERP, İK, Nexus |
| `refdata.list_published` | MDORM | Tüm aboneler |
| `rule.published`, `rule.rolled_back`, `rule.retired`, `rule.mode_changed` | MDORM | İstemci SDK önbelleği, Nexus |
| `quality.score_published`, `quality.issue_opened` | MDORM | Nexus, veri sorumlusu bildirimi |
| `contract.card_updated` | MDORM | Nexus, ERP sipariş |
| `sod.signal` | MDORM | ERP yetki eşlemesi |
| `nexus.action.approved`, `nexus.action.blocked`, `nexus.action.done` | Nexus, hedef | Hedef sistem, Nexus |
| `erp.balance_signal`, `erp.payment_pending` | ERP / Logo bağdaştırıcı | MDORM (pasifleştirme kontrolü) |

41 numaralı belgedeki 30 olaylık katalog ve 74 KCI bu oturuma gelmedi; Grok'a verilmeden önce bu tabloyla birleştirilmelidir (A-12).

## 10. Güvenlik, yetkilendirme, denetim izi, KVKK

MDORM, Koyuncu'nun ISO/IEC 27001 kontrol setine (Ek-4 §3, GK-01…GK-13) iç geliştirme olarak da uyar; tedarikçiden istenen her kontrol iç ekipten de istenir.

### 10.1 Kimlik ve erişim

- **Kullanıcı.** OIDC ile tek oturum ve MFA. Kimlik sağlayıcı açık karardır (A-03): e-posta Google Workspace'te kaldığı için Google kimliği doğal adaydır; 40 numaralı belge Entra ID yazar. Kod yalnız standart OIDC'ye bağlı yazılır, sağlayıcı konfigürasyondur. Yöneticilerin oturumu kendi cihazında kalıcı kalır (Nexus kararı, 27 Ekim); yenileme belirteci döndürülür.
- **Servis.** OAuth2 client credentials; servis başına kapsam: `svc-nexus` (okuma, öneri, kural talebi, iz okuma), `svc-logo-adapter`, `svc-erp-adapter`, `svc-crm`. IP kısıtı ve anahtar döndürme.
- **Yetki modeli.** RBAC + nitelik tabanlı kapsam: rol × firma × sektör × veri sınıfı. Alan düzeyinde görünürlük ve maskeleme. Roller kimlik sağlayıcı gruplarından ya da İK pozisyonundan türetilir; pozisyon değişince güncellenir (MDM-N-004).
- **Görevler ayrılığı.** Talep eden ≠ onaylayan; kural yazan ≠ kural onaylayan; anaveri birimi kullanıcısına ERP'de ödeme yetkisi verilmesi gece taramasıyla yakalanır.
- **Ayrıcalıklı erişim.** BT yöneticisi platformu işletir, iş verisini görmez. Üretim veritabanına doğrudan erişim kayıtlı ve süreli olur.

### 10.2 Sırlar ve iletişim

- Sırlar yapılandırma dosyasında, depoda, sohbette ya da e-postada bulunmaz. Windows'ta Nexus ile aynı desen: DPAPI şifreli kasa, `C:\MDORMSecure`, ACL yalnız SYSTEM, Administrators ve servis hesabı.
- Tüm trafik TLS 1.2+; iç CA sertifikası. RabbitMQ ve PostgreSQL bağlantıları da TLS'lidir.
- Yedekler şifreli ve Türkiye'de; geri yükleme testi düzenlidir (GK-07).

### 10.3 Denetim izi

- İki iz vardır: `audit_log` (kim neyi gördü, değiştirdi, onayladı) ve `decision_trace` (her `decide` çağrısı: girdi, kural sürümü, çıktı, zaman).
- İkisi de salt ekleme ve hash zincirlidir; `mdorm audit verify` günlük zamanlanmış görevdir. Zincir başı sunucu dışına yazılır (Nexus incelemesinde ertelenen maddenin MDORM'da baştan karşılanması).
- Saklama en az 10 yıl; dışa aktarılabilir ve İç Denetim tarafından sorgulanır. Loglar SIEM'e aktarılır (MDM-N-013).

### 10.4 KVKK

- Kişisel ve özel nitelikli alanlar alan kartında sınıflıdır; gizli ve kişisel sınıfta her okuma loglanır.
- Üretimden teste kopyada kişisel veri maskelenir (GK-08). Grok'un çalıştığı DEV ortamı yalnız sentetik veri taşır.
- KPS sorgusu amaca bağlı ve ayrı loglu; yalnız yazılı dayanakla açılır.
- Bulut dil modeli kullanımı MDORM'da yoktur. Sözleşme metninden kural önerisi gerekirse Nexus'un yerel modeliyle üretilir ve onaysız yazılmaz (MDM-F-033).

### 10.5 Grok ile geliştirmenin güvenliği

1. Grok'un sunucuda iş yapabilme yetkisi yalnız DEV ile sınırlıdır; TEST, UAT ve PROD'a dağıtım insan onaylı sürüm paketiyle yapılır.
2. Grok'a gerçek veri, gerçek VKN / TCKN / IBAN, parola ve bağlantı dizesi verilmez. Logo şeması LDDS ve sentetik örnekle anlatılır.
3. Her iş paketi sonunda bağımsız kod incelemesi yapılır (Nexus için yapılan 60 numaralı incelemenin deseni: KRİTİK / YÜKSEK / ORTA / DÜŞÜK bulgu ve regresyon testi).
4. Bağımlılıklar sürüm sabitlenmiş olarak gelir; SBOM üretilir ve açık taraması her pakette çalışır (GK-05).
5. Sızma testi Koyuncu'nun partneri tarafından canlı öncesi yapılır.

## 11. Grok iş paketleri, kabul ölçütleri ve test

Geliştirme 8 sprintte, 80 iş gününde tamamlanır: 16 Kasım 2026'da başlar, 12 Mart 2027'de UAT ile biter. 1 Ocak ve 8–11 Mart (Ramazan Bayramı ve arifesi) iş günü sayılmadı; her sprint 10 iş günüdür. Başlangıç tarihi varsayımdır; kayarsa sprintler sırayla kayar.

### 11.1 Sprintler

| İş paketi | Başlangıç | Bitiş | Kilometre taşı |
| --- | --- | --- | --- |
| WP-00 İskelet | 2026-11-16 | 2026-11-27 | |
| WP-01 Çekirdek ve refdata | 2026-11-16 | 2026-12-11 | |
| WP-02 İş ortağı ve onay | 2026-11-30 | 2026-12-25 | |
| WP-03 Kalite ve eşleme | 2026-12-14 | 2027-01-11 | PoC-1: 2027-01-11 |
| WP-04 Ürün, organizasyon | 2026-12-28 | 2027-01-25 | PoC-2/3: 2027-01-25 |
| WP-05 Kural çekirdeği | 2026-12-14 | 2027-01-25 | |
| WP-06 Kural yaşam döngüsü | 2027-01-12 | 2027-02-08 | |
| WP-07 Sözleşme → kural | 2027-01-26 | 2027-02-22 | PoC-4: 2027-02-22 |
| WP-08 KEO | 2026-12-28 | 2027-02-22 | |
| WP-09 Nexus entegrasyonu | 2027-01-26 | 2027-03-12 | |
| WP-10 Güvenlik, KVKK, UAT | 2027-02-09 | 2027-03-12 | UAT bitişi: 2027-03-12 |

Resmi tatil (iş günü sayılmadı): 2027-01-01; 2027-03-08 (arife) – 2027-03-11 (Ramazan Bayramı).

Sprint sınırları: S1 16–27 Kasım, S2 30 Kasım–11 Aralık, S3 14–25 Aralık, S4 28 Aralık–11 Ocak, S5 12–25 Ocak, S6 26 Ocak–8 Şubat, S7 9–22 Şubat, S8 23 Şubat–12 Mart.

Gölge pilot (R8 tekillik, R3 görevler ayrılığı) S8 sonunda Logo replikası üzerinde başlar ve ölçüm penceresi kadar sürer; pencere YK-10 kararıyla belirlenir. Sonuç ERP kararının (Ocak–Mart 2027) ve MDM araç kararının (K4, Şubat–Nisan 2027) kanıtı olur.

### 11.2 İş paketleri

| WP | İçerik | Gereksinimler | Kabul ölçütü |
| --- | --- | --- | --- |
| WP-00 İskelet | Depo, CI, PostgreSQL + Alembic, OIDC iskeleti, ULID, `audit_log` hash zinciri, `outbox_event`, Windows hizmet betikleri (`C:\TEMP`) | N-005, N-006, N-010, N-012 | `audit verify` testi geçer; "İSTANBUL" / "istanbul" eşleşir ve sıralama doğrudur |
| WP-01 Ortak çekirdek ve referans veri | Durum, sürüm, tarih etkinlik, kapsam; kod listeleri; sektör ve hesap kodu çözümü; `logo_sektor.yaml` içe aktarımı | F-001, F-010, F-020 | Yeni öznitelik kod yazmadan eklenir; `760.04.0601.20.001.005` doğru çözülür; zaman noktası sorgusu çalışır |
| WP-02 İş ortağı ve onay akışı | Kimlik doğrulayıcıları (VKN, TCKN, MERSİS, IBAN), roller, şirket bağlantıları, banka hesabı teyidi, `change_request`, Tip 1/2/3, dört göz, kritik alan sinyali | F-002…F-004, F-017…F-021, F-023 | BRM-18 test seti (§4.2) eksiksiz geçer; aynı kullanıcı açtığı kaydı onaylayamaz |
| WP-03 Kalite ve eşleme | Altı boyut, skor, gece taraması, sorun kaydı, normalizasyon, bulanık eşleme, birleştirme / ayırma, veri güveni API'si | F-012…F-016, F-027, I-015 | PoC-1: sentetik e-fatura unvan listesinde isabet raporu; gerçek veriyle ölçümü Koyuncu ekibi TEST'te yapar |
| WP-04 Ürün, organizasyon, lokasyon | Temel ürün × ambalaj → SKU, 4 seviye kategori, ORG dört eksen, tarih etkin hiyerarşi, Logo yapı eşlemesi, adres | F-005…F-009, F-028, F-030 | PoC-2: tuz kod anahtarı iki katmana iner, SKU kuralla türer; PoC-3: JVO şablonuyla organizasyon yüklenir, Aralık 2026 raporu eski yapıyı gösterir |
| WP-05 Kural motoru çekirdeği | Kural deposu, JDM doğrulayıcı (Function düğümü yasak), zen-engine değerlendirme, `decide` ve `decide:batch`, karar izi, istemci SDK önbelleği, kip ve kesinti politikası | F-031, F-035, I-018 | Aynı kural ERP benzeri çağrı ve Nexus çağrısından aynı sonucu verir; p95 ≤ 300 ms; ≥ 10.000 çağrı / dk |
| WP-06 Kural yaşam döngüsü | Kural talebi, test vakaları, 12 ay simülasyon, çelişki ve kapsama, onay, yayın, geri alma, emeklilik, DMN içe aktarımı, `DT-ONAY-ZINCIRI`, başlangıç kütüphanesi | F-011, F-032, F-034, F-036, N-020 | Simülasyon raporu ve tek adımda geri alma demo edilir; yazan onaylayamaz |
| WP-07 Sözleşme kartı ve hüküm → kural | Sözleşme ana kartı, hüküm kaydı, Nexus kütüğünün göçü (A / B / T), Kapı 1 ve 2, görünürlük | F-029, F-033 | PoC-4: on örnek sözleşmeden kural çıkarımı ve fatura kontrolünde çağrı |
| WP-08 KEO | RabbitMQ kurulumu, outbox yayıncısı, Camel rotaları KEO-01…KEO-07, idempotency, DLQ ve tekrar oynatma, entegrasyon kataloğu, bildirim bağdaştırıcısı | I-001, I-003, I-008, I-012, I-014 | Logo okuma DEV kopyasında çalışır; olay kaybı testi (yayıncı çöküşü) sıfır kayıp gösterir |
| WP-09 Nexus entegrasyonu | N-01…N-16; Nexus 1.x paketi: kural talebi çağrısı, aksiyon olayı, `/api/legal/olay` vekili, `logo_sektor` önbelleği, Asistan'a karar izi aracı | I-015 | Bir karar paketi onayından karar izine kadar uçtan uca senaryo geçer; Nexus hiçbir yazma ucu çağırmaz (test) |
| WP-10 Güvenlik, KVKK, dış kaynak, UAT | Maskeleme, saklama ve imha, ilgili kişi başvurusu, MERSİS / GİB bağdaştırıcı arayüzü (sahte servisle), arayüz tamamlama, belgeler, UAT | F-022, F-024…F-026, I-005…I-007, N-002…N-004, N-013 | KVKK demo (TCKN maskeleme, erişim logu, imha tutanağı); sızma testi bulguları kapalı |

### 11.3 Test stratejisi

| Seviye | Ne | Araç |
| --- | --- | --- |
| Birim | Doğrulayıcılar, normalizasyon, kod çözümü, durum makinesi | pytest |
| Özellik | VKN, TCKN, IBAN doğrulayıcıları; SKU türetme; birleştir → ayır geri dönüşümü | Hypothesis |
| Kural altın vakaları | Her kuralın geçen, takılan ve sınır vakası; sonuç öncelik sırası | pytest + JSON vaka dosyaları |
| Sözleşme | OpenAPI'ye uyum, olay şemasına uyum | Schemathesis, JSON Schema |
| Simülasyon regresyonu | Kural sürümü değişince 12 aylık sonuç farkı raporu | MDORM simülasyon işi |
| Yük | `decide` p95, toplu çağrı, bulanık arama ≤ 2 s, gece taraması | Locust |
| Güvenlik | Yetki atlama, kapsam sızıntısı (bir sektör diğerini görmez), SoD, hash zinciri kurcalama | pytest + partner sızma testi |
| Türkçe | İ/ı dönüşümü, sıralama, UTF-8 CSV | pytest |

**Bitti tanımı:** gereksinim kimliği izlenebilirlik raporunda, testler yeşil, OpenAPI ve olay şemaları güncel, göç geri alınabilir, Türkçe kullanıcı belgesi yazılı, bağımsız kod incelemesinde açık KRİTİK ya da YÜKSEK bulgu yok.

## 12. Açık kararlar ve kaynaklar

On beş açık konu var; Grok bunların hiçbirini beklemeden başlayabilir, çünkü her biri kodda parametre ya da bağdaştırıcı olarak yazılır. A-01, A-10 ve A-12 ise S2 sonuna kadar kapanmalıdır.

### 12.1 Açık kararlar

| # | Konu | Tip · sahip | Etkilediği yer |
| --- | --- | --- | --- |
| A-01 | MDORM'un içeride yazılması ve 40 numaralı MDM teklif talebinin durumu (iptal, PoC karşılaştırması ya da yalnız referans) | Tip 2 · Veri Konseyi → Komite | Tüm belge |
| A-02 | Kural motoru ürün sahibi: TDMD içinde mi, ayrı rol mü | Tip 2 · Dijital Dönüşüm Komitesi | §5 |
| A-03 | Kimlik sağlayıcı: Google Workspace mi, Entra ID mi | Tip 2 · BT Grup Müdürlüğü + TDMD | §10.1, N-12 |
| A-04 | Bildirim kanalı: Google Chat, Teams, e-posta | Tip 3 · TDMD | §7.2 |
| A-05 | Kural servisi kesintisinde hangi ailelerin kapalı (fail-closed) çalışacağı (YK-09) | Tip 2 · ERP Komitesi | §5.4 |
| A-06 | Gölge ve uyarı kipinde ölçüm penceresi ve yanlış engel eşiği (YK-10) | Tip 2 · ERP Komitesi + TDMD | §5.5, §11.1 |
| A-07 | Logo'ya yazma yolunun açılması ve ayrı yazma kullanıcısı | Tip 2 · ERP Komitesi | §8.3 |
| A-08 | Bağımsız gözden geçiren: finans kurallarında İç Kontrol kim; anaveri kurallarında Ana Veri Birimi yeterli mi | Tip 1 · Finans Merkez Grup Başkanı + İç Denetim | §4.3, §5.5 |
| A-09 | Karar izi saklama süresi (TTK m.82, VUK) ile KVKK imhasının uzlaştırılması | Tip 2 · Hukuk Müşavirliği | §4.5 |
| A-10 | Logo altyapısı: SQL Server 2014 desteği bitti (Temmuz 2024), CDC kullanılamıyor; Logo REST servisinin kurulu sürümde lisansı ve açıklığı; yükseltme planı | Tip 2 · BT Grup Müdürlüğü | §7.1, §8 |
| A-11 | Firma listesinin koyuncu.com ile teyidi (site otomatik erişime kapalı) | Tip 3 · TDMD | §1.1 |
| A-12 | Grok'a verilmeden önce eklenecek girdiler (§12.2) | Tip 3 · TDMD | §3, §5, §9.6 |
| A-13 | Onay zinciri teyitleri: GES onaycısının unvanı, Klor Alkali ve Tuz'da reorganizasyon sonrası GM, Tuz-FF'ye eşik konup konmayacağı; 07 ve 09 sektörlerinin firması; boş kodlar (06, 08, 12, 15, 17) | Tip 3 · Muhasebe ve Mali Raporlama Grup Müdürlüğü | §1.2, §5.7 |
| A-14 | MERSİS, GİB, KPS erişim yolu, yasal dayanağı ve maliyeti; KPS kurumsal üyelik başvurusu | Tip 2 · Hukuk + BT | §8.5 |
| A-15 | Sanallaştırma sürümü (ESXi 7.0 genel desteği 2 Ekim 2025'te bitti) | Tip 3 · BT | §2.3 |

### 12.2 Grok'a verilmeden önce eklenmesi gereken girdiler

Bu oturuma projenin en yeni 100 dosyası geldi; aşağıdakiler gelmedi ya da yalnız atfı görüldü. Grok'a bu belgeyle birlikte verilmeleri gerekir.

- [ ] Ana Veri Yapısı v2 (13 alan)
- [ ] 41 Uçtan Uca ERP Konsepti ve 41a kural kataloğu (R1–R10 adları, 30 olay, 74 KCI)
- [ ] D8 Veri Yönetişimi Çerçevesi v0.6 (26 karar tablosu adayı)
- [ ] Finans Parametre Kataloğu V1.1 (PRM-\*), BRM-18 ve EWC-18 tam metin
- [ ] 12b JVO Kayıt Şablonu ve JVO Logo Eşleme
- [ ] 40a gereksinim matrisi, 40b BPMN (`.bpmn`), 45a ve 45b
- [ ] 42c CLM taksonomisi (28 tür, 67 madde, 786 eşleme) ve sözleşme kütüğünün anonimleştirilmiş örneği
- [ ] 59b Logo LDDS veri sözlüğü (tablo ve alan CSV'leri)
- [ ] 67b tuz kodlama anahtarı temizlik listesi

### 12.3 Kaynaklar

Proje belgeleri: 03 Nexus teknik mimari · 40 MDM Teknik Gereksinimler v0.3 · 44 Otomotiv anaveri ve CRM BPMN · 45 Kontrol düzlemi · 46 Mimari senaryoları · 48 CLM taksonomisi · 51 Veri ve Karar Merkezi · 57 Standartlar kataloğu · 59 Logo LDDS · 60b Nexus inceleme durumu · 65 Logo yetki matrisleri · 67 Kaldırım tuz kodlama · 69 Sözleşme → kural derleme · 70 Nexus 1.15.1 kurulum · 75 Hesap planı · 76 Tutarlılık kontrolü ve ortak kararlar · Merkez Finans Süreçleri Bilgi Notu.

Web (8 Kasım 2026'da açıldı):

- [Apache Camel 4.22 LTS — yenilikler](https://blogs.apievangelist.com/blogs/apache-camel-2026-08-11-apache-camel-4-22-what-s-new/)
- [RabbitMQ — Windows kurulumu](https://www.rabbitmq.com/docs/install-windows)
- [Debezium — SQL Server bağlayıcısı](https://debezium.io/documentation/reference/connectors/sqlserver.html)
- [zen-engine (PyPI)](https://pypi.org/project/zen-engine/0.50.1/)
- [Camunda 7 Community Edition ömür sonu](https://forum.camunda.io/t/camunda-7-community-edition-end-of-life/48995/2)
- [Camunda lisanslama değişikliği (8.6)](https://camunda.com/blog/2024/10/camunda-licensing-what-you-need-to-know/)
- [Flowable açık kaynak](https://flowable.com/open-source)
- [Logo Tiger 3 REST çağrı örneği (IBM Maximo)](https://www.ibm.com/support/pages/maximo-rest-client-example-calling-external-rest-service-logo-tiger-3-maximo-client)
- [2027 dini bayram tarihleri (CNN Türk)](https://www.cnnturk.com/turkiye/2027-resmi-tatiller-takvimi-dini-bayramlar-resmi-tatil-gunler-ne-zaman-2027-ramazan-ve-kurban-bayrami-tarihleri-3447415)
