-- LEGACY PRE-LEDGER: Migración 001 — agregar columna beneficiario a una DB ya existente.
-- Aplicar en el server con:
--   docker compose exec -T postgres psql -U trincherfin -d trincherfin < db/migrations/001_beneficiario.sql

ALTER TABLE transactions ADD COLUMN IF NOT EXISTS beneficiario TEXT;
