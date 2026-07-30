from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path


API_DIR = Path(__file__).resolve().parents[1]
REPOSITORY_ROOT = API_DIR.parent
sys.path.insert(0, str(API_DIR))

import migrations  # noqa: E402


class MigrationDiscoveryTests(unittest.TestCase):
    def _directory(self) -> tuple[tempfile.TemporaryDirectory[str], Path]:
        temporary = tempfile.TemporaryDirectory()
        return temporary, Path(temporary.name)

    def test_discovers_a_contiguous_chain(self) -> None:
        temporary, directory = self._directory()
        self.addCleanup(temporary.cleanup)
        (directory / "0001_base.sql").write_text("SELECT 1;\n", encoding="utf-8")
        (directory / "0002_next.sql").write_text("SELECT 2;\n", encoding="utf-8")

        chain = migrations.discover_migrations(directory)

        self.assertEqual([item.identifier for item in chain], ["0001_base", "0002_next"])

    def test_rejects_a_gap(self) -> None:
        temporary, directory = self._directory()
        self.addCleanup(temporary.cleanup)
        (directory / "0001_base.sql").write_text("SELECT 1;\n", encoding="utf-8")
        (directory / "0003_gap.sql").write_text("SELECT 3;\n", encoding="utf-8")

        with self.assertRaisesRegex(migrations.MigrationError, "contigua"):
            migrations.discover_migrations(directory)

    def test_rejects_duplicate_versions(self) -> None:
        temporary, directory = self._directory()
        self.addCleanup(temporary.cleanup)
        (directory / "0001_base.sql").write_text("SELECT 1;\n", encoding="utf-8")
        (directory / "0001_other.sql").write_text("SELECT 2;\n", encoding="utf-8")

        with self.assertRaisesRegex(migrations.MigrationError, "duplicada"):
            migrations.discover_migrations(directory)

    def test_rejects_invalid_sql_filename(self) -> None:
        temporary, directory = self._directory()
        self.addCleanup(temporary.cleanup)
        (directory / "1_bad.sql").write_text("SELECT 1;\n", encoding="utf-8")

        with self.assertRaisesRegex(migrations.MigrationError, "Nombre"):
            migrations.discover_migrations(directory)

    def test_rejects_migration_owned_transactions(self) -> None:
        temporary, directory = self._directory()
        self.addCleanup(temporary.cleanup)
        (directory / "0001_base.sql").write_text(
            "BEGIN;\nSELECT 1;\nCOMMIT;\n", encoding="utf-8"
        )

        with self.assertRaisesRegex(migrations.MigrationError, "transaccional"):
            migrations.discover_migrations(directory)

    def test_rejects_transaction_control_obscured_or_after_other_sql(self) -> None:
        cases = {
            "leading_block_comment": "/* x */ BEGIN;",
            "comment_before_semicolon": "BEGIN /* x */;",
            "start_split_by_comment": "SELECT 1; START/* x */TRANSACTION;",
            "commit_after_same_line_statement": "SELECT 1; COMMIT WORK;",
            "rollback_after_comments": "SELECT 1; -- x\n/* y */ ROLLBACK TRANSACTION;",
        }
        for name, sql in cases.items():
            with self.subTest(name=name), tempfile.TemporaryDirectory() as temporary:
                directory = Path(temporary)
                (directory / "0001_base.sql").write_text(sql, encoding="utf-8")

                with self.assertRaisesRegex(migrations.MigrationError, "transaccional"):
                    migrations.discover_migrations(directory)

    def test_allows_transaction_words_inside_comments_and_quoted_values(self) -> None:
        temporary, directory = self._directory()
        self.addCleanup(temporary.cleanup)
        (directory / "0001_base.sql").write_text(
            """
            -- BEGIN; START TRANSACTION;
            /* outer COMMIT; /* nested ROLLBACK; */ BEGIN; */
            CREATE TABLE sample (
                value text DEFAULT 'BEGIN; COMMIT; START TRANSACTION; ROLLBACK;'
            );
            SELECT E'BEGIN; it\\'s still not a COMMIT;';
            SELECT "ROLLBACK" FROM sample;
            DO $body$
            BEGIN
                RAISE NOTICE 'START TRANSACTION; COMMIT;';
            END;
            $body$;
            """,
            encoding="utf-8",
        )

        chain = migrations.discover_migrations(directory)

        self.assertEqual([item.identifier for item in chain], ["0001_base"])

    def test_checksum_is_identical_for_lf_and_crlf(self) -> None:
        temporary, directory = self._directory()
        self.addCleanup(temporary.cleanup)
        path = directory / "0001_base.sql"
        path.write_bytes(b"SELECT 1;\nSELECT 2;\n")
        checksum_lf = migrations.discover_migrations(directory)[0].checksum
        path.write_bytes(b"SELECT 1;\r\nSELECT 2;\r\n")
        checksum_crlf = migrations.discover_migrations(directory)[0].checksum

        self.assertEqual(checksum_lf, checksum_crlf)

    def test_rejects_utf8_bom(self) -> None:
        temporary, directory = self._directory()
        self.addCleanup(temporary.cleanup)
        (directory / "0001_base.sql").write_bytes(b"\xef\xbb\xbfSELECT 1;\n")

        with self.assertRaisesRegex(migrations.MigrationError, "BOM"):
            migrations.discover_migrations(directory)

    def test_decodes_pg_catalog_internal_char_from_asyncpg(self) -> None:
        self.assertEqual(migrations._pg_catalog_char(b"r"), "r")
        self.assertEqual(migrations._pg_catalog_char("v"), "v")


