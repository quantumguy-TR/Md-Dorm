-- 0.1.180: altın kayıt kuralı ve kart sayfası aktarım satırlarını iş ortağına göre okur (30.12.2026).
CREATE INDEX IF NOT EXISTS aktarim_satir_party ON aktarim_satir (party_id, durum) WHERE party_id IS NOT NULL;
