-- LEGACY PRE-LEDGER: último esquema monolítico versionado antes de Fase 1.
-- Archivo histórico; no pertenece a la cadena ejecutable.

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE IF NOT EXISTS transactions (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tipo          TEXT NOT NULL CHECK (tipo IN ('ingreso', 'gasto', 'transferencia')),
    clase         TEXT CHECK (clase IN ('fijo', 'variable')),
    monto         NUMERIC(14,2) NOT NULL CHECK (monto >= 0),
    moneda        TEXT NOT NULL DEFAULT 'ARS' CHECK (moneda IN ('ARS', 'USD')),
    cuenta        TEXT NOT NULL DEFAULT 'efectivo',
    categoria     TEXT NOT NULL DEFAULT 'otros',
    descripcion   TEXT,
    beneficiario  TEXT,
    nota          TEXT,
    fecha         DATE NOT NULL DEFAULT CURRENT_DATE,
    origen        TEXT NOT NULL DEFAULT 'manual',
    ref_externa   TEXT UNIQUE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_tx_fecha  ON transactions (fecha DESC);
CREATE INDEX IF NOT EXISTS idx_tx_tipo   ON transactions (tipo);
CREATE INDEX IF NOT EXISTS idx_tx_cuenta ON transactions (cuenta);
CREATE INDEX IF NOT EXISTS idx_tx_moneda ON transactions (moneda);

CREATE TABLE IF NOT EXISTS debts (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    descripcion   TEXT NOT NULL,
    total         NUMERIC(14,2),
    monto_cuota   NUMERIC(14,2),
    moneda        TEXT NOT NULL DEFAULT 'ARS' CHECK (moneda IN ('ARS', 'USD')),
    cuotas_total  INT,
    cuotas_pagas  INT NOT NULL DEFAULT 0,
    dia_venc      INT CHECK (dia_venc BETWEEN 1 AND 31),
    activo        BOOLEAN NOT NULL DEFAULT TRUE,
    notas         TEXT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS pendientes (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ref_externa   TEXT UNIQUE,
    beneficiario  TEXT,
    categoria     TEXT DEFAULT 'otros',
    clase         TEXT,
    cuenta        TEXT DEFAULT 'otro',
    moneda        TEXT DEFAULT 'ARS',
    descripcion   TEXT,
    fecha         DATE DEFAULT CURRENT_DATE,
    estado        TEXT NOT NULL DEFAULT 'esperando'
                  CHECK (estado IN ('esperando', 'resuelto')),
    created_at    TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS tarjeta_items (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tarjeta       TEXT NOT NULL,
    resumen_mes   TEXT NOT NULL,
    fecha         DATE,
    comercio      TEXT,
    monto         NUMERIC(14,2),
    moneda        TEXT DEFAULT 'ARS',
    tipo          TEXT DEFAULT 'consumo'
                  CHECK (tipo IN ('consumo', 'impuesto', 'interes', 'pago')),
    nota          TEXT,
    ref_externa   TEXT UNIQUE,
    created_at    TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_ti_resumen
    ON tarjeta_items (tarjeta, resumen_mes);

CREATE OR REPLACE VIEW v_balance_mes AS
SELECT
    date_trunc('month', fecha)::date AS mes,
    moneda,
    SUM(monto) FILTER (WHERE tipo = 'ingreso') AS ingresos,
    SUM(monto) FILTER (WHERE tipo = 'gasto') AS gastos,
    COALESCE(SUM(monto) FILTER (WHERE tipo = 'ingreso'), 0)
      - COALESCE(SUM(monto) FILTER (WHERE tipo = 'gasto'), 0) AS balance
FROM transactions
WHERE tipo IN ('ingreso', 'gasto')
GROUP BY 1, 2
ORDER BY 1 DESC, 2;

CREATE OR REPLACE VIEW v_gastos_categoria AS
SELECT
    date_trunc('month', fecha)::date AS mes,
    categoria,
    moneda,
    clase,
    SUM(monto) AS total
FROM transactions
WHERE tipo = 'gasto'
GROUP BY 1, 2, 3, 4
ORDER BY 1 DESC, total DESC;

CREATE OR REPLACE VIEW v_saldo_cuenta AS
SELECT
    cuenta,
    moneda,
    COALESCE(SUM(monto) FILTER (WHERE tipo = 'ingreso'), 0)
      - COALESCE(SUM(monto) FILTER (WHERE tipo = 'gasto'), 0) AS neto
FROM transactions
GROUP BY cuenta, moneda
ORDER BY cuenta, moneda;
