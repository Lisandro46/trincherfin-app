from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path


API_DIR = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = API_DIR.parent
sys.path.insert(0, str(API_DIR))

import migrations  # noqa: E402


TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "").strip()
TEST_PG_ENV = {
    name: os.environ.get(f"TEST_{name}", "")
    for name in ("PGHOST", "PGPORT", "PGUSER", "PGPASSWORD", "PGDATABASE")
}
HAS_TEST_PG_ENV = all(TEST_PG_ENV.values())
ALLOW_RESET = os.environ.get("TRINCHERFIN_ALLOW_TEST_DB_RESET") == "1"


@unittest.skipUnless(
    (TEST_DATABASE_URL or HAS_TEST_PG_ENV) and ALLOW_RESET,
    "requiere TEST_DATABASE_URL o TEST_PG* y TRINCHERFIN_ALLOW_TEST_DB_RESET=1",
)
class PostgreSQLMigrationIntegrationTests(unittest.IsolatedAsyncioTestCase):
    connection = None

    async def asyncSetUp(self) -> None:
        import asyncpg

        connect_kwargs = (
            {"dsn": TEST_DATABASE_URL}
            if TEST_DATABASE_URL
            else migrations.database_connect_kwargs(environ=TEST_PG_ENV)
        )
        self.connection = await asyncpg.connect(**connect_kwargs)
        # Replica el contexto endurecido usado por el CLI de migraciones.
        await self.connection.execute("SET search_path TO pg_catalog, public")
        database_name = await self.connection.fetchval("SELECT current_database()")
        if not (database_name.startswith("test_") or database_name.endswith("_test")):
            await self.connection.close()
            self.connection = None
            self.fail(
                "El reset de integración sólo se permite en una DB cuyo nombre "
                "empiece por test_ o termine en _test"
            )
        self.chain = migrations.discover_migrations(
            REPOSITORY_ROOT / "db" / "migrations"
        )
        await self._reset_database()

    async def asyncTearDown(self) -> None:
        if self.connection is not None:
            await self._reset_database()
            await self.connection.close()

    async def _reset_database(self) -> None:
        await self.connection.execute("DROP EXTENSION IF EXISTS pgcrypto CASCADE")
        await self.connection.execute("DROP SCHEMA IF EXISTS public CASCADE")
        await self.connection.execute("CREATE SCHEMA public")

    async def _install_unversioned_current_schema(self) -> None:
        async with self.connection.transaction():
            await self.connection.execute(self.chain[0].sql)

    async def test_empty_database_apply_then_noop(self) -> None:
        first = await migrations.apply_migrations(self.connection, self.chain)
        second = await migrations.apply_migrations(self.connection, self.chain)

        self.assertEqual(
            [item.identifier for item in first],
            [
                "0001_baseline",
                "0002_pulso_bcra",
                "0003_session_state",
                "0004_presupuestos",
                "0005_ahorros",
                "0006_ahorros_tasa_tipo",
            ],
        )
        self.assertEqual(second, [])
        self.assertEqual(
            await self.connection.fetchval(
                """
                SELECT data_type
                  FROM information_schema.columns
                 WHERE table_schema = 'public'
                   AND table_name = 'transactions'
                   AND column_name = 'cierre'
                """
            ),
            "date",
        )
        self.assertIsNone(
            await self.connection.fetchval(
                "SELECT to_regclass('public.tarjeta_items')"
            )
        )

    async def test_apply_rejects_populated_database_without_ledger(self) -> None:
        await self.connection.execute("CREATE TABLE public.unknown_table (id integer)")

        with self.assertRaisesRegex(migrations.MigrationError, "--adopt-current"):
            await migrations.apply_migrations(self.connection, self.chain)

        self.assertFalse(await migrations._ledger_exists(self.connection))

    async def test_adopt_is_closed_after_the_initial_migration_cut(self) -> None:
        await self._install_unversioned_current_schema()

        with self.assertRaisesRegex(migrations.MigrationError, "corte inicial 0001"):
            await migrations.adopt_current_database(self.connection, self.chain)
        self.assertFalse(await migrations._ledger_exists(self.connection))

    async def test_legacy_pre_ledger_schema_requires_the_initial_release_tooling(self) -> None:
        legacy_directory = REPOSITORY_ROOT / "db" / "legacy_migrations"
        # Replica el default histórico de psql: pg_catalog queda implícitamente
        # primero para resolución, pero public sigue siendo el schema de creación.
        await self.connection.execute('SET search_path TO "$user", public')
        try:
            for path in sorted(legacy_directory.glob("[0-9][0-9][0-9]_*.sql")):
                await self.connection.execute(path.read_text(encoding="utf-8"))
        finally:
            await self.connection.execute("SET search_path TO pg_catalog, public")

        with self.assertRaisesRegex(migrations.MigrationError, "corte inicial 0001"):
            await migrations.adopt_current_database(self.connection, self.chain)
        self.assertFalse(await migrations._ledger_exists(self.connection))

    async def test_adopt_rejects_post_baseline_chain_without_stamping(self) -> None:
        await self._install_unversioned_current_schema()
        await self.connection.execute("ALTER TABLE transactions DROP COLUMN cierre")

        with self.assertRaisesRegex(migrations.MigrationError, "corte inicial 0001"):
            await migrations.adopt_current_database(self.connection, self.chain)

        self.assertFalse(await migrations._ledger_exists(self.connection))

    async def test_contract_rejects_constraint_semantic_drift_with_same_name(self) -> None:
        await migrations.apply_migrations(self.connection, self.chain)
        await self.connection.execute(
            """
            ALTER TABLE transactions DROP CONSTRAINT transactions_monto_check;
            ALTER TABLE transactions ADD CONSTRAINT transactions_monto_check
                CHECK (monto >= -1);
            """
        )

        with self.assertRaisesRegex(migrations.MigrationError, "definición de constraints"):
            await migrations.assert_database_current(self.connection, self.chain)

    async def test_contract_rejects_default_literal_case_drift(self) -> None:
        await migrations.apply_migrations(self.connection, self.chain)
        await self.connection.execute(
            "ALTER TABLE pendientes ALTER COLUMN moneda SET DEFAULT 'ars'"
        )

        with self.assertRaisesRegex(migrations.MigrationError, "pendientes.moneda"):
            await migrations.assert_database_current(self.connection, self.chain)

    async def test_contract_rejects_index_semantic_drift_with_same_name(self) -> None:
        await migrations.apply_migrations(self.connection, self.chain)
        await self.connection.execute(
            """
            DROP INDEX idx_tx_fecha;
            CREATE INDEX idx_tx_fecha ON transactions (created_at);
            """
        )

        with self.assertRaisesRegex(migrations.MigrationError, "definición de índices"):
            await migrations.assert_database_current(self.connection, self.chain)

    async def test_contract_rejects_view_semantic_drift_with_same_columns(self) -> None:
        await migrations.apply_migrations(self.connection, self.chain)
        await self.connection.execute(
            """
            CREATE OR REPLACE VIEW public.v_saldo_cuenta AS
            SELECT cuenta,
                   moneda,
                   COALESCE(SUM(monto), 0) AS neto
              FROM public.transactions
             GROUP BY cuenta, moneda
             ORDER BY cuenta, moneda;
            """
        )

        with self.assertRaisesRegex(migrations.MigrationError, "definición de vista"):
            await migrations.assert_database_current(self.connection, self.chain)

    async def test_contract_rejects_user_trigger_on_application_table(self) -> None:
        await migrations.apply_migrations(self.connection, self.chain)
        await self.connection.execute(
            """
            CREATE FUNCTION phase1_test_transactions_trigger()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                RETURN NEW;
            END;
            $$;

            CREATE TRIGGER phase1_test_transactions_trigger
            BEFORE INSERT ON transactions
            FOR EACH ROW
            EXECUTE FUNCTION phase1_test_transactions_trigger();
            """
        )

        with self.assertRaisesRegex(migrations.MigrationError, "triggers de usuario"):
            await migrations.assert_database_current(self.connection, self.chain)

    async def test_contract_rejects_enabled_or_forced_rls(self) -> None:
        await migrations.apply_migrations(self.connection, self.chain)
        await self.connection.execute(
            "ALTER TABLE transactions ENABLE ROW LEVEL SECURITY"
        )

        with self.assertRaisesRegex(migrations.MigrationError, "RLS debe estar deshabilitado"):
            await migrations.assert_database_current(self.connection, self.chain)

        await self.connection.execute(
            """
            ALTER TABLE transactions DISABLE ROW LEVEL SECURITY;
            ALTER TABLE transactions FORCE ROW LEVEL SECURITY;
            """
        )
        self.assertFalse(
            await self.connection.fetchval(
                "SELECT relrowsecurity FROM pg_class WHERE oid = 'transactions'::regclass"
            )
        )
        self.assertTrue(
            await self.connection.fetchval(
                "SELECT relforcerowsecurity FROM pg_class WHERE oid = 'transactions'::regclass"
            )
        )

        with self.assertRaisesRegex(migrations.MigrationError, "RLS debe estar deshabilitado"):
            await migrations.assert_database_current(self.connection, self.chain)

    async def test_contract_rejects_policy_even_with_rls_disabled(self) -> None:
        await migrations.apply_migrations(self.connection, self.chain)
        await self.connection.execute(
            """
            CREATE POLICY phase1_test_transactions_policy
                ON transactions
                USING (true)
                WITH CHECK (true);
            """
        )

        with self.assertRaisesRegex(migrations.MigrationError, "policies no permitidas"):
            await migrations.assert_database_current(self.connection, self.chain)

    async def test_contract_rejects_write_guards_on_ledger(self) -> None:
        await migrations.apply_migrations(self.connection, self.chain)
        await self.connection.execute(
            """
            CREATE FUNCTION phase1_test_ledger_trigger()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                RETURN NEW;
            END;
            $$;

            CREATE TRIGGER phase1_test_ledger_trigger
            BEFORE INSERT ON schema_migrations
            FOR EACH ROW
            EXECUTE FUNCTION phase1_test_ledger_trigger();

            ALTER TABLE schema_migrations ENABLE ROW LEVEL SECURITY;
            ALTER TABLE schema_migrations FORCE ROW LEVEL SECURITY;
            CREATE POLICY phase1_test_ledger_policy
                ON schema_migrations
                USING (true)
                WITH CHECK (true);
            """
        )

        with self.assertRaisesRegex(
            migrations.MigrationError,
            "schema_migrations: RLS debe estar deshabilitado",
        ):
            await migrations.assert_database_current(self.connection, self.chain)


if __name__ == "__main__":
    unittest.main()
