"""Versioned PostgreSQL migrations for TrincherFIN.

The default command applies pending migrations to an empty or already-versioned
database. A populated database without the ledger is deliberately rejected;
the first production rollout must use ``--adopt-current`` after a backup.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence


MIGRATION_FILENAME = re.compile(
    r"^(?P<version>[0-9]{4})_(?P<name>[a-z0-9][a-z0-9_]*)[.]sql$"
)
DOLLAR_QUOTE_START = re.compile(r"\$(?:[A-Za-z_][A-Za-z0-9_]*)?\$")
CHECKSUM = re.compile(r"^[0-9a-f]{64}$")
ADVISORY_LOCK_KEY = 0x5452494E43484649  # ASCII-ish: "TRINCHFI", signed bigint-safe.


class MigrationError(RuntimeError):
    """A migration invariant or database contract was violated."""


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    checksum: str
    sql: str
    path: Path

    @property
    def identifier(self) -> str:
        return f"{self.version:04d}_{self.name}"


@dataclass(frozen=True)
class AppliedMigration:
    version: int
    name: str
    checksum: str


@dataclass(frozen=True)
class ColumnSpec:
    data_type: str
    not_null: bool
    default: str | None = None


@dataclass(frozen=True)
class ConstraintSpec:
    kind: str
    definition: str


def canonicalize_sql(raw: bytes, *, source: str = "migration") -> str:
    """Decode UTF-8 and normalize all line endings before hashing/execution."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise MigrationError(f"{source} no está codificada como UTF-8") from exc
    if text.startswith("\ufeff"):
        raise MigrationError(f"{source} contiene BOM; guardarla como UTF-8 sin BOM")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def migration_checksum(sql: str) -> str:
    return hashlib.sha256(sql.encode("utf-8")).hexdigest()


def _migration_sql_tokens(sql: str) -> list[str]:
    """Tokenize executable SQL while treating comments and quoted values as opaque."""
    tokens: list[str] = []
    index = 0
    while index < len(sql):
        if sql.startswith("--", index):
            newline = sql.find("\n", index + 2)
            index = len(sql) if newline < 0 else newline + 1
            continue

        if sql.startswith("/*", index):
            depth = 1
            index += 2
            while index < len(sql) and depth:
                if sql.startswith("/*", index):
                    depth += 1
                    index += 2
                elif sql.startswith("*/", index):
                    depth -= 1
                    index += 2
                else:
                    index += 1
            continue

        character = sql[index]
        if character.isspace():
            index += 1
            continue

        if character == "$":
            delimiter_match = DOLLAR_QUOTE_START.match(sql, index)
            if delimiter_match is not None:
                delimiter = delimiter_match.group(0)
                body_end = sql.find(delimiter, delimiter_match.end())
                tokens.append("<quoted>")
                index = (
                    len(sql) if body_end < 0 else body_end + len(delimiter)
                )
                continue

        if character == "'":
            escape_backslash = (
                index > 0
                and sql[index - 1] in {"e", "E"}
                and (
                    index < 2
                    or not (
                        sql[index - 2].isalnum()
                        or sql[index - 2] in {"_", "$"}
                    )
                )
            )
            quoted_end = index + 1
            while quoted_end < len(sql):
                if escape_backslash and sql[quoted_end] == "\\":
                    quoted_end = min(quoted_end + 2, len(sql))
                    continue
                if sql[quoted_end] != "'":
                    quoted_end += 1
                    continue
                if quoted_end + 1 < len(sql) and sql[quoted_end + 1] == "'":
                    quoted_end += 2
                    continue
                quoted_end += 1
                break
            tokens.append("<quoted>")
            index = quoted_end
            continue

        if character == '"':
            quoted_end = index + 1
            while quoted_end < len(sql):
                if sql[quoted_end] != '"':
                    quoted_end += 1
                    continue
                if quoted_end + 1 < len(sql) and sql[quoted_end + 1] == '"':
                    quoted_end += 2
                    continue
                quoted_end += 1
                break
            tokens.append("<quoted>")
            index = quoted_end
            continue

        if character == ";":
            tokens.append(character)
            index += 1
            continue

        if character.isalpha() or character == "_":
            word_end = index + 1
            while word_end < len(sql) and (
                sql[word_end].isalnum() or sql[word_end] in {"_", "$"}
            ):
                word_end += 1
            tokens.append(sql[index:word_end].upper())
            index = word_end
            continue

        tokens.append("<other>")
        index += 1
    return tokens


def _contains_transaction_control(sql: str) -> bool:
    """Return whether any SQL statement owns transaction boundaries."""
    tokens = _migration_sql_tokens(sql)
    at_statement_start = True
    for index, token in enumerate(tokens):
        if token == ";":
            at_statement_start = True
            continue
        if not at_statement_start:
            continue
        if token in {"BEGIN", "COMMIT", "ROLLBACK"}:
            return True
        if (
            token == "START"
            and index + 1 < len(tokens)
            and tokens[index + 1] == "TRANSACTION"
        ):
            return True
        at_statement_start = False
    return False


