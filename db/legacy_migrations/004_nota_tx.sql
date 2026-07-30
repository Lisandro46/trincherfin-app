-- LEGACY PRE-LEDGER: Migración 004 — nota libre editable en los movimientos.
-- Aplicar en el server con:
--   docker compose exec -T postgres psql -U trincherfin -d trincherfin < db/migrations/004_nota_tx.sql

ALTER TABLE transactions ADD COLUMN IF NOT EXISTS nota TEXT;
