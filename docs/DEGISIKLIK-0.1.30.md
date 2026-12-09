# MDORM 0.1.30.dev0 değişiklik notu

0.1.29.dev0 üzerine yalnız süreç kapsamı testi sağlamlaştırıldı. Ürün davranışı, 0001–0009 göçleri, `tool_pin`, `app.launch` ve `mdorm_guard` aynıdır. Üretim, UAT ve 86 madde kabulü değildir.

## Kök neden

Bağımsız inceleme 0.1.29 için KOŞULLU verdi. Başka bir Linux konakta `pytest` 149 geçti, 1 kaldı, 4 atlandı. Kalan test `tests/test_process_scope.py::test_gercek_proc_komut_satiri_yalniz_adayda` idi.

0.1.29, `/bin/sleep` yerine `sys.executable` dosyasını geçici `python.exe` yoluna kopyalıyordu. O konaktaki CPython, prefix ve standart kütüphaneyi kopyanın yanından aradı, `Could not find platform independent libraries <prefix>` ve `ModuleNotFoundError: No module named 'encodings'` ile hemen çıktı. Süreç bitince `/proc/<pid>/exe` kayboldu. stderr yutulduğu için pytest çıktısında önek hatası görünmedi. `plan_command_scope` çalışmadan test düzeni düştü.

## Düzeltme

Aday süreç hâlâ kurulum `.venv` altındaki yürütülebilir yoldur; kapsam kararı bu yolu okur. Kopya, gerçek yorumlayıcının çözülmüş dosyasıdır. `PYTHONHOME` süreç ortamında `sys.base_prefix` olur; standart kütüphane kopyanın yanından aranmaz. Argümanlar `mdorm-aday-runtime`, `mdorm-aday-pg` ve `mdorm-yabanci` ile ayrılır. Süreç hemen çıkarsa stderr ile test kalır. Atlama veya sahte geçiş yoktur.

## Bu konaktaki test

Linux, PostgreSQL 16, ICU `tr-TR`. `pytest tests`: 150 geçti, 0 kaldı, 4 atlandı. Toplam 154.

Atlananlar geçti sayılmaz:

- `tests/test_rabbit_lab.py`: RabbitMQ broker yok.
- `tests/test_launch_port.py`, `tests/test_pinned_pipeline.py`, `tests/test_stamp_bridge.py`: PowerShell yok. Windows PowerShell 5.1 kanıtı değildir.