def discover_migrations(directory: Path) -> list[Migration]:
    """Load a contiguous, transaction-safe migration chain from ``directory``."""
    if not directory.is_dir():
        raise MigrationError(f"No existe el directorio de migraciones: {directory}")

    migrations: list[Migration] = []
    for path in sorted(directory.iterdir(), key=lambda item: item.name):
        if not path.is_file() or path.suffix.lower() != ".sql":
            continue
        match = MIGRATION_FILENAME.fullmatch(path.name)
        if not match:
            raise MigrationError(
                f"Nombre de migración inválido: {path.name}; usar NNNN_nombre.sql"
            )
        sql = canonicalize_sql(path.read_bytes(), source=path.name)
        if not sql.strip():
            raise MigrationError(f"La migración {path.name} está vacía")
        if _contains_transaction_control(sql):
            raise MigrationError(
                f"{path.name} contiene control transaccional; la transacción pertenece al runner"
            )
        migrations.append(
            Migration(
                version=int(match.group("version")),
                name=match.group("name"),
                checksum=migration_checksum(sql),
                sql=sql,
                path=path,
            )
        )

    if not migrations:
        raise MigrationError(f"No hay migraciones SQL en {directory}")

    seen: set[int] = set()
    for migration in migrations:
        if migration.version in seen:
            raise MigrationError(f"Versión duplicada: {migration.version:04d}")
        seen.add(migration.version)

    actual = [migration.version for migration in migrations]
    expected = list(range(1, len(migrations) + 1))
    if actual != expected:
        raise MigrationError(
            "La cadena debe ser contigua desde 0001; "
            f"esperada={expected}, encontrada={actual}"
        )
    return migrations


def validate_applied_history(
    migrations: Sequence[Migration], applied: Iterable[AppliedMigration]
) -> list[Migration]:
    """Validate ledger integrity and return the unapplied suffix."""
    rows = sorted(applied, key=lambda row: row.version)
    versions = [row.version for row in rows]
    if len(versions) != len(set(versions)):
        raise MigrationError("El ledger contiene versiones duplicadas")
    if versions and versions != list(range(1, versions[-1] + 1)):
        raise MigrationError(f"El ledger contiene huecos: {versions}")

    latest_repository = migrations[-1].version
    if versions and versions[-1] > latest_repository:
        raise MigrationError(
            "La base está adelantada respecto de esta imagen: "
            f"DB={versions[-1]:04d}, aplicación={latest_repository:04d}"
        )

    by_version = {migration.version: migration for migration in migrations}
    for row in rows:
        migration = by_version.get(row.version)
        if migration is None:
            raise MigrationError(
                f"La DB registra {row.version:04d}, ausente en el repositorio"
            )
        if row.name != migration.name:
            raise MigrationError(
                f"Nombre alterado en {row.version:04d}: DB={row.name}, "
                f"archivo={migration.name}"
            )
        if not CHECKSUM.fullmatch(row.checksum):
            raise MigrationError(
                f"Checksum inválido en ledger para {migration.identifier}"
            )
        if row.checksum != migration.checksum:
            raise MigrationError(
                f"Checksum alterado para {migration.identifier}; "
                "una migración aplicada es inmutable"
            )
    return list(migrations[len(rows) :])


def default_migrations_directory() -> Path:
    override = os.environ.get("MIGRATIONS_DIR", "").strip()
    if override:
        return Path(override).resolve()
    module_dir = Path(__file__).resolve().parent
    candidates = (module_dir / "db" / "migrations", module_dir.parent / "db" / "migrations")
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return candidates[0]


