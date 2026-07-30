-- TrincherFIN — baseline versionada posterior a Fase 0.
-- Este archivo es inmutable una vez registrado en schema_migrations.

CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA public;

CREATE TABLE public.transactions (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tipo          TEXT NOT NULL CHECK (tipo IN ('ingreso', 'gasto', 'transferencia')),
    clase         TEXT CHECK (clase IN ('fijo', 'variable')),
    monto         NUMERIC(14,2) NOT NULL CHECK (monto >= 0),
    moneda        TEXT NOT NULL DEFAULT 'ARS' CHECK (moneda IN ('ARS', 'USD')),
    cuenta        TEXT NOT NULL DEFAULT 'efectivo',
    categoria     TEXT NOT NULL DEFAULT 'otros',
    descripcion   TEXT,
    beneficiario  TEXT,
    nota           TEXT,
    fecha          DATE NOT NULL DEFAULT CURRENT_DATE,
    cierre         DATE,
    origen         TEXT NOT NULL DEFAULT 'manual',
    ref_externa    TEXT UNIQUE,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_tx_fecha  ON public.transactions (fecha DESC);
CREATE INDEX idx_tx_tipo   ON public.transactions (tipo);
CREATE INDEX idx_tx_cuenta ON public.transactions (cuenta);
CREATE INDEX idx_tx_moneda ON public.transactions (moneda);

CREATE TABLE public.debts (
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

CREATE TABLE public.pendientes (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    ref_externa   TEXT UNIQUE,
    beneficiario  TEXT,
    categoria     TEXT DEFAULT 'otros',
    clase         TEXT,
    cuenta        TEXT DEFAULT 'otro',
    moneda        TEXT DEFAULT 'ARS',
    descripcion   TEXT,
    fecha          DATE DEFAULT CURRENT_DATE,
    estado         TEXT NOT NULL DEFAULT 'esperando'
                   CHECK (estado IN ('esperando', 'resuelto')),
    created_at     TIMESTAMPTZ DEFAULT now()
);

CREATE VIEW public.v_balance_mes AS
SELECT
    date_trunc('month', fecha)::date AS mes,
    moneda,
    SUM(monto) FILTER (WHERE tipo = 'ingreso') AS ingresos,
    SUM(monto) FILTER (WHERE tipo = 'gasto') AS gastos,
    COALESCE(SUM(monto) FILTER (WHERE tipo = 'ingreso'), 0)
      - COALESCE(SUM(monto) FILTER (WHERE tipo = 'gasto'), 0) AS balance
FROM public.transactions
WHERE tipo IN ('ingreso', 'gasto')
GROUP BY 1, 2
ORDER BY 1 DESC, 2;

CREATE VIEW public.v_gastos_categoria AS
SELECT
    date_trunc('month', fecha)::date AS mes,
    categoria,
    moneda,
    clase,
    SUM(monto) AS total
FROM public.transactions
WHERE tipo = 'gasto'
GROUP BY 1, 2, 3, 4
ORDER BY 1 DESC, total DESC;

CREATE VIEW public.v_saldo_cuenta AS
SELECT
    cuenta,
    moneda,
    COALESCE(SUM(monto) FILTER (WHERE tipo = 'ingreso'), 0)
      - COALESCE(SUM(monto) FILTER (WHERE tipo = 'gasto'), 0) AS neto
FROM public.transactions
GROUP BY cuenta, moneda
ORDER BY cuenta, moneda;
