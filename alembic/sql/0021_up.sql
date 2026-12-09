-- Lokasyon ve organizasyon kapsamı. DELETE yoktur. Eski lokasyon, bağlı taraftan türer.

ALTER TABLE location ADD COLUMN scope_sektor text[] NOT NULL DEFAULT '{}';
ALTER TABLE location ADD COLUMN scope_firma text[] NOT NULL DEFAULT '{}';
ALTER TABLE org_unit ADD COLUMN scope_sektor text[] NOT NULL DEFAULT '{}';
ALTER TABLE org_unit ADD COLUMN scope_firma text[] NOT NULL DEFAULT '{}';

UPDATE location AS l
SET scope_sektor = p.scope_sektor,
    scope_firma = p.scope_firma
FROM party AS p
WHERE l.party_id = p.id;