def database_connect_kwargs(
    explicit_url: str | None = None,
    *,
    environ: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Build asyncpg kwargs without interpolating credentials into a URL.

    ``explicit_url``/``DATABASE_URL`` remain supported for local tooling and CI.
    When neither is set, the five libpq-style ``PG*`` variables are required.
    Password bytes are preserved exactly, including URL-reserved characters.
    """
    source = os.environ if environ is None else environ
    url = explicit_url if explicit_url is not None else source.get("DATABASE_URL")
    if url is not None and url.strip():
        return {"dsn": url.strip()}

    required = ("PGHOST", "PGPORT", "PGUSER", "PGPASSWORD", "PGDATABASE")
    missing = [name for name in required if name not in source or source[name] == ""]
    if missing:
        raise MigrationError(
            "Configurar DATABASE_URL o todas las variables PG*: faltan "
            + ", ".join(missing)
        )

    host = source["PGHOST"].strip()
    user = source["PGUSER"].strip()
    database = source["PGDATABASE"].strip()
    password = source["PGPASSWORD"]
    if not host or not user or not database:
        raise MigrationError("PGHOST, PGUSER y PGDATABASE no pueden ser whitespace")
    try:
        port = int(source["PGPORT"].strip())
    except ValueError as exc:
        raise MigrationError("PGPORT debe ser un entero") from exc
    if not 1 <= port <= 65535:
        raise MigrationError("PGPORT debe estar entre 1 y 65535")
    return {
        "host": host,
        "port": port,
        "user": user,
        "password": password,
        "database": database,
    }


EXPECTED_TABLE_COLUMNS: dict[str, dict[str, ColumnSpec]] = {
    "transactions": {
        "id": ColumnSpec("uuid", True, "gen_random_uuid()"),
        "tipo": ColumnSpec("text", True),
        "clase": ColumnSpec("text", False),
        "monto": ColumnSpec("numeric(14,2)", True),
        "moneda": ColumnSpec("text", True, "'ARS'"),
        "cuenta": ColumnSpec("text", True, "'efectivo'"),
        "categoria": ColumnSpec("text", True, "'otros'"),
        "descripcion": ColumnSpec("text", False),
        "beneficiario": ColumnSpec("text", False),
        "nota": ColumnSpec("text", False),
        "fecha": ColumnSpec("date", True, "current_date"),
        "cierre": ColumnSpec("date", False),
        "origen": ColumnSpec("text", True, "'manual'"),
        "ref_externa": ColumnSpec("text", False),
        "created_at": ColumnSpec("timestamp with time zone", True, "now()"),
    },
    "debts": {
        "id": ColumnSpec("uuid", True, "gen_random_uuid()"),
        "descripcion": ColumnSpec("text", True),
        "total": ColumnSpec("numeric(14,2)", False),
        "monto_cuota": ColumnSpec("numeric(14,2)", False),
        "moneda": ColumnSpec("text", True, "'ARS'"),
        "cuotas_total": ColumnSpec("integer", False),
        "cuotas_pagas": ColumnSpec("integer", True, "0"),
        "dia_venc": ColumnSpec("integer", False),
        "activo": ColumnSpec("boolean", True, "true"),
        "notas": ColumnSpec("text", False),
        "created_at": ColumnSpec("timestamp with time zone", True, "now()"),
    },
    "pendientes": {
        "id": ColumnSpec("uuid", True, "gen_random_uuid()"),
        "ref_externa": ColumnSpec("text", False),
        "beneficiario": ColumnSpec("text", False),
        "categoria": ColumnSpec("text", False, "'otros'"),
        "clase": ColumnSpec("text", False),
        "cuenta": ColumnSpec("text", False, "'otro'"),
        "moneda": ColumnSpec("text", False, "'ARS'"),
        "descripcion": ColumnSpec("text", False),
        "fecha": ColumnSpec("date", False, "current_date"),
        "estado": ColumnSpec("text", True, "'esperando'"),
        "created_at": ColumnSpec("timestamp with time zone", False, "now()"),
    },
    "bcra_profiles": {
        "id": ColumnSpec("uuid", True, "gen_random_uuid()"),
        "profile_key": ColumnSpec("text", True, "'owner'"),
        "identification_ciphertext": ColumnSpec("bytea", True),
        "identification_last4": ColumnSpec("text", True),
        "consent_at": ColumnSpec("timestamp with time zone", True),
        "created_at": ColumnSpec("timestamp with time zone", True, "now()"),
        "updated_at": ColumnSpec("timestamp with time zone", True, "now()"),
    },
    "bcra_snapshots": {
        "profile_id": ColumnSpec("uuid", True),
        "payload_ciphertext": ColumnSpec("bytea", True),
        "fetched_at": ColumnSpec("timestamp with time zone", True),
    },
    "session_state": {
        "state_key": ColumnSpec("text", True, "'owner'"),
        "epoch": ColumnSpec("integer", True, "1"),
        "updated_at": ColumnSpec("timestamp with time zone", True, "now()"),
    },
    "budgets": {
        "categoria": ColumnSpec("text", True),
        "monto": ColumnSpec("numeric(14,2)", True),
        "moneda": ColumnSpec("text", True, "'ARS'"),
        "updated_at": ColumnSpec("timestamp with time zone", True, "now()"),
    },
    "ahorros": {
        "id": ColumnSpec("uuid", True, "gen_random_uuid()"),
        "tipo_activo": ColumnSpec("text", True),
        "descripcion": ColumnSpec("text", True),
        "simbolo": ColumnSpec("text", False),
        "moneda_aporte": ColumnSpec("text", True, "'ARS'"),
        "monto_aporte": ColumnSpec("numeric(14,2)", True),
        "cantidad": ColumnSpec("numeric(18,4)", False),
        "tasa": ColumnSpec("numeric(6,2)", False),
        "tasa_tipo": ColumnSpec("text", True, "'TNA'"),
        "valor_manual": ColumnSpec("numeric(14,2)", False),
        "fecha_aporte": ColumnSpec("date", True, "current_date"),
        "vencimiento": ColumnSpec("date", False),
        "cerrado": ColumnSpec("boolean", True, "false"),
        "created_at": ColumnSpec("timestamp with time zone", True, "now()"),
    },
}

LEDGER_COLUMNS = {
    "version": ColumnSpec("integer", True),
    "name": ColumnSpec("text", True),
    "checksum": ColumnSpec("text", True),
    "applied_at": ColumnSpec("timestamp with time zone", True, "clock_timestamp()"),
}

EXPECTED_VIEW_COLUMNS: dict[str, dict[str, str]] = {
    "v_balance_mes": {
        "mes": "date",
        "moneda": "text",
        "ingresos": "numeric",
        "gastos": "numeric",
        "balance": "numeric",
    },
    "v_gastos_categoria": {
        "mes": "date",
        "categoria": "text",
        "moneda": "text",
        "clase": "text",
        "total": "numeric",
    },
    "v_saldo_cuenta": {
        "cuenta": "text",
        "moneda": "text",
        "neto": "numeric",
    },
}

EXPECTED_VIEW_DEFINITIONS: dict[str, str] = {
    "v_balance_mes": (
        "SELECT date_trunc('month'::text, fecha::timestamp with time zone)::date AS mes, "
        "moneda, sum(monto) FILTER (WHERE tipo = 'ingreso'::text) AS ingresos, "
        "sum(monto) FILTER (WHERE tipo = 'gasto'::text) AS gastos, "
        "COALESCE(sum(monto) FILTER (WHERE tipo = 'ingreso'::text), 0::numeric) - "
        "COALESCE(sum(monto) FILTER (WHERE tipo = 'gasto'::text), 0::numeric) AS balance "
        "FROM transactions WHERE tipo = ANY (ARRAY['ingreso'::text, 'gasto'::text]) "
        "GROUP BY (date_trunc('month'::text, fecha::timestamp with time zone)::date), moneda "
        "ORDER BY (date_trunc('month'::text, fecha::timestamp with time zone)::date) DESC, moneda;"
    ),
    "v_gastos_categoria": (
        "SELECT date_trunc('month'::text, fecha::timestamp with time zone)::date AS mes, "
        "categoria, moneda, clase, sum(monto) AS total FROM transactions "
        "WHERE tipo = 'gasto'::text GROUP BY "
        "(date_trunc('month'::text, fecha::timestamp with time zone)::date), "
        "categoria, moneda, clase ORDER BY "
        "(date_trunc('month'::text, fecha::timestamp with time zone)::date) DESC, "
        "(sum(monto)) DESC;"
    ),
    "v_saldo_cuenta": (
        "SELECT cuenta, moneda, COALESCE(sum(monto) FILTER "
        "(WHERE tipo = 'ingreso'::text), 0::numeric) - COALESCE(sum(monto) FILTER "
        "(WHERE tipo = 'gasto'::text), 0::numeric) AS neto FROM transactions "
        "GROUP BY cuenta, moneda ORDER BY cuenta, moneda;"
    ),
}

EXPECTED_CONSTRAINTS: dict[str, dict[str, ConstraintSpec]] = {
    "transactions": {
        "transactions_pkey": ConstraintSpec("p", "PRIMARY KEY (id)"),
        "transactions_tipo_check": ConstraintSpec(
            "c",
            "CHECK (tipo = ANY (ARRAY['ingreso'::text, 'gasto'::text, 'transferencia'::text]))",
        ),
        "transactions_clase_check": ConstraintSpec(
            "c", "CHECK (clase = ANY (ARRAY['fijo'::text, 'variable'::text]))"
        ),
        "transactions_monto_check": ConstraintSpec("c", "CHECK (monto >= 0::numeric)"),
        "transactions_moneda_check": ConstraintSpec(
            "c", "CHECK (moneda = ANY (ARRAY['ARS'::text, 'USD'::text]))"
        ),
        "transactions_ref_externa_key": ConstraintSpec("u", "UNIQUE (ref_externa)"),
    },
    "debts": {
        "debts_pkey": ConstraintSpec("p", "PRIMARY KEY (id)"),
        "debts_moneda_check": ConstraintSpec(
            "c", "CHECK (moneda = ANY (ARRAY['ARS'::text, 'USD'::text]))"
        ),
        "debts_dia_venc_check": ConstraintSpec(
            "c", "CHECK (dia_venc >= 1 AND dia_venc <= 31)"
        ),
    },
    "pendientes": {
        "pendientes_pkey": ConstraintSpec("p", "PRIMARY KEY (id)"),
        "pendientes_ref_externa_key": ConstraintSpec("u", "UNIQUE (ref_externa)"),
        "pendientes_estado_check": ConstraintSpec(
            "c", "CHECK (estado = ANY (ARRAY['esperando'::text, 'resuelto'::text]))"
        ),
    },
    "bcra_profiles": {
        "bcra_profiles_pkey": ConstraintSpec("p", "PRIMARY KEY (id)"),
        "bcra_profiles_profile_key_key": ConstraintSpec("u", "UNIQUE (profile_key)"),
        "bcra_profiles_profile_key_check": ConstraintSpec(
            "c", "CHECK (profile_key = 'owner'::text)"
        ),
        "bcra_profiles_identification_last4_check": ConstraintSpec(
            "c", "CHECK (identification_last4 ~ '^[0-9]{4}$'::text)"
        ),
    },
    "bcra_snapshots": {
        "bcra_snapshots_pkey": ConstraintSpec("p", "PRIMARY KEY (profile_id)"),
        "bcra_snapshots_profile_id_fkey": ConstraintSpec(
            "f", "FOREIGN KEY (profile_id) REFERENCES bcra_profiles(id) ON DELETE CASCADE"
        ),
    },
    "session_state": {
        "session_state_pkey": ConstraintSpec("p", "PRIMARY KEY (state_key)"),
        "session_state_state_key_check": ConstraintSpec(
            "c", "CHECK (state_key = 'owner'::text)"
        ),
        "session_state_epoch_check": ConstraintSpec("c", "CHECK (epoch > 0)"),
    },
    "budgets": {
        "budgets_pkey": ConstraintSpec("p", "PRIMARY KEY (categoria)"),
        "budgets_monto_check": ConstraintSpec("c", "CHECK (monto > 0::numeric)"),
        "budgets_moneda_check": ConstraintSpec(
            "c", "CHECK (moneda = ANY (ARRAY['ARS'::text, 'USD'::text]))"
        ),
    },
    "ahorros": {
        "ahorros_pkey": ConstraintSpec("p", "PRIMARY KEY (id)"),
        "ahorros_tipo_activo_check": ConstraintSpec(
            "c",
            "CHECK (tipo_activo = ANY (ARRAY['usd'::text, 'plazo_fijo'::text, "
            "'bono'::text, 'fondo'::text, 'otro'::text]))",
        ),
        "ahorros_moneda_aporte_check": ConstraintSpec(
            "c", "CHECK (moneda_aporte = ANY (ARRAY['ARS'::text, 'USD'::text]))"
        ),
        "ahorros_monto_aporte_check": ConstraintSpec(
            "c", "CHECK (monto_aporte > 0::numeric)"
        ),
        "ahorros_cantidad_check": ConstraintSpec("c", "CHECK (cantidad > 0::numeric)"),
        "ahorros_tasa_check": ConstraintSpec("c", "CHECK (tasa >= 0::numeric)"),
        "ahorros_tasa_tipo_check": ConstraintSpec(
            "c", "CHECK (tasa_tipo = ANY (ARRAY['TNA'::text, 'TEA'::text]))"
        ),
        "ahorros_valor_manual_check": ConstraintSpec(
            "c", "CHECK (valor_manual >= 0::numeric)"
        ),
    },
    "schema_migrations": {
        "schema_migrations_pkey": ConstraintSpec("p", "PRIMARY KEY (version)"),
        "schema_migrations_version_check": ConstraintSpec("c", "CHECK (version > 0)"),
        "schema_migrations_checksum_check": ConstraintSpec(
            "c", "CHECK (checksum ~ '^[0-9a-f]{64}$'::text)"
        ),
    },
}

EXPECTED_INDEXES: dict[str, dict[str, str]] = {
    "transactions": {
        "transactions_pkey": "CREATE UNIQUE INDEX transactions_pkey ON transactions USING btree (id)",
        "transactions_ref_externa_key": (
            "CREATE UNIQUE INDEX transactions_ref_externa_key ON transactions "
            "USING btree (ref_externa)"
        ),
        "idx_tx_fecha": "CREATE INDEX idx_tx_fecha ON transactions USING btree (fecha DESC)",
        "idx_tx_tipo": "CREATE INDEX idx_tx_tipo ON transactions USING btree (tipo)",
        "idx_tx_cuenta": "CREATE INDEX idx_tx_cuenta ON transactions USING btree (cuenta)",
        "idx_tx_moneda": "CREATE INDEX idx_tx_moneda ON transactions USING btree (moneda)",
    },
    "debts": {
        "debts_pkey": "CREATE UNIQUE INDEX debts_pkey ON debts USING btree (id)"
    },
    "pendientes": {
        "pendientes_pkey": "CREATE UNIQUE INDEX pendientes_pkey ON pendientes USING btree (id)",
        "pendientes_ref_externa_key": (
            "CREATE UNIQUE INDEX pendientes_ref_externa_key ON pendientes "
            "USING btree (ref_externa)"
        ),
    },
    "bcra_profiles": {
        "bcra_profiles_pkey": (
            "CREATE UNIQUE INDEX bcra_profiles_pkey ON bcra_profiles USING btree (id)"
        ),
        "bcra_profiles_profile_key_key": (
            "CREATE UNIQUE INDEX bcra_profiles_profile_key_key ON bcra_profiles "
            "USING btree (profile_key)"
        ),
    },
    "bcra_snapshots": {
        "bcra_snapshots_pkey": (
            "CREATE UNIQUE INDEX bcra_snapshots_pkey ON bcra_snapshots "
            "USING btree (profile_id)"
        ),
    },
    "session_state": {
        "session_state_pkey": (
            "CREATE UNIQUE INDEX session_state_pkey ON session_state "
            "USING btree (state_key)"
        ),
    },
    "budgets": {
        "budgets_pkey": (
            "CREATE UNIQUE INDEX budgets_pkey ON budgets USING btree (categoria)"
        ),
    },
    "ahorros": {
        "ahorros_pkey": (
            "CREATE UNIQUE INDEX ahorros_pkey ON ahorros USING btree (id)"
        ),
    },
    "schema_migrations": {
        "schema_migrations_pkey": (
            "CREATE UNIQUE INDEX schema_migrations_pkey ON schema_migrations "
            "USING btree (version)"
        )
    },
}

CREATE_LEDGER_SQL = """
CREATE TABLE public.schema_migrations (
    version     INTEGER PRIMARY KEY CHECK (version > 0),
    name        TEXT NOT NULL,
    checksum    TEXT NOT NULL CHECK (checksum ~ '^[0-9a-f]{64}$'),
    applied_at  TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
)
"""


def _normalize_default(value: str | None) -> str | None:
    if value is None:
        return None

    segments: list[tuple[bool, str]] = []
    outside_start = 0
    index = 0
    while index < len(value):
        character = value[index]
        if character in {"'", '"'}:
            if outside_start < index:
                segments.append((False, value[outside_start:index]))
            quote = character
            quoted_end = index + 1
            while quoted_end < len(value):
                if value[quoted_end] != quote:
                    quoted_end += 1
                    continue
                if quoted_end + 1 < len(value) and value[quoted_end + 1] == quote:
                    quoted_end += 2
                    continue
                quoted_end += 1
                break
            segments.append((True, value[index:quoted_end]))
            index = quoted_end
            outside_start = quoted_end
            continue

        if character == "$":
            delimiter_match = re.match(
                r"\$(?:[A-Za-z_][A-Za-z0-9_]*)?\$", value[index:]
            )
            if delimiter_match is not None:
                delimiter = delimiter_match.group(0)
                body_start = index + len(delimiter)
                body_end = value.find(delimiter, body_start)
                if body_end >= 0:
                    if outside_start < index:
                        segments.append((False, value[outside_start:index]))
                    quoted_end = body_end + len(delimiter)
                    segments.append((True, value[index:quoted_end]))
                    index = quoted_end
                    outside_start = quoted_end
                    continue
        index += 1

    if outside_start < len(value):
        segments.append((False, value[outside_start:]))

    normalized: list[str] = []
    for is_quoted, segment in segments:
        if is_quoted:
            normalized.append(segment)
            continue
        segment = segment.lower()
        segment = re.sub(
            r"::\s*(?:pg_catalog\s*[.]\s*)?text(?![A-Za-z0-9_$]|\s*\[)",
            "",
            segment,
        )
        normalized.append(re.sub(r"\s+", "", segment))
    return "".join(normalized)


def canonicalize_database_definition(value: str) -> str:
    """Normalize PostgreSQL 16 deparser output without changing string literals."""
    segments: list[tuple[bool, str]] = []
    outside: list[str] = []
    quoted: list[str] = []
    in_string = False
    index = 0
    while index < len(value):
        character = value[index]
        target = quoted if in_string else outside
        target.append(character)
        if character == "'":
            if in_string and index + 1 < len(value) and value[index + 1] == "'":
                quoted.append(value[index + 1])
                index += 1
            else:
                if in_string:
                    segments.append((True, "".join(quoted)))
                    quoted.clear()
                else:
                    if len(outside) > 1:
                        segments.append((False, "".join(outside[:-1])))
                    quoted.append(outside.pop())
                    outside.clear()
                in_string = not in_string
        index += 1
    if quoted:
        segments.append((True, "".join(quoted)))
    if outside:
        segments.append((False, "".join(outside)))

    normalized: list[str] = []
    for is_string, segment in segments:
        if is_string:
            normalized.append(segment)
            continue
        segment = re.sub(r"\s+", " ", segment)
        # Qualification depends on the session search_path, not object semantics.
        segment = segment.replace('"public".', "")
        segment = re.sub(r'(?<![A-Za-z0-9_"])public[.]', "", segment)
        normalized.append(segment)
    return "".join(normalized).strip()


def _pg_catalog_char(value: str | bytes) -> str:
    """asyncpg exposes PostgreSQL's internal single-byte ``char`` as bytes."""
    return value.decode("ascii") if isinstance(value, bytes) else value


async def _relation_map(connection: Any) -> dict[str, str]:
    rows = await connection.fetch(
        """
        SELECT c.relname, c.relkind
          FROM pg_catalog.pg_class AS c
          JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace
         WHERE n.nspname = 'public'
           AND c.relkind IN ('r', 'p', 'v', 'm')
         ORDER BY c.relname
        """
    )
    return {
        row["relname"]: _pg_catalog_char(row["relkind"])
        for row in rows
    }


async def _columns(connection: Any, relation: str) -> dict[str, ColumnSpec]:
    rows = await connection.fetch(
        """
        SELECT a.attname,
               pg_catalog.format_type(a.atttypid, a.atttypmod) AS data_type,
               a.attnotnull,
               pg_catalog.pg_get_expr(d.adbin, d.adrelid) AS default_expr
          FROM pg_catalog.pg_attribute AS a
          LEFT JOIN pg_catalog.pg_attrdef AS d
            ON d.adrelid = a.attrelid AND d.adnum = a.attnum
         WHERE a.attrelid = pg_catalog.to_regclass($1)
           AND a.attnum > 0
           AND NOT a.attisdropped
         ORDER BY a.attnum
        """,
        f"public.{relation}",
    )
    return {
        row["attname"]: ColumnSpec(
            row["data_type"], row["attnotnull"], _normalize_default(row["default_expr"])
        )
        for row in rows
    }


async def _constraints(connection: Any, table: str) -> dict[str, ConstraintSpec]:
    rows = await connection.fetch(
        """
        SELECT conname,
               contype,
               pg_catalog.pg_get_constraintdef(oid, true) AS definition
          FROM pg_catalog.pg_constraint
         WHERE conrelid = pg_catalog.to_regclass($1)
         ORDER BY conname
        """,
        f"public.{table}",
    )
    return {
        row["conname"]: ConstraintSpec(
            _pg_catalog_char(row["contype"]),
            canonicalize_database_definition(row["definition"]),
        )
        for row in rows
    }


async def _indexes(connection: Any, table: str) -> dict[str, str]:
    rows = await connection.fetch(
        """
        SELECT index_relation.relname AS indexname,
               pg_catalog.pg_get_indexdef(index_relation.oid, 0, true) AS definition
          FROM pg_catalog.pg_index AS index_metadata
          JOIN pg_catalog.pg_class AS index_relation
            ON index_relation.oid = index_metadata.indexrelid
          JOIN pg_catalog.pg_class AS table_relation
            ON table_relation.oid = index_metadata.indrelid
          JOIN pg_catalog.pg_namespace AS table_namespace
            ON table_namespace.oid = table_relation.relnamespace
         WHERE table_namespace.nspname = 'public'
           AND table_relation.relname = $1
         ORDER BY index_relation.relname
        """,
        table,
    )
    return {
        row["indexname"]: canonicalize_database_definition(row["definition"])
        for row in rows
    }


async def _view_definition(connection: Any, view: str) -> str:
    definition = await connection.fetchval(
        "SELECT pg_catalog.pg_get_viewdef(pg_catalog.to_regclass($1), true)",
        f"public.{view}",
    )
    return canonicalize_database_definition(definition or "")


async def _table_write_guard_errors(connection: Any, table: str) -> list[str]:
    """Reject hidden write behavior outside the versioned schema contract."""
    errors: list[str] = []
    security = await connection.fetchrow(
        """
        SELECT relrowsecurity, relforcerowsecurity
          FROM pg_catalog.pg_class
         WHERE oid = pg_catalog.to_regclass($1)
        """,
        f"public.{table}",
    )
    if security is None:
        return errors
    if security["relrowsecurity"] or security["relforcerowsecurity"]:
        errors.append(
            f"{table}: RLS debe estar deshabilitado "
            f"(enabled={security['relrowsecurity']}, forced={security['relforcerowsecurity']})"
        )

    triggers = await connection.fetch(
        """
        SELECT tgname, pg_catalog.pg_get_triggerdef(oid, true) AS definition
          FROM pg_catalog.pg_trigger
         WHERE tgrelid = pg_catalog.to_regclass($1)
           AND NOT tgisinternal
         ORDER BY tgname
        """,
        f"public.{table}",
    )
    if triggers:
        errors.append(
            f"{table}: triggers de usuario no permitidos="
            + repr(
                {
                    row["tgname"]: canonicalize_database_definition(row["definition"])
                    for row in triggers
                }
            )
        )

    policies = await connection.fetch(
        """
        SELECT polname
          FROM pg_catalog.pg_policy
         WHERE polrelid = pg_catalog.to_regclass($1)
         ORDER BY polname
        """,
        f"public.{table}",
    )
    if policies:
        errors.append(
            f"{table}: policies no permitidas="
            + repr([row["polname"] for row in policies])
        )
    return errors


async def _ledger_exists(connection: Any) -> bool:
    return bool(
        await connection.fetchval(
            "SELECT pg_catalog.to_regclass('public.schema_migrations') IS NOT NULL"
        )
    )


async def _has_application_objects(connection: Any) -> bool:
    return bool(
        await connection.fetchval(
            """
            SELECT EXISTS (
                SELECT 1
                  FROM pg_catalog.pg_class AS c
                 JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace
                 WHERE n.nspname NOT IN ('pg_catalog', 'information_schema')
                   AND n.nspname !~ '^pg_'
                   AND c.relkind IN ('r', 'p', 'v', 'm', 'S', 'f')
                   AND NOT (n.nspname = 'public' AND c.relname = 'schema_migrations')
            )
            """
        )
    )


def _column_differences(
    relation: str,
    expected: dict[str, ColumnSpec],
    actual: dict[str, ColumnSpec],
) -> list[str]:
    errors: list[str] = []
    if set(actual) != set(expected):
        missing = sorted(set(expected) - set(actual))
        extra = sorted(set(actual) - set(expected))
        errors.append(f"{relation}: columnas faltantes={missing}, extra={extra}")
    for name in sorted(set(actual) & set(expected)):
        if actual[name] != expected[name]:
            errors.append(
                f"{relation}.{name}: esperado={expected[name]}, actual={actual[name]}"
            )
    return errors


def _definition_differences(
    relation: str,
    kind: str,
    expected: Mapping[str, Any],
    actual: Mapping[str, Any],
) -> list[str]:
    errors: list[str] = []
    missing = sorted(set(expected) - set(actual))
    extra = sorted(set(actual) - set(expected))
    changed = sorted(
        name for name in set(expected) & set(actual) if expected[name] != actual[name]
    )
    if missing or extra:
        errors.append(f"{relation}: {kind} faltantes={missing}, extra={extra}")
    for name in changed:
        errors.append(
            f"{relation}.{name}: definición de {kind} esperada={expected[name]!r}, "
            f"actual={actual[name]!r}"
        )
    return errors


async def _ledger_contract_errors(connection: Any) -> list[str]:
    relations = await _relation_map(connection)
    if relations.get("schema_migrations") not in {"r", "p"}:
        return ["schema_migrations no existe como tabla"]
    errors = _column_differences(
        "schema_migrations", LEDGER_COLUMNS, await _columns(connection, "schema_migrations")
    )
    errors.extend(
        _definition_differences(
            "schema_migrations",
            "constraints",
            EXPECTED_CONSTRAINTS["schema_migrations"],
            await _constraints(connection, "schema_migrations"),
        )
    )
    errors.extend(
        _definition_differences(
            "schema_migrations",
            "índices",
            EXPECTED_INDEXES["schema_migrations"],
            await _indexes(connection, "schema_migrations"),
        )
    )
    errors.extend(await _table_write_guard_errors(connection, "schema_migrations"))
    return errors


async def schema_contract_errors(connection: Any, *, include_ledger: bool) -> list[str]:
    """Return all deviations from the current application schema contract."""
    errors: list[str] = []
    relations = await _relation_map(connection)
    expected_relations = {
        **{name: "r" for name in EXPECTED_TABLE_COLUMNS},
        **{name: "v" for name in EXPECTED_VIEW_COLUMNS},
    }
    if include_ledger:
        expected_relations["schema_migrations"] = "r"
    if relations != expected_relations:
        errors.append(
            f"relaciones public esperadas={expected_relations}, actuales={relations}"
        )

    has_pgcrypto = bool(
        await connection.fetchval(
            "SELECT EXISTS (SELECT 1 FROM pg_catalog.pg_extension WHERE extname = 'pgcrypto')"
        )
    )
    if not has_pgcrypto:
        errors.append("falta la extensión pgcrypto")

    for table, expected_columns in EXPECTED_TABLE_COLUMNS.items():
        if relations.get(table) not in {"r", "p"}:
            continue
        errors.extend(
            _column_differences(table, expected_columns, await _columns(connection, table))
        )
        errors.extend(
            _definition_differences(
                table,
                "constraints",
                EXPECTED_CONSTRAINTS[table],
                await _constraints(connection, table),
            )
        )
        errors.extend(
            _definition_differences(
                table,
                "índices",
                EXPECTED_INDEXES[table],
                await _indexes(connection, table),
            )
        )
        errors.extend(await _table_write_guard_errors(connection, table))

    for view, expected_columns in EXPECTED_VIEW_COLUMNS.items():
        if relations.get(view) != "v":
            continue
        actual_columns = await _columns(connection, view)
        actual_types = {name: spec.data_type for name, spec in actual_columns.items()}
        if actual_types != expected_columns:
            errors.append(
                f"{view}: columnas esperadas={expected_columns}, actuales={actual_types}"
            )
        actual_definition = await _view_definition(connection, view)
        expected_definition = canonicalize_database_definition(
            EXPECTED_VIEW_DEFINITIONS[view]
        )
        if actual_definition != expected_definition:
            errors.append(
                f"{view}: definición de vista esperada={expected_definition!r}, "
                f"actual={actual_definition!r}"
            )

    if include_ledger and relations.get("schema_migrations") in {"r", "p"}:
        errors.extend(await _ledger_contract_errors(connection))
    return errors


async def assert_schema_contract(connection: Any, *, include_ledger: bool) -> None:
    errors = await schema_contract_errors(connection, include_ledger=include_ledger)
    if errors:
        formatted = "\n - ".join(errors)
        raise MigrationError(f"El esquema no cumple el contrato:\n - {formatted}")


async def _load_applied(connection: Any) -> list[AppliedMigration]:
    rows = await connection.fetch(
        """
        SELECT version, name, checksum
          FROM public.schema_migrations
         ORDER BY version
        """
    )
    return [
        AppliedMigration(row["version"], row["name"], row["checksum"]) for row in rows
    ]


async def _create_ledger(connection: Any) -> None:
    await connection.execute(CREATE_LEDGER_SQL)


async def assert_database_current(
    connection: Any, migrations: Sequence[Migration]
) -> None:
    """Fail unless ledger, checksums, version and schema contract are current."""
    if not await _ledger_exists(connection):
        raise MigrationError("Falta public.schema_migrations")
    ledger_errors = await _ledger_contract_errors(connection)
    if ledger_errors:
        raise MigrationError("Ledger inválido:\n - " + "\n - ".join(ledger_errors))
    pending = validate_applied_history(migrations, await _load_applied(connection))
    if pending:
        raise MigrationError(
            "Hay migraciones pendientes: " + ", ".join(item.identifier for item in pending)
        )
    await assert_schema_contract(connection, include_ledger=True)


async def apply_migrations(
    connection: Any, migrations: Sequence[Migration]
) -> list[Migration]:
    """Apply the pending suffix, refusing silent adoption of populated databases."""
    ledger_exists = await _ledger_exists(connection)
    if not ledger_exists:
        if await _has_application_objects(connection):
            raise MigrationError(
                "La base contiene objetos pero no tiene schema_migrations. "
                "Verificar el backup y ejecutar --adopt-current explícitamente."
            )
        async with connection.transaction():
            await _create_ledger(connection)
    else:
        ledger_errors = await _ledger_contract_errors(connection)
        if ledger_errors:
            raise MigrationError("Ledger inválido:\n - " + "\n - ".join(ledger_errors))

    applied = await _load_applied(connection)
    if not applied and await _has_application_objects(connection):
        raise MigrationError(
            "El ledger está vacío pero la base contiene objetos; se requiere revisión manual"
        )
    pending = validate_applied_history(migrations, applied)
    completed: list[Migration] = []
    for migration in pending:
        async with connection.transaction():
            await connection.execute(migration.sql)
            await connection.execute(
                """
                INSERT INTO public.schema_migrations (version, name, checksum)
                VALUES ($1, $2, $3)
                """,
                migration.version,
                migration.name,
                migration.checksum,
            )
        completed.append(migration)

    await assert_database_current(connection, migrations)
    return completed


async def adopt_current_database(
    connection: Any, migrations: Sequence[Migration]
) -> Migration:
    """Stamp the audited pre-ledger production schema without replaying legacy SQL."""
    if len(migrations) != 1 or migrations[0].version != 1:
        raise MigrationError(
            "La adopción sólo está permitida en el corte inicial 0001; "
            "no se pueden estampar migraciones posteriores"
        )
    if await _ledger_exists(connection):
        raise MigrationError("schema_migrations ya existe; usar el modo normal o revisar la DB")
    if not await _has_application_objects(connection):
        raise MigrationError("La base está vacía; usar el modo normal para aplicar la baseline")

    await assert_schema_contract(connection, include_ledger=False)
    baseline = migrations[0]
    async with connection.transaction():
        await _create_ledger(connection)
        await connection.execute(
            """
            INSERT INTO public.schema_migrations (version, name, checksum)
            VALUES ($1, $2, $3)
            """,
            baseline.version,
            baseline.name,
            baseline.checksum,
        )
    await assert_database_current(connection, migrations)
    return baseline


async def _run(args: argparse.Namespace) -> int:
    connect_kwargs = database_connect_kwargs(args.database_url)
    migrations = discover_migrations(Path(args.migrations_dir).resolve())

    try:
        import asyncpg  # Imported lazily so pure unit tests need no third-party package.
    except ImportError as exc:  # pragma: no cover - depends on runtime image.
        raise MigrationError("Falta asyncpg; instalar api/requirements.txt") from exc

    connection = await asyncpg.connect(**connect_kwargs)
    locked = False
    try:
        await connection.execute("SET search_path TO pg_catalog, public")
        await connection.fetchval(
            "SELECT pg_catalog.pg_advisory_lock($1::bigint)", ADVISORY_LOCK_KEY
        )
        locked = True
        if args.adopt_current:
            baseline = await adopt_current_database(connection, migrations)
            print(f"[migrations] adoptada {baseline.identifier} {baseline.checksum}")
        elif args.check:
            await assert_database_current(connection, migrations)
            print(f"[migrations] esquema vigente en {migrations[-1].identifier}")
        else:
            completed = await apply_migrations(connection, migrations)
            for migration in completed:
                print(f"[migrations] aplicada {migration.identifier} {migration.checksum}")
            if not completed:
                print(f"[migrations] sin cambios; vigente en {migrations[-1].identifier}")
        return 0
    finally:
        if locked:
            try:
                await connection.fetchval(
                    "SELECT pg_catalog.pg_advisory_unlock($1::bigint)", ADVISORY_LOCK_KEY
                )
            except Exception:
                pass
        await connection.close()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Migraciones versionadas de TrincherFIN")
    parser.add_argument(
        "--database-url",
        default=None,
        help="DSN PostgreSQL; por defecto toma DATABASE_URL o PGHOST/PGPORT/PGUSER/PGPASSWORD/PGDATABASE",
    )
    parser.add_argument(
        "--migrations-dir",
        default=str(default_migrations_directory()),
        help="directorio de la cadena activa",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--adopt-current",
        action="store_true",
        help="validar y registrar la baseline sobre la DB pre-ledger",
    )
    mode.add_argument(
        "--check",
        action="store_true",
        help="validar ledger, checksums, versión y contrato sin modificar",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return asyncio.run(_run(args))
    except MigrationError as exc:
        print(f"[migrations] ERROR: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # pragma: no cover - defensive CLI boundary.
        print(f"[migrations] ERROR {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
