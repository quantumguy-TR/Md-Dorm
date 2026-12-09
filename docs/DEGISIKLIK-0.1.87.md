# MDORM 0.1.87.dev0 değişiklik notu

DEV dilimidir. Canlı çağrı yoktur. 0.1.86 durur.

- Geri alma, yedeğe yazılmış eski `02_grant_app.sql` dosyasını uygular. Olmayan tablo atlanır. Var olan her tablo yetkilendirilir.
- Eski sürecin yetki denetimi, şemada olmayan tablonun satırını yoruma alınmış dosyadan okur. Özgün kopya `backup/yerinde-onceki-grant.sql` içindedir.
- `Yukselt-Canli` ara `Geri alma ESIT` satırını yazmaz. Cümle yalnız sağlık 200 ve beklenen sürümden sonra gelir. Aksi halde `KALDI` ve çıkış 1.
- Sağlayıcı süresi bakiye okumasını da sayar. `nan`, `inf` ve pozitif olmayan zaman aşımı reddedilir.
- Üretilen OpenAPI `kanit_id` alanında `minLength` 1 vardır.
- `test_geri_085` yorumlayıcıyı `sys.executable` ile seçer. Windows kurulumunda kopya ve `pyvenv.cfg` kullanılır.
