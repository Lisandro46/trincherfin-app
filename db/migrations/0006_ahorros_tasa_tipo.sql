-- La tasa anual de un ahorro puede ser TNA (interés simple, plazo fijo) o
-- TEA (compuesta, como la informan los FCI tipo Cocos Pesos Plus).
-- Va en migración propia porque 0005 ya está aplicada y es inmutable.

ALTER TABLE public.ahorros
    ADD COLUMN tasa_tipo TEXT NOT NULL DEFAULT 'TNA'
    CHECK (tasa_tipo IN ('TNA', 'TEA'));
