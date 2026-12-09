from mdorm.traceability import build_report


def test_izlenebilirlik_kabul_iddiasi_yok():
    report = build_report()
    assert report["kabul_iddiasi"] is False
    assert report["testi_olmayan_iddia"] == []
    assert report["kodda_olup_kayitsiz"] == []
    assert report["izin_disi"] == []
    assert report["davranisi_test_edilen"] >= 10
