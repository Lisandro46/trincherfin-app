-- LEGACY PRE-LEDGER: Migración 003 — desglose de tarjetas (total + composición).
-- Aplicar en el server con:
--   docker compose exec -T postgres psql -U trincherfin -d trincherfin < db/migrations/003_tarjeta_items.sql

CREATE TABLE IF NOT EXISTS tarjeta_items (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tarjeta      TEXT NOT NULL,
    resumen_mes  TEXT NOT NULL,
    fecha        DATE,
    comercio     TEXT,
    monto        NUMERIC(14,2),
    moneda       TEXT DEFAULT 'ARS',
    tipo         TEXT DEFAULT 'consumo' CHECK (tipo IN ('consumo', 'impuesto', 'interes', 'pago')),
    nota         TEXT,
    ref_externa  TEXT UNIQUE,
    created_at   TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_ti_resumen ON tarjeta_items (tarjeta, resumen_mes);
