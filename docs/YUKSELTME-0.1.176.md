# MDORM 0.1.176.dev0 yükseltme notu

DEV içindir. Göç 0084_kyb_sicil (yalnız `party_sicil` kaynak kısıtı genişler). 0.1.175 kurulu olmalıdır.

Kurulumdan sonra:

1. Anahtarı tek satır olarak `MDORM-145\canli\sir\kyb-radar.key` dosyasına yazın (yalnız sahibi okuyabilmeli). Başlatıcıya ya da komut oturumuna `MDORM_KYB_ENABLED=1` ve `MDORM_KYB_ANAHTAR_DOSYASI=<yol>` ekleyin.
2. `mdorm sicil kyb-tara --kuru --azami 100000` aday sayısını verir.
3. `mdorm sicil kyb-tara --azami 100000 --risk` taramayı yapar (13.500 kart için yaklaşık 4 saat). İlerleme her 100 kartta standart hataya yazılır.
4. `mdorm sicil ozet` ve `mdorm risk ozet` sonuçları sayar.

Geri dönüş: 0084_down kısıtı eski listeye NOT VALID olarak döndürür; KYB satırları silinmez.