class ConnectionConfigurationTests(unittest.TestCase):
    def test_pg_kwargs_preserve_url_reserved_password_characters(self) -> None:
        password = "test@:/#%password"

        result = migrations.database_connect_kwargs(
            environ={
                "PGHOST": "postgres",
                "PGPORT": "5432",
                "PGUSER": "trincherfin",
                "PGPASSWORD": password,
                "PGDATABASE": "trincherfin",
            }
        )

        self.assertEqual(
            result,
            {
                "host": "postgres",
                "port": 5432,
                "user": "trincherfin",
                "password": password,
                "database": "trincherfin",
            },
        )

    def test_database_url_remains_compatible_and_has_precedence(self) -> None:
        result = migrations.database_connect_kwargs(
            "postgresql://example.invalid/db",
            environ={"DATABASE_URL": "postgresql://ignored.invalid/db"},
        )

        self.assertEqual(result, {"dsn": "postgresql://example.invalid/db"})

    def test_environment_database_url_remains_compatible(self) -> None:
        result = migrations.database_connect_kwargs(
            environ={"DATABASE_URL": "postgresql://example.invalid/db"}
        )

        self.assertEqual(result, {"dsn": "postgresql://example.invalid/db"})

    def test_rejects_incomplete_pg_configuration(self) -> None:
        with self.assertRaisesRegex(migrations.MigrationError, "PGPASSWORD"):
            migrations.database_connect_kwargs(
                environ={
                    "PGHOST": "postgres",
                    "PGPORT": "5432",
                    "PGUSER": "trincherfin",
                    "PGDATABASE": "trincherfin",
                }
            )

    def test_rejects_invalid_pg_port(self) -> None:
        with self.assertRaisesRegex(migrations.MigrationError, "PGPORT"):
            migrations.database_connect_kwargs(
                environ={
                    "PGHOST": "postgres",
                    "PGPORT": "not-a-port",
                    "PGUSER": "trincherfin",
                    "PGPASSWORD": "password",
                    "PGDATABASE": "trincherfin",
                }
            )

    def test_definition_canonicalization_ignores_whitespace_and_public_qualification(self) -> None:
        self.assertEqual(
            migrations.canonicalize_database_definition(
                " CREATE INDEX idx ON public.transactions  (id)\n"
            ),
            "CREATE INDEX idx ON transactions (id)",
        )

    def test_definition_canonicalization_preserves_string_literal_semantics(self) -> None:
        self.assertEqual(
            migrations.canonicalize_database_definition(
                " CHECK (value = 'public.a  b''c')  "
            ),
            "CHECK (value = 'public.a  b''c')",
        )

    def test_default_normalization_preserves_literal_case(self) -> None:
        uppercase = migrations._normalize_default(" 'ARS' :: TEXT ")
        lowercase = migrations._normalize_default(" 'ars' :: text ")

        self.assertEqual(uppercase, "'ARS'")
        self.assertEqual(lowercase, "'ars'")
        self.assertNotEqual(uppercase, lowercase)

    def test_default_normalization_only_changes_sql_outside_literals(self) -> None:
        self.assertEqual(
            migrations._normalize_default(
                " COALESCE ( 'A ::text  B''C' :: pg_catalog.text, $tag$D ::TEXT  E$tag$ ) "
            ),
            "coalesce('A ::text  B''C',$tag$D ::TEXT  E$tag$)",
        )


