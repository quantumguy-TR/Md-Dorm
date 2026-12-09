# MDORM 0.1.116.dev0 yükseltme notu

DEV içindir. Üretim, UAT veya madde kabulü değildir. Head `0039_acl_saglik` durur. Kaynak katalog aynıdır: 13 alan, 63 öznitelik, 10 kural, 30 olay, 60 KCI. Canlı çağrı ve Nexus yazımı yoktur. Yayımlanmış göç baytları 0.1.108 ile aynıdır.

0.1.115 durur. Çıkış 0 yükseltme tamam. Çıkış 1 başlamadı. Çıkış 2 geri alındı. Çıkış 3 geri alma da başarısız.

## Windows bilet okuma

`bilet_oku` üst dizin kipini yalnız POSIX'te denetler. `st_mode & 0o022` ve yapışkan bit bu daldadır. Windows'ta dizin kipi `attributes_to_mode` yüzünden salt okunur olmayan her dizinde `0o40777` görünür. O denetim 0.1.108'den beri her dosyada `ValueError('acl')` üretiyordu. Prova çıkış 1, yükseltme çıkış 2, açılış sağlığı `503` ve `BILET_EKSIK` buradan geliyordu.

Windows yolu dosya ACL'si ve reparse zinciridir. `access_is_private` ile `reddet_reparse_zinciri` durur. `assert_secret_acl` gevşetilmedi. `0o077` denetimleri `dosya_acl` ve `clm_gate` içinde zaten Windows dalından sonradır. `S_IWOTH` ve `S_IWGRP` başka dosyada yoktur.

Bilet okunamazsa süreç `karar_bilet` boş bırakır ve günlük yazar: `karar bileti okunamadi kod=acl` veya `kod=bilet`. Günlükte bilet gövdesi yoktur.

## Canlı karar.bilet

Canlı `sir\karar.bilet` olduğu gibi benimsenir. 0.1.100 bu dosyayı ne açılışta ne istekte okur. PID 8812 etkilenmez. Bu paket dosyayı yalnız süreç açılırken bir kez okur. Gözlenen uzunluk 66, 64 onaltılık karakter ve CRLF ile uyumludur. Bu yazıcı tek LF ile 65 bayt üretir.

## Resmî provadan önce salt okuma

BPCLM'de, resmî provadan önce, canlı `sir\` yolunu vermeden geçici özel dosyada deneyin. `$PaketKok` 0.1.116 paket köküdür. Canlı kurulum kökü ve canlı `sir\` bu komutta yoktur.

```powershell
$PaketKok = "<0.1.116 paket koku>"
$Python = Join-Path $PaketKok ".venv\Scripts\python.exe"
$deneme = Join-Path ([IO.Path]::GetTempPath()) ("mdorm-bilet-dene-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Force -Path (Join-Path $deneme "sir") | Out-Null
$env:PYTHONPATH = $PaketKok
$env:MDORM_BILET_DENEME = Join-Path $deneme "sir\karar.bilet"
try {
    & $Python -s -c "import os; from pathlib import Path; from mdorm.grants import bilet_dosyaya, bilet_oku; p=Path(os.environ['MDORM_BILET_DENEME']); bilet_dosyaya(p, 'ab'*32); deger=bilet_oku(p); print('BILET_OK' if deger=='ab'*32 else 'BILET_KALDI')"
} finally {
    Remove-Item -LiteralPath $deneme -Recurse -Force -ErrorAction SilentlyContinue
    Remove-Item Env:MDORM_BILET_DENEME -ErrorAction SilentlyContinue
}
```

Beklenen satır `BILET_OK`. Başka satır resmî provayı başlatmaz. Bu komut burada çalıştırılmaz.

## Prova sırası ve geçici dosya

Canlı `sir\` karşılaştırması `prova-kaydet` öncesindedir. Fark varsa `yerinde-prova.json` yazılmaz. Varsa silinir. Taslak JSON `finally` içinde silinir.

`%TEMP%\mdorm-klon-*` dizini ve klon envanter taslağı başarıda ve başarısızlıkta `finally` ile silinir. Canlı `sir\` silinmez. `mdorm_restore_114` otomatik silinmez. İncelemeden sonra elle `DROP DATABASE mdorm_restore_114;` bu notta komuttur ve burada çalıştırılmaz.

## Yazma hatası etiketi

Var olan dosya yazılamazsa `OSError` işletim sisteminin döndürdüğü `WinError` ve `errno` değerini taşır. İşletim sistemi kodu yoksa metin `WinError 5` kalır. Salt okunur, başka sahip veya devralınmış ACL cümlesi durur.

## Bu konaktaki test

PostgreSQL `max_connections=100`. Suite taze kümede, açılan zip, resmi kurulum uzantıları süper kullanıcıya ait, ağ kapalı, boş pip önbelleği, `/tmp/mdorm-venv` yok. İki kez: `PGTZ=UTC` ve `PGTZ=Europe/Istanbul`.

Çıkış 0, her iki saat diliminde: 462 geçti, 0 kaldı, 0 hata, 1 atlandı, 463 toplandı.

Tek atlama: `tests/test_rabbit_lab.py`.
