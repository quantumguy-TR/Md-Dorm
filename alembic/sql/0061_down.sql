-- 0061 inişi 0060 işlevlerine döner. Yeni tetikler kalkar.

DROP TRIGGER IF EXISTS mdorm_sentetik_sil ON public.configurable_value;
DROP TRIGGER IF EXISTS mdorm_sentetik_sil_truncate ON public.configurable_value;
DROP TRIGGER IF EXISTS mdorm_sentetik_sil ON public.contract_type;
DROP TRIGGER IF EXISTS mdorm_sentetik_sil_truncate ON public.contract_type;
DROP TRIGGER IF EXISTS mdorm_sentetik_sil ON public.grup_sirket;
DROP TRIGGER IF EXISTS mdorm_sentetik_sil_truncate ON public.grup_sirket;
DROP TRIGGER IF EXISTS mdorm_sentetik_sil ON public.altin_yasam_iz;
DROP TRIGGER IF EXISTS mdorm_sentetik_sil_truncate ON public.altin_yasam_iz;
DROP TRIGGER IF EXISTS mdorm_sentetik_sil ON public.representation_member;
DROP TRIGGER IF EXISTS mdorm_sentetik_sil_truncate ON public.representation_member;
DROP TRIGGER IF EXISTS mdorm_altin_yasam_sil ON public.altin_yasam;
DROP TRIGGER IF EXISTS mdorm_altin_yasam_sil_truncate ON public.altin_yasam;

DROP FUNCTION IF EXISTS mdorm_altin_yasam_sil();
DROP FUNCTION IF EXISTS mdorm_sentetik_fiziksel_tutar(text, jsonb, text, text);