class AppliedHistoryTests(unittest.TestCase):
    @staticmethod
    def _chain(size: int = 2) -> list[migrations.Migration]:
        return [
            migrations.Migration(
                version=version,
                name=f"migration_{version}",
                checksum=f"{version:064x}",
                sql=f"SELECT {version};\n",
                path=Path(f"{version:04d}_migration_{version}.sql"),
            )
            for version in range(1, size + 1)
        ]

    def test_returns_only_pending_suffix(self) -> None:
        chain = self._chain(3)
        applied = [
            migrations.AppliedMigration(1, chain[0].name, chain[0].checksum),
            migrations.AppliedMigration(2, chain[1].name, chain[1].checksum),
        ]

        pending = migrations.validate_applied_history(chain, applied)

        self.assertEqual([item.version for item in pending], [3])

    def test_rejects_database_ahead_of_application(self) -> None:
        chain = self._chain(1)
        applied = [
            migrations.AppliedMigration(1, chain[0].name, chain[0].checksum),
            migrations.AppliedMigration(2, "future", "f" * 64),
        ]

        with self.assertRaisesRegex(migrations.MigrationError, "adelantada"):
            migrations.validate_applied_history(chain, applied)

    def test_rejects_ledger_gap(self) -> None:
        chain = self._chain(3)
        applied = [
            migrations.AppliedMigration(1, chain[0].name, chain[0].checksum),
            migrations.AppliedMigration(3, chain[2].name, chain[2].checksum),
        ]

        with self.assertRaisesRegex(migrations.MigrationError, "huecos"):
            migrations.validate_applied_history(chain, applied)

    def test_rejects_name_mismatch(self) -> None:
        chain = self._chain(1)
        applied = [migrations.AppliedMigration(1, "renamed", chain[0].checksum)]

        with self.assertRaisesRegex(migrations.MigrationError, "Nombre alterado"):
            migrations.validate_applied_history(chain, applied)

    def test_rejects_checksum_mismatch(self) -> None:
        chain = self._chain(1)
        applied = [migrations.AppliedMigration(1, chain[0].name, "f" * 64)]

        with self.assertRaisesRegex(migrations.MigrationError, "Checksum alterado"):
            migrations.validate_applied_history(chain, applied)

    def test_rejects_malformed_checksum(self) -> None:
        chain = self._chain(1)
        applied = [migrations.AppliedMigration(1, chain[0].name, "not-a-checksum")]

        with self.assertRaisesRegex(migrations.MigrationError, "Checksum inválido"):
            migrations.validate_applied_history(chain, applied)


class RepositoryBaselineTests(unittest.TestCase):
    def test_active_chain_contains_baseline_and_pulso_bcra(self) -> None:
        directory = REPOSITORY_ROOT / "db" / "migrations"
        chain = migrations.discover_migrations(directory)

        self.assertEqual(
            [item.identifier for item in chain],
            [
                "0001_baseline",
                "0002_pulso_bcra",
                "0003_session_state",
                "0004_presupuestos",
                "0005_ahorros",
                "0006_ahorros_tasa_tipo",
            ],
        )
        self.assertFalse((REPOSITORY_ROOT / "db" / "schema.sql").exists())

    def test_baseline_has_cierre_and_never_creates_tarjeta_items(self) -> None:
        baseline = migrations.discover_migrations(
            REPOSITORY_ROOT / "db" / "migrations"
        )[0].sql

        self.assertRegex(baseline, r"(?im)^\s*cierre\s+DATE\b")
        self.assertNotRegex(
            baseline, r"(?im)^\s*CREATE\s+TABLE\s+(?:public[.])?tarjeta_items\b"
        )

    def test_legacy_sql_is_outside_the_executable_directory(self) -> None:
        legacy = REPOSITORY_ROOT / "db" / "legacy_migrations"

        self.assertEqual(len(list(legacy.glob("[0-9][0-9][0-9]_*.sql"))), 8)
        self.assertFalse(any((REPOSITORY_ROOT / "db" / "migrations").glob("00[2-7]_*.sql")))


if __name__ == "__main__":
    unittest.main()
