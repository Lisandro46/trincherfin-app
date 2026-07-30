-- LEGACY PRE-LEDGER: Limpieza ÚNICA de consumos de tarjeta ya cargados.
-- El parser corregido solo arregla cargas NUEVAS (ref_externa + ON CONFLICT DO NOTHING
-- no actualiza filas existentes). Esto normaliza lo que ya está en la base.
-- Idempotente: correrlo dos veces no rompe nada.
-- HACÉ BACKUP ANTES:  docker compose exec postgres pg_dump -U trincherfin trincherfin > backup_pre006.sql

BEGIN;

-- 1) Sacar cola de porcentaje/paréntesis: 'IVA RG 4240 21%(' → 'IVA RG 4240'
UPDATE transactions
   SET beneficiario = regexp_replace(beneficiario, '\s*\d+([.,]\d+)?\s*%.*$', '')
 WHERE cuenta = 'tarjeta_credito' AND beneficiario ~ '%';

-- 2) Sacar número de cuenta/comprobante pegado: 'CABLESAT TV SRL 000000000001008' → 'CABLESAT TV SRL'
UPDATE transactions
   SET beneficiario = regexp_replace(beneficiario, '\s+\d{6,}\s*$', '')
 WHERE cuenta = 'tarjeta_credito' AND beneficiario ~ '\d{6,}\s*$';

-- 3) Sacar prefijo de Mercado Pago: 'MERPAGO*LUCIANA' → 'LUCIANA'
UPDATE transactions
   SET beneficiario = regexp_replace(beneficiario, '^MERPAGO\*?\s*', '', 'i')
 WHERE cuenta = 'tarjeta_credito' AND beneficiario ILIKE 'MERPAGO%';

-- 4) Sacar símbolos/paréntesis/espacios colgando al final
UPDATE transactions
   SET beneficiario = regexp_replace(beneficiario, '[\s($]+$', '')
 WHERE cuenta = 'tarjeta_credito' AND beneficiario ~ '[\s($]$';

-- 5) Recategorizar intereses y punitorios (hoy caen en 'varios')
UPDATE transactions
   SET categoria = 'intereses'
 WHERE cuenta = 'tarjeta_credito'
   AND (beneficiario ILIKE 'INTERES%' OR beneficiario ILIKE 'PUNIT%');

-- 6) Netflix → suscripciones
UPDATE transactions
   SET categoria = 'suscripciones'
 WHERE cuenta = 'tarjeta_credito' AND beneficiario ILIKE 'NETFLIX%';

-- 7) Backfill de cierre para los resúmenes conocidos (de los PDFs).
--    fecha = vencimiento del resumen; cierre tomado del PDF/resumen correspondiente.
UPDATE transactions SET cierre = DATE '2026-04-23'
 WHERE cuenta = 'tarjeta_credito' AND fecha = DATE '2026-05-04' AND cierre IS NULL;   -- Resumen 2026-05
UPDATE transactions SET cierre = DATE '2026-05-21'
 WHERE cuenta = 'tarjeta_credito' AND fecha = DATE '2026-06-02' AND cierre IS NULL;   -- Resumen 2026-06
UPDATE transactions SET cierre = DATE '2026-06-25'
 WHERE cuenta = 'tarjeta_credito' AND fecha = DATE '2026-07-06' AND cierre IS NULL;   -- Resumen 2026-07

COMMIT;

-- Verificación sugerida (que los totales por resumen sigan cuadrando):
--   SELECT fecha, cierre, count(*), sum(monto)
--     FROM transactions WHERE cuenta='tarjeta_credito' AND moneda='ARS'
--    GROUP BY fecha, cierre ORDER BY fecha;
