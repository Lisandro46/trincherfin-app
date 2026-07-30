# Migraciones históricas pre-ledger

Estos archivos documentan los cambios que se aplicaron manualmente antes de que
TrincherFIN incorporara un ledger de migraciones. **No forman parte de la cadena
ejecutable** y no deben montarse ni reproducirse automáticamente.

`000_schema.sql` conserva el último esquema monolítico; `001` a `007` conservan
los parches manuales posteriores/idempotentes. Juntos se usan únicamente como
fixture de compatibilidad para probar la adopción, nunca como migrador.

La cadena administrada comienza en `../migrations/0001_baseline.sql`, que
representa el contrato vigente al cerrar la Fase 0. La adopción de una base
existente se realiza con
`docker compose run --rm migrate --adopt-current`: primero valida el contrato
completo y luego registra la baseline, sin reejecutar estas SQL.

En particular, `006_limpieza_tarjeta.sql` contiene una limpieza de datos ligada
a resúmenes históricos y transacciones propias. Reejecutarla como migración de
esquema sería incorrecto.
