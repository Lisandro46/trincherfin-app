-- LEGACY PRE-LEDGER: Elimina la tabla deprecada tarjeta_items.
-- Los consumos de tarjeta viven en `transactions` (cuenta=tarjeta_credito) desde el
-- enfoque reunificado. Verificado en producción: 0 filas y ningún endpoint/servicio
-- la usa (el bot de Telegram carga los resúmenes vía POST /tx, no acá).
-- El índice idx_ti_resumen se elimina junto con la tabla. Idempotente.
-- Backup sugerido antes:  docker compose exec postgres pg_dump -U trincherfin trincherfin > backup_pre007.sql
DROP TABLE IF EXISTS tarjeta_items;
