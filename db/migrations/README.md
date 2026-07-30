# Cadena de migraciones

Este directorio es la única fuente ejecutable del esquema de TrincherFIN.

- Los nombres siguen `NNNN_nombre.sql`, comenzando en `0001` y sin huecos.
- Cada archivo aplicado es inmutable: el runner registra su SHA-256 canónico.
- Cada migración se ejecuta en una transacción administrada por el runner; no
  debe contener `BEGIN`, `COMMIT` ni `ROLLBACK` propios.
- Una base con objetos pero sin `schema_migrations` se rechaza. La primera
  adopción de producción exige `--adopt-current` y validación contractual.

Para cambios futuros se agrega un nuevo archivo; nunca se edita uno aplicado.

El servicio `migrate` corre automáticamente antes de la API. Para el primer
despliegue sobre la base auditada de producción se usa una sola vez:

```bash
docker compose build api migrate
docker compose run --rm migrate --adopt-current
docker compose up -d
```
