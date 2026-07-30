-- LEGACY PRE-LEDGER: Fecha de cierre del resumen de tarjeta (nullable).
-- Solo la usan los consumos de tarjeta cargados por PDF; el resto queda NULL.
-- Idempotente: se puede correr varias veces sin efecto.
ALTER TABLE transactions ADD COLUMN IF NOT EXISTS cierre DATE;
