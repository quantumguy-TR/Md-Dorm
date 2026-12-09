-- Temsil tutarı. NULL tavan, limitsiz değilse bilinmeyen limittir.
ALTER TABLE representation_authority
  ADD COLUMN unlimited boolean NOT NULL DEFAULT false;

ALTER TABLE representation_authority
  ADD CONSTRAINT representation_unlimited_limit
  CHECK (unlimited = false OR amount_limit IS NULL);
