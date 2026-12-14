# MDORM 0.1.168.dev0 yükseltme notu

DEV içindir. Göç yok (baş `0080_finans_aktarim` kalır); yalnız kod değişir. 0.1.167 kurulu olmalıdır.

1. Şifreli yedek al. Yeni kodu ayrı klasöre aç. Uygulamayı durdur.
2. Nexus okuyucu belirtecini üret ve sır klasörüne yaz (değer ekrana, günlüğe, sohbete yazılmaz). Dosya biçimi tek satır: `token=<en az 16 karakter>`. Örnek (PowerShell, sır klasöründe):
   `"token=" + [Convert]::ToBase64String((1..36 | % { Get-Random -Max 256 })) | Set-Content -Encoding ascii nexus-okuyucu.token`
   Dosyayı yalnız hizmet hesabı, SYSTEM ve Administrators okuyabilmelidir (CLM belirteç dosyasıyla aynı kural; uymazsa süreç açılmaz).
3. Başlatıcıya iki değişken ekle: `MDORM_NEXUS_OKUYUCU_TOKEN_ENABLED=1`, `MDORM_NEXUS_OKUYUCU_TOKEN_FILE=<dosyanın tam yolu>`.
4. Başlatıcıyı yeni klasöre çevir, başlat; sağlık `hazir`; `audit verify`.
5. Aynı belirteç değerini Nexus sunucusuna güvenli yoldan taşı (Nexus yamasının notundaki dosyaya). İki sunucuda değer aynı olmalıdır.
6. Deneme: Nexus sunucusundan `GET https://clm.koyuncu.com:8741/api/v1/kalite-ozeti` (başlık `Authorization: Bearer <belirteç>`) 200 ve `surum: 1` döner; belirteçsiz 401; aynı belirteçle `/v1/parameters` 403.

Belirteç adımı atlanırsa uygulama yine açılır; uç yalnız oturum açmış ana veri birimine yanıt verir, Nexus ekranı "MD-DORM'a ulaşılamadı" gösterir.

Geri dönüş: başlatıcıyı önceki klasöre çevir ve iki değişkeni kaldır.
