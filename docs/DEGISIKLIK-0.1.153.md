# MDORM 0.1.153.dev0 değişiklikleri

- Toplu terfide var olan iş ortağına başka firmadan bağ eklenince, o firma/sektör çifti kaydın görünürlük kapsamına (scope_sektor, scope_firma) da eklenir ve yeni sürüm (entity_version) yazılır. Önceden yalnız firma bağı ekleniyordu; yalnız o sektörü gören kullanıcı kaydı göremiyordu.
- Yeni komut `aktarim kapsam-onar [--kuru]`: 0.1.152 ve öncesindeki terfilerde eksik kalan kapsamları onarır; `--kuru` yalnız sayar. Her onarım bir sürüm ve tek bir denetim satırı (AKTARIM_KAPSAM_ONAR) yazar.
- Göç yok.
