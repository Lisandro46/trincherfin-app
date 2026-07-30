-- Presupuestos mensuales por categoría. Un límite por categoría; el gastado
-- del mes se calcula desde transactions al momento de consultar.

CREATE TABLE public.budgets (
    categoria   TEXT PRIMARY KEY,
    monto       NUMERIC(14,2) NOT NULL CHECK (monto > 0),
    moneda      TEXT NOT NULL DEFAULT 'ARS'
                CHECK (moneda IN ('ARS', 'USD')),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
