# MDORM 0.1.32.dev0 değişiklik notu

0.1.31.dev0 bağımsız incelemesi KOŞULLU idi. Bu sürüm yalnız o bulguları kapatır. 0001–0010 göçleri, `tool_pin`, `app.launch` ve `mdorm_guard` aynıdır. Üretim, UAT ve 86 madde kabulü değildir.

## Kök neden ve düzeltme

1. Yükleme sınırı dosya tamamen okunduktan sonra bakılıyordu. `Content-Length` 8 MiB artı çok parçalı çerçeveden büyükse gövde okunmaz ve 413 döner. Parça parça okumada sınır aşılınca kalan parça istenmez.

2. `pypdf` ayrıştırmasında sayfa, metin ve süre sınırı yoktu. En çok 40 sayfa, 400000 karakter ve 5 saniye vardır. Süre yalnız bu süreçteki iş parçacığındadır. Aşım veya bozuk PDF `AYRISTIRMA` ve `REVIEW` döner. `karar` yanlıştır. Kısmi sonuç başarı sayılmaz.

3. `GET /sozlesmeler` oturum açan herkese kart kodu yazıyordu. Liste `can_see` ve hukuk görünürlüğü ile süzülür. Kapsam dışı kod basılmaz.

4. `pypdf==6.1.1` `pyproject.toml` bağımlılığına alındı. Kilit satırında `--hash=sha256:7781f99493208a37a7d4275601d883e19af24e62a525c25844d22157c2e4cde7` vardır. Lisans BSD-3-Clause.

5. Test PDF'i WinAnsi yüzünden Türkçe harfleri bozuyordu. `ToUnicode` ile Unicode korunur. `tanımlar` ve `yürürlük` kaynakları CL-01 ve CL-04 ile eşleşir.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 157 geçti, 0 kaldı, 4 atlandı. Toplam 161.

Atlananlar geçti sayılmaz:

- `tests/test_rabbit_lab.py`: `pika` uygulama kilidinde yok.
- `tests/test_launch_port.py`, `tests/test_pinned_pipeline.py`, `tests/test_stamp_bridge.py`: PowerShell yok. Windows PowerShell 5.1 kanıtı değildir.
