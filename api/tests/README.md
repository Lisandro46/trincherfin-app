# Tests de migraciones

Los tests unitarios no requieren PostgreSQL ni dependencias de terceros:

```bash
python -m unittest discover -s api/tests -p 'test_migrations.py' -v
```

La integración requiere PostgreSQL 16, `asyncpg` y una base descartable. El
runner sólo permite el reset si el nombre de la DB empieza con `test_` o termina
en `_test`, y además exige la confirmación explícita:

```bash
export TEST_DATABASE_URL='postgresql://usuario:clave@127.0.0.1:5432/trincherfin_test'
export TRINCHERFIN_ALLOW_TEST_DB_RESET=1
python -m unittest discover -s api/tests -p 'test_migrations_integration.py' -v
```

Para probar credenciales sin construir un DSN (incluidos `@:/#%`), se puede
usar la variante de variables separadas:

```bash
export TEST_PGHOST=127.0.0.1
export TEST_PGPORT=5432
export TEST_PGUSER=usuario
export TEST_PGPASSWORD='clave@:/#%literal'
export TEST_PGDATABASE=trincherfin_test
export TRINCHERFIN_ALLOW_TEST_DB_RESET=1
python -m unittest discover -s api/tests -p 'test_migrations_integration.py' -v
```

La suite de integración elimina y recrea `public` dentro de esa base de prueba.
No debe apuntarse a una base compartida ni a producción. Valida aplicación desde
cero, segundo apply sin cambios, rechazo de una base poblada sin ledger, adopción
contractual y rechazo de drift sin estampado. También altera, conservando sus
nombres, una constraint, un índice y una vista para verificar que el contrato
detecta cambios semánticos y no sólo cambios de forma.
