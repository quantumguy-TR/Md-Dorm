# MDORM 0.1.94.dev0 değişiklik notu

DEV dilimidir. Canlı çağrı yoktur. 0.1.93 durur. Head `0028_kural_karar` olur.

- svc-nexus yazma ve onay uçlarında varsayılan `403` `NEXUS_YAZMA` alır. İzin yalnız `GET` ile `POST /v1/change-requests` ve `POST /v1/rule-requests` uçlarındadır.
- Yükseltme, bayat `kaplama-kok.txt` dosyasını manifest sürümüyle karşılaştırır. Uyuşmazsa yedeği şimdiki kurulumdan alır ve veritabanına ondan önce dokunmaz. Kaplama denetimi dosyayı değiştirmeden düşerse geri alma veritabanına yazmaz. Geri alınan 0.1.4 ve sonrası kendi sürümüyle açılır.
- Kural önerisi `ONAY` ve `IADE` ile kapanır. `IADE` aynı karar kimliğini yeniden açar. Eşzamanlı açık öneri tek satırdır.
- Başarılı yükseltmede manifesto sürümü yeni sürümdür. Sağlık adımı beklenen sürümü kontrol eder. Nexus yolunda `..` reddedilir. Boş gövde `422` döner. `force_neden: null` takma adla çelişmez. `correlation_id`, `kkdm_package_id` ve `force_neden` uzunluk sınırı vardır.
