-- Módulo Ahorro: tenencias (USD, plazo fijo, bonos, fondo, otro) con aporte
-- registrado. La valorización y el rendimiento se calculan al consultar,
-- usando el Pulso (dólar y panel de bonos); acá solo se guarda lo aportado.

CREATE TABLE public.ahorros (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tipo_activo    TEXT NOT NULL
                   CHECK (tipo_activo IN ('usd', 'plazo_fijo', 'bono', 'fondo', 'otro')),
    descripcion    TEXT NOT NULL,
    simbolo        TEXT,
    moneda_aporte  TEXT NOT NULL DEFAULT 'ARS'
                   CHECK (moneda_aporte IN ('ARS', 'USD')),
    monto_aporte   NUMERIC(14,2) NOT NULL CHECK (monto_aporte > 0),
    cantidad       NUMERIC(18,4) CHECK (cantidad > 0),
    tasa           NUMERIC(6,2) CHECK (tasa >= 0),
    valor_manual   NUMERIC(14,2) CHECK (valor_manual >= 0),
    fecha_aporte   DATE NOT NULL DEFAULT current_date,
    vencimiento    DATE,
    cerrado        BOOLEAN NOT NULL DEFAULT false,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
