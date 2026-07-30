from __future__ import annotations

import asyncio
import os
import unittest
from pathlib import Path

import httpx


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "").strip()
ALLOW_RESET = os.environ.get("TRINCHERFIN_ALLOW_TEST_DB_RESET") == "1"

os.environ.setdefault(
    "DATABASE_URL", TEST_DATABASE_URL or "postgresql://test:test@localhost/test"
)
os.environ.setdefault(
    "TRINCHERFIN_API_KEY", "integration-api-key-with-at-least-32-characters"
)
os.environ.setdefault(
    "TRINCHERFIN_SESSION_SECRET",
    "integration-session-secret-with-at-least-32-characters",
)
os.environ.setdefault(
    "BCRA_PROFILE_ENCRYPTION_KEY",
    "integration-bcra-profile-key-with-at-least-32-characters",
)

from api import main as api  # noqa: E402
from api import migrations  # noqa: E402


@unittest.skipUnless(
    TEST_DATABASE_URL and ALLOW_RESET,
    "requiere TEST_DATABASE_URL y TRINCHERFIN_ALLOW_TEST_DB_RESET=1",
)
class PostgreSQLApiIntegrationTests(unittest.IsolatedAsyncioTestCase):
    connection = None
    lifespan = None
    client = None

    async def asyncSetUp(self) -> None:
        import asyncpg

        self.connection = await asyncpg.connect(TEST_DATABASE_URL)
        database_name = await self.connection.fetchval("SELECT current_database()")
        if not (database_name.startswith("test_") or database_name.endswith("_test")):
            await self.connection.close()
            self.connection = None
            self.fail(
                "El reset de integración sólo se permite en una DB cuyo nombre "
                "empiece por test_ o termine en _test"
            )
        await self._reset_database()
        await migrations.apply_migrations(self.connection, api.MIGRATION_CHAIN)

        self.lifespan = api._lifespan(api.app)
        await self.lifespan.__aenter__()
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=api.app),
            base_url="http://testserver",
            headers={"X-API-Key": api.API_KEY},
        )

    async def asyncTearDown(self) -> None:
        if self.client is not None:
            await self.client.aclose()
        if self.lifespan is not None:
            await self.lifespan.__aexit__(None, None, None)
        if self.connection is not None:
            await self._reset_database()
            await self.connection.close()
        self.client = None
        self.lifespan = None
        self.connection = None

    async def _reset_database(self) -> None:
        await self.connection.execute("DROP EXTENSION IF EXISTS pgcrypto CASCADE")
        await self.connection.execute("DROP SCHEMA IF EXISTS public CASCADE")
        await self.connection.execute("CREATE SCHEMA public")

    @staticmethod
    def _tx(ref: str, monto: str = "100.25") -> dict:
        return {
            "tipo": "gasto",
            "clase": "variable",
            "monto": monto,
            "moneda": "ARS",
            "cuenta": "otro",
            "categoria": "integracion",
            "descripcion": "API + PostgreSQL",
            "beneficiario": "Fixture",
            "fecha": "2026-07-21",
            "origen": "test",
            "ref_externa": ref,
        }

    async def test_health_creation_duplicate_and_collision(self) -> None:
        health = await self.client.get("/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json()["migration"], "0006_ahorros_tasa_tipo")
        async with api._pool.acquire() as runtime_connection:
            self.assertEqual(
                await runtime_connection.fetchval("SHOW search_path"),
                "pg_catalog, public",
            )

        payload = self._tx("integration:idempotency")
        created = await self.client.post("/tx", json=payload)
        duplicate = await self.client.post("/tx", json=payload)
        collision = await self.client.post(
            "/tx", json={**payload, "monto": "100.26"}
        )

        self.assertEqual(created.status_code, 200)
        self.assertEqual(created.json()["status"], "creado")
        self.assertEqual(duplicate.json()["status"], "duplicado")
        self.assertEqual(collision.status_code, 409)
        self.assertEqual(collision.json()["status"], "colision")
        self.assertEqual(
            await self.connection.fetchval(
                "SELECT count(*) FROM transactions WHERE ref_externa = $1",
                payload["ref_externa"],
            ),
            1,
        )

    async def test_summary_accepts_default_and_explicit_month(self) -> None:
        default_summary = await self.client.get("/resumen")
        self.assertEqual(default_summary.status_code, 200)

        created = await self.client.post(
            "/tx", json=self._tx("integration:summary", "100.25")
        )
        self.assertEqual(created.status_code, 200)

        july_summary = await self.client.get("/resumen?mes=2026-07")
        self.assertEqual(july_summary.status_code, 200)
        payload = july_summary.json()
        self.assertEqual(payload["mes"], "2026-07")
        self.assertEqual(payload["balance"][0]["gastos"], 100.25)

    async def test_browser_session_authenticates_without_api_key_header(self) -> None:
        browser = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=api.app),
            base_url="https://testserver",
        )
        try:
            anonymous = await browser.get("/session")
            self.assertEqual(anonymous.status_code, 200)
            self.assertFalse(anonymous.json()["authenticated"])

            login = await browser.post("/session", json={"api_key": api.API_KEY})
            self.assertEqual(login.status_code, 200)
            token = login.cookies.get(api.SESSION_COOKIE_NAME)
            self.assertTrue(token)

            cookie_header = {"Cookie": f"{api.SESSION_COOKIE_NAME}={token}"}
            authenticated = await browser.get("/session", headers=cookie_header)
            summary = await browser.get("/resumen", headers=cookie_header)
            self.assertTrue(authenticated.json()["authenticated"])
            self.assertEqual(summary.status_code, 200)

            logout = await browser.delete("/session", headers=cookie_header)
            self.assertEqual(logout.status_code, 200)
            deletion_cookie = logout.headers["set-cookie"]
            self.assertIn("Max-Age=0", deletion_cookie)
            self.assertIn("Secure", deletion_cookie)
            self.assertIn("HttpOnly", deletion_cookie)
            self.assertIn("SameSite=strict", deletion_cookie)
            self.assertIn("Path=/api", deletion_cookie)

            # La revocación es real: el token robado deja de servir tras logout.
            revoked = await browser.get("/session", headers=cookie_header)
            self.assertFalse(revoked.json()["authenticated"])
            revoked_summary = await browser.get("/resumen", headers=cookie_header)
            self.assertEqual(revoked_summary.status_code, 401)
        finally:
            await browser.aclose()

    async def test_bcra_profile_and_snapshot_stay_encrypted_and_can_be_deleted(self) -> None:
        browser = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=api.app),
            base_url="https://testserver",
        )
        original_fetch = api.fetch_credit_snapshot

        async def fake_credit_snapshot(_identification: str) -> dict:
            return {
                "available": True,
                "record_found": True,
                "name": "PERSONA INTEGRACION",
                "current": {
                    "period": "202606",
                    "total_amount": 59000,
                    "max_situation": 1,
                    "situation_label": "Normal",
                    "entities_count": 1,
                    "entities": [],
                },
                "max_situation": 1,
                "situation_label": "Normal",
                "history": [],
                "rejected_checks": {"count": 0, "total_amount": 0, "items": []},
                "partial_warnings": [],
            }

        try:
            login = await browser.post("/session", json={"api_key": api.API_KEY})
            token = login.cookies.get(api.SESSION_COOKIE_NAME)
            cookie_header = {"Cookie": f"{api.SESSION_COOKIE_NAME}={token}"}
            service_key_only = await self.client.get("/pulso/bcra/perfil")
            self.assertEqual(service_key_only.status_code, 401)

            saved = await browser.put(
                "/pulso/bcra/perfil",
                json={"identification": "20-12345678-6", "consent": True},
                headers=cookie_header,
            )
            self.assertEqual(saved.status_code, 200)
            self.assertEqual(saved.json()["identification_masked"], "••-•••••-6786")
            ciphertext = await self.connection.fetchval(
                "SELECT identification_ciphertext FROM bcra_profiles WHERE profile_key = 'owner'"
            )
            self.assertNotIn(b"20123456786", bytes(ciphertext))

            api.fetch_credit_snapshot = fake_credit_snapshot
            situation = await browser.get(
                "/pulso/bcra/situacion", headers=cookie_header
            )
            self.assertEqual(situation.status_code, 200)
            self.assertEqual(situation.headers["cache-control"], "no-store")
            self.assertEqual(situation.json()["name"], "PERSONA INTEGRACION")
            snapshot = await self.connection.fetchval(
                "SELECT payload_ciphertext FROM bcra_snapshots"
            )
            self.assertNotIn(b"PERSONA INTEGRACION", bytes(snapshot))

            deleted = await browser.delete(
                "/pulso/bcra/perfil", headers=cookie_header
            )
            self.assertTrue(deleted.json()["deleted"])
            self.assertEqual(
                await self.connection.fetchval("SELECT count(*) FROM bcra_snapshots"),
                0,
            )
        finally:
            api.fetch_credit_snapshot = original_fetch
            await browser.aclose()

    async def test_batch_collision_rolls_back_every_new_row(self) -> None:
        existing = self._tx("integration:existing", "90.00")
        self.assertEqual(
            (await self.client.post("/tx", json=existing)).json()["status"],
            "creado",
        )

        response = await self.client.post(
            "/tx/batch",
            json={
                "transactions": [
                    self._tx("integration:must-rollback", "10.00"),
                    self._tx("integration:existing", "91.00"),
                ]
            },
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            await self.connection.fetchval(
                "SELECT count(*) FROM transactions WHERE ref_externa = $1",
                "integration:must-rollback",
            ),
            0,
        )

    async def test_two_resolvers_create_exactly_one_transaction(self) -> None:
        pending = await self.client.post(
            "/pendientes",
            json={
                "beneficiario": "Naranja X",
                "categoria": "refinanciacion",
                "clase": "fijo",
                "cuenta": "tarjeta_credito",
                "moneda": "ARS",
                "descripcion": "Pendiente concurrente",
                "fecha": "2026-08-03",
                "ref_externa": "integration:pending",
            },
        )
        pending_id = pending.json()["id"]

        first, second = await asyncio.gather(
            self.client.post(
                f"/pendientes/{pending_id}/resolver", json={"monto": "88750.50"}
            ),
            self.client.post(
                f"/pendientes/{pending_id}/resolver", json={"monto": "88750.50"}
            ),
        )

        self.assertEqual(sorted((first.status_code, second.status_code)), [200, 404])
        self.assertEqual(
            await self.connection.fetchval(
                "SELECT count(*) FROM transactions WHERE ref_externa = $1",
                "integration:pending",
            ),
            1,
        )
        self.assertEqual(
            await self.connection.fetchval(
                "SELECT estado FROM pendientes WHERE id = $1::uuid", pending_id
            ),
            "resuelto",
        )

    async def test_readiness_turns_red_on_semantic_schema_drift(self) -> None:
        await self.connection.execute(
            """
            CREATE OR REPLACE VIEW v_saldo_cuenta AS
            SELECT cuenta, moneda, SUM(monto) AS neto
              FROM transactions
             GROUP BY cuenta, moneda
            """
        )

        health = await self.client.get("/health")

        self.assertEqual(health.status_code, 503)
        self.assertFalse(health.json()["ok"])

    async def test_mutation_contracts_reject_invalid_or_missing_targets(self) -> None:
        missing_id = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"

        invalid_id = await self.client.delete("/tx/not-a-uuid")
        missing_delete = await self.client.delete(f"/tx/{missing_id}")
        invalid_patch = await self.client.patch(
            f"/tx/{missing_id}", json={"nota": {"not": "text"}}
        )
        missing_patch = await self.client.patch(
            f"/tx/{missing_id}", json={"nota": "válida"}
        )
        invalid_limit = await self.client.get("/tx?limit=-1")
        typo_creation = await self.client.post(
            "/tx", json={**self._tx("integration:typo"), "cuetna": "banco"}
        )

        self.assertEqual(invalid_id.status_code, 422)
        self.assertEqual(missing_delete.status_code, 404)
        self.assertEqual(invalid_patch.status_code, 422)
        self.assertEqual(missing_patch.status_code, 404)
        self.assertEqual(invalid_limit.status_code, 422)
        self.assertEqual(typo_creation.status_code, 422)
        self.assertEqual(
            await self.connection.fetchval(
                "SELECT count(*) FROM transactions WHERE ref_externa = $1",
                "integration:typo",
            ),
            0,
        )


if __name__ == "__main__":
    unittest.main()
