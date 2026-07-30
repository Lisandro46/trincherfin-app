-- LEGACY PRE-LEDGER: Migración 002 — tabla de facturas pendientes (preguntar por Telegram).
-- Aplicar en el server con:
--   docker compose exec -T postgres psql -U trincherfin -d trincherfin < db/migrations/002_pendientes.sql

CREATE TABLE IF NOT EXISTS pendientes (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ref_externa  TEXT UNIQUE,
    beneficiario TEXT,
    categoria    TEXT DEFAULT 'otros',
    clase        TEXT,
    cuenta       TEXT DEFAULT 'otro',
    moneda       TEXT DEFAULT 'ARS',
    descripcion  TEXT,
    fecha        DATE DEFAULT CURRENT_DATE,
    estado       TEXT NOT NULL DEFAULT 'esperando' CHECK (estado IN ('esperando', 'resuelto')),
    created_at   TIMESTAMPTZ DEFAULT now()
);
