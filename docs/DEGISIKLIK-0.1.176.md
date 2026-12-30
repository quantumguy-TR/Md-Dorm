# MDORM 0.1.176.dev0 değişiklikleri

fraud.com KYB Radar ücretsiz şirket araması (`GET /v1/ara`) MD-DORM'a sicil kaynağı olarak eklendi (kullanıcı isteği, 30.12.2026). Kontör harcanmaz.

- Göç 0084: `party_sicil.kaynak` kısıtına `KYB_RADAR_ARAMA` eklenir. Başka şema değişikliği yok.
- `mdorm/kyb.py`: Bearer anahtar dosyadan okunur (`MDORM_KYB_ANAHTAR_DOSYASI`, yalnız sahibi okuyabilir; `MDORM_KYB_ENABLED=1`). Geçerli VKN'li, hiç sicil kaydı olmayan aktif tüzel kişiler VKN ile aranır; vergi kimliği birebir eşleşen şirket (önce aktif olan) MERSİS no, durum, il, sermaye ve süren risk bayraklarıyla değiştirilemez `party_sicil` satırı olur (kart `ARAMA`). Bayraklar `party_sicil_serh` satırıdır (IFLAS, KONKORDATO, KAYYIM, HACIZ, TASFIYE, TERKIN, MAHKEME). Risk skoru ve bandı `ham` içinde saklanır. Eşleşme yoksa satır "bulunamadı" işaretlidir.
- Hız: istekler arası 1,1 sn (IP sınırı 60/dk); 429'da Retry-After, 503/ağ hatasında artan bekleme; 401/403'te durur. Her kart ayrı işlemde yazılır, kesilirse kaldığı yerden sürer.
- `mdorm sicil kyb-tara [--azami N] [--kuru] [--risk] [--yenile-gun G] [--party-id ...]`. `--risk` taranan kartlarda RISK-KURAL-2'yi çalıştırır: yalnız öneri üretir, seviye birim kararıyla belirlenir.
- Sınır: iş ortağı altın kaydı değişmez. Kaynak Ticaret Sicili Gazetesi ilanlarından derlemedir, resmî sicil yerine geçmez. Rapor, izleme, AML ve MERSİS uçları (ücretli) kullanılmaz.
