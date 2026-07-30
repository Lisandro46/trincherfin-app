import asyncio
import copy
from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException

from api import main as api


def tx_row(tx: api.TxIn, *, row_id=None) -> dict:
    return {
        "id": row_id or uuid4(),
        "tipo": tx.tipo,
        "clase": tx.clase,
        "monto": Decimal(tx.monto),
        "moneda": tx.moneda,
        "cuenta": tx.cuenta,
        "categoria": tx.categoria,
        "descripcion": tx.descripcion,
        "beneficiario": tx.beneficiario,
        "nota": tx.nota,
        "fecha": tx.fecha or date(2026, 7, 21),
        "origen": tx.origen,
        "ref_externa": tx.ref_externa,
        "cierre": tx.cierre,
    }


class FakeTransaction:
    def __init__(self, connection):
        self.connection = connection

    async def __aenter__(self):
        self.tx_snapshot = copy.deepcopy(self.connection.transactions)
        self.pending_snapshot = copy.deepcopy(self.connection.pendings)

    async def __aexit__(self, exc_type, exc, tb):
        if exc_type is not None:
            self.connection.transactions = self.tx_snapshot
            self.connection.pendings = self.pending_snapshot
        return False


class FakeAcquire:
    def __init__(self, connection):
        self.connection = connection

    async def __aenter__(self):
        return self.connection

    async def __aexit__(self, exc_type, exc, tb):
        return False


class FakePool:
    def __init__(self, connection):
        self.connection = connection

    def acquire(self):
        return FakeAcquire(self.connection)


class SummaryPool:
    def __init__(self):
        self.arguments = []

    async def fetch(self, _query, *args):
        self.arguments.append(args)
        return []


class SessionStatePool:
    """Simula la fila única de session_state con su epoch de revocación."""

    def __init__(self, epoch=1):
        self.epoch = epoch

    async def fetchval(self, query, *args):
        assert "session_state" in query
        return self.epoch

    async def execute(self, query, *args):
        assert "session_state" in query
        if "epoch = epoch + 1" in query:
            self.epoch += 1
        return "UPDATE 1"


class FakeConnection:
    def __init__(self, transactions=None, pendings=None):
        self.transactions = transactions or {}
        self.pendings = pendings or {}

    def transaction(self):
        return FakeTransaction(self)

    async def fetchval(self, query, *args):
        return date(2026, 7, 21)

    async def fetchrow(self, query, *args):
        normalized = " ".join(query.split())
        if normalized.startswith("INSERT INTO transactions"):
            ref = args[11]
            if ref and ref in self.transactions:
                return None
            row = {
                "id": uuid4(),
                "tipo": args[0], "clase": args[1], "monto": Decimal(args[2]),
                "moneda": args[3], "cuenta": args[4], "categoria": args[5],
                "descripcion": args[6], "beneficiario": args[7], "nota": args[8],
                "fecha": args[9], "origen": args[10], "ref_externa": ref, "cierre": args[12],
            }
            if ref:
                self.transactions[ref] = row
            return row
        if normalized.startswith("SELECT * FROM transactions WHERE ref_externa"):
            return self.transactions.get(args[0])
        if "SELECT * FROM pendientes" in normalized and "FOR UPDATE" in normalized:
            row = self.pendings.get(args[0])
            return row if row and row["estado"] == "esperando" else None
        raise AssertionError(f"query no simulada: {normalized}")

    async def execute(self, query, *args):
        normalized = " ".join(query.split())
        if normalized.startswith("UPDATE pendientes SET estado = 'resuelto'"):
            self.pendings[args[0]]["estado"] = "resuelto"
            return "UPDATE 1"
        raise AssertionError(f"execute no simulado: {normalized}")


def sample_tx(ref="ref:test", amount="10.00") -> api.TxIn:
    return api.TxIn(
        tipo="gasto",
        clase="variable",
        monto=amount,
        moneda="ARS",
        cuenta="otro",
        categoria="prueba",
        descripcion="fixture",
        beneficiario="Comercio",
        fecha=date(2026, 7, 21),
        origen="test",
        ref_externa=ref,
    )


def test_auth_rejects_empty_and_uses_exact_secret():
    with pytest.raises(HTTPException) as rejected:
        asyncio.run(api.require_key(""))
    assert rejected.value.status_code == 401
    with pytest.raises(HTTPException) as non_ascii:
        asyncio.run(api.require_key("inválida"))
    assert non_ascii.value.status_code == 401
    asyncio.run(api.require_key(api.API_KEY))


def test_signed_session_authenticates_until_expiration_and_rejects_tampering(monkeypatch):
    now = 1_800_000_000
    token = api._new_session_token(epoch=1, now=now, nonce=b"x" * api.SESSION_NONCE_BYTES)

    assert api._session_token_valid(token, epoch=1, now=now)
    monkeypatch.setattr(api, "_pool", SessionStatePool(epoch=1))
    asyncio.run(api.require_key("", token))
    assert not api._session_token_valid(
        token, epoch=1, now=now + api.SESSION_TTL_SECONDS
    )

    tamper_index = len(token) // 2
    replacement = "A" if token[tamper_index] != "A" else "B"
    tampered = token[:tamper_index] + replacement + token[tamper_index + 1:]
    assert not api._session_token_valid(tampered, epoch=1, now=now)


def test_session_token_from_previous_epoch_is_revoked(monkeypatch):
    token = api._new_session_token(epoch=1)
    assert api._session_token_valid(token, epoch=1)
    assert not api._session_token_valid(token, epoch=2)

    monkeypatch.setattr(api, "_pool", SessionStatePool(epoch=2))
    with pytest.raises(HTTPException) as rejected:
        asyncio.run(api.require_session(token))
    assert rejected.value.status_code == 401


def test_session_fails_closed_without_database(monkeypatch):
    monkeypatch.setattr(api, "_pool", None)
    token = api._new_session_token(epoch=1)
    with pytest.raises(HTTPException) as rejected:
        asyncio.run(api.require_session(token))
    assert rejected.value.status_code == 401


def test_personal_bcra_routes_require_browser_session_not_service_key(monkeypatch):
    monkeypatch.setattr(api, "_pool", SessionStatePool(epoch=1))
    with pytest.raises(HTTPException) as rejected:
        asyncio.run(api.require_session(""))
    assert rejected.value.status_code == 401

    token = api._new_session_token(epoch=1)
    asyncio.run(api.require_session(token))


def test_bcra_profile_normalizes_identifier_and_requires_consent():
    profile = api.BcraProfileIn(identification="20-12345678-6", consent=True)
    assert profile.identification == "20123456786"

    with pytest.raises(ValueError):
        api.BcraProfileIn(identification="20-1234", consent=True)
    with pytest.raises(ValueError):
        api.BcraProfileIn(identification="20-12345678-6", consent=False)
    with pytest.raises(ValueError):
        api.BcraProfileIn(identification=20123456786, consent=True)


def test_session_cookie_is_secure_httponly_strict_and_does_not_contain_api_key():
    response = asyncio.run(
        api.create_session(api.SessionIn(api_key=api.API_KEY), SessionStatePool())
    )
    cookie = response.headers["set-cookie"]

    assert api.SESSION_COOKIE_NAME in cookie
    assert api.API_KEY not in cookie
    assert "HttpOnly" in cookie
    assert "Secure" in cookie
    assert "SameSite=strict" in cookie
    assert "Path=/api" in cookie
    assert response.headers["cache-control"] == "no-store"


def test_session_cookie_deletion_preserves_secure_prefix_requirements():
    response = asyncio.run(api.delete_session("", SessionStatePool()))
    cookie = response.headers["set-cookie"]

    assert api.SESSION_COOKIE_NAME in cookie
    assert "Max-Age=0" in cookie
    assert "HttpOnly" in cookie
    assert "Secure" in cookie
    assert "SameSite=strict" in cookie
    assert "Path=/api" in cookie
    assert response.headers["cache-control"] == "no-store"


def test_logout_with_valid_session_revokes_every_issued_token(monkeypatch):
    pool = SessionStatePool(epoch=1)
    monkeypatch.setattr(api, "_pool", pool)
    token = api._new_session_token(epoch=1)

    asyncio.run(api.delete_session(token, pool))

    assert pool.epoch == 2
    with pytest.raises(HTTPException):
        asyncio.run(api.require_session(token))


def test_anonymous_delete_session_does_not_bump_epoch():
    pool = SessionStatePool(epoch=1)
    asyncio.run(api.delete_session("", pool))
    assert pool.epoch == 1


def test_required_env_rejects_empty_and_whitespace(monkeypatch):
    monkeypatch.setenv("EMPTY_SECRET", "   ")
    with pytest.raises(RuntimeError):
        api._required_env("EMPTY_SECRET")


def test_business_month_does_not_roll_to_august_at_utc_month_boundary():
    utc_boundary = datetime(2026, 8, 1, 0, 30, tzinfo=timezone.utc)
    assert api._business_month(utc_boundary) == "2026-07"


def test_summary_uses_one_explicit_business_month_date_for_every_query(monkeypatch):
    monkeypatch.setattr(api, "_business_month", lambda: "2026-07")

    async def no_dollar():
        return None

    monkeypatch.setattr(api, "_dolar_resumen", no_dollar)
    pool = SummaryPool()

    result = asyncio.run(api.resumen(pool, None))

    assert result["mes"] == "2026-07"
    assert result["dolar"] is None
    assert pool.arguments == [(date(2026, 7, 1),), (date(2026, 7, 1),), ()]


def test_summary_dollar_section_maps_codes_and_never_blocks(monkeypatch):
    async def fake_rates(client=None, *, force=False):
        return {
            "items": [
                {"code": "oficial", "buy": 1450.0, "sell": 1500.0},
                {"code": "blue", "buy": 1530.0, "sell": 1550.0},
                {"code": "bolsa", "buy": 1509.8, "sell": 1512.6},
                {"code": "cripto", "buy": 1560.0, "sell": 1570.0},
            ],
            "fetched_at": "2026-07-23T12:00:00Z",
            "stale": False,
        }

    monkeypatch.setattr(api, "fetch_dollar_rates", fake_rates)
    result = asyncio.run(api._dolar_resumen())
    assert result["rates"] == {"oficial": 1450.0, "blue": 1530.0, "mep": 1509.8}

    async def failing_rates(client=None, *, force=False):
        raise api.PulseSourceError("DolarAPI")

    monkeypatch.setattr(api, "fetch_dollar_rates", failing_rates)
    assert asyncio.run(api._dolar_resumen()) is None


def test_duplicate_requires_equivalent_accounting_payload():
    original = sample_tx()
    connection = FakeConnection({original.ref_externa: tx_row(original)})
    status, _ = asyncio.run(api._insert_tx(connection, sample_tx(), date(2026, 7, 21)))
    assert status == "duplicado"

    with pytest.raises(api.ReferenceCollision):
        asyncio.run(api._insert_tx(connection, sample_tx(amount="11.00"), date(2026, 7, 21)))


def test_duplicate_ignores_user_editable_enrichment_and_preserves_it():
    original = sample_tx()
    stored = tx_row(original)
    stored.update({
        "clase": "fijo",
        "cuenta": "banco",
        "categoria": "corregida",
        "descripcion": "corregida por el usuario",
        "beneficiario": "Nombre corregido",
        "nota": "dato privado agregado después",
    })
    connection = FakeConnection({original.ref_externa: stored})

    status, returned = asyncio.run(
        api._insert_tx(connection, sample_tx(), date(2026, 7, 21))
    )

    assert status == "duplicado"
    assert returned["nota"] == "dato privado agregado después"
    assert returned["categoria"] == "corregida"


def test_retry_without_explicit_date_stays_duplicate_after_midnight():
    original = sample_tx()
    original.fecha = None
    stored = tx_row(original)
    connection = FakeConnection({original.ref_externa: stored})

    status, _ = asyncio.run(
        api._insert_tx(connection, original, date(2026, 7, 22))
    )

    assert status == "duplicado"


def test_blank_external_reference_is_normalized_to_none():
    assert sample_tx(ref="   ").ref_externa is None
    assert api.PendienteIn(beneficiario="Fixture", ref_externa=" ").ref_externa is None


def test_pending_retry_without_explicit_date_ignores_midnight_change():
    pending = api.PendienteIn(beneficiario="Naranja X", ref_externa="pending:test")
    row = {
        "beneficiario": "Naranja X",
        "categoria": "otros",
        "clase": None,
        "cuenta": "otro",
        "moneda": "ARS",
        "descripcion": None,
        "fecha": date(2026, 7, 21),
    }

    assert api._pending_equivalent(row, pending, date(2026, 7, 22))


def test_batch_rolls_back_prior_creations_on_different_reference_collision():
    existing = sample_tx(ref="ref:collision", amount="99.00")
    connection = FakeConnection({existing.ref_externa: tx_row(existing)})
    body = api.TxBatchIn(
        transactions=[sample_tx(ref="ref:new"), sample_tx(ref="ref:collision", amount="10.00")]
    )

    response = asyncio.run(api.crear_tx_batch(body, FakePool(connection)))

    assert response.status_code == 409
    assert "ref:new" not in connection.transactions
    assert set(connection.transactions) == {"ref:collision"}


class BudgetListPool:
    async def fetch(self, query, *args):
        assert "FROM budgets" in query
        assert args == (date(2026, 7, 1),)
        return [
            {"categoria": "supermercado", "monto": Decimal("100000.00"),
             "moneda": "ARS", "gastado": Decimal("87000.00")},
            {"categoria": "transporte", "monto": Decimal("50000.00"),
             "moneda": "ARS", "gastado": Decimal("0")},
        ]


def test_budget_listing_computes_percentage(monkeypatch):
    monkeypatch.setattr(api, "_business_month", lambda: "2026-07")

    result = asyncio.run(api.listar_presupuestos(BudgetListPool(), None))

    assert result["mes"] == "2026-07"
    assert result["presupuestos"][0]["porcentaje"] == 87.0
    assert result["presupuestos"][1]["porcentaje"] == 0.0


def test_budget_model_normalizes_categories_and_rejects_duplicates():
    body = api.BudgetsIn(presupuestos=[
        {"categoria": "  Súper   Mercado ", "monto": "100000"},
    ])
    assert body.presupuestos[0].categoria == "súper mercado"
    assert body.presupuestos[0].moneda == "ARS"

    with pytest.raises(ValueError):
        api.BudgetsIn(presupuestos=[
            {"categoria": "nafta", "monto": "1000"},
            {"categoria": "NAFTA", "monto": "2000"},
        ])
    with pytest.raises(ValueError):
        api.BudgetItemIn(categoria="nafta", monto="0")


def _ahorro_row(**overrides):
    base = {
        "id": uuid4(),
        "tipo_activo": "usd",
        "descripcion": "Ahorro julio",
        "simbolo": None,
        "moneda_aporte": "ARS",
        "monto_aporte": Decimal("100000.00"),
        "cantidad": None,
        "tasa": None,
        "tasa_tipo": "TNA",
        "valor_manual": None,
        "fecha_aporte": date(2026, 6, 23),
        "vencimiento": None,
        "cerrado": False,
    }
    base.update(overrides)
    return base


def test_ahorro_usd_and_bono_are_valued_with_market_data():
    usd = api._valorizar_ahorro(
        _ahorro_row(cantidad=Decimal("100")),
        rate=1500.0, bond_prices={}, today=date(2026, 7, 23),
    )
    assert usd["valor_actual"] == Decimal("150000.00")
    assert usd["rendimiento"] == Decimal("50000.00")
    assert usd["rendimiento_pct"] == 50.0

    bono = api._valorizar_ahorro(
        _ahorro_row(
            tipo_activo="bono", simbolo="AL30",
            monto_aporte=Decimal("80000.00"), cantidad=Decimal("100"),
        ),
        rate=None, bond_prices={"AL30": 86340.0}, today=date(2026, 7, 23),
    )
    assert bono["valor_actual"] == Decimal("86340.00")
    assert bono["rendimiento_pct"] == 7.92  # 6340/80000, redondeo bancario de Decimal


def test_ahorro_plazo_fijo_accrues_interest_and_stops_at_maturity():
    fixed = api._valorizar_ahorro(
        _ahorro_row(
            tipo_activo="plazo_fijo",
            monto_aporte=Decimal("100000.00"),
            tasa=Decimal("36.50"),
            fecha_aporte=date(2026, 6, 23),
            vencimiento=date(2026, 7, 23),
        ),
        rate=None, bond_prices={}, today=date(2026, 8, 23),
    )
    # 30 días al vencimiento; después del vencimiento no sigue devengando.
    assert fixed["valor_actual"] == Decimal("103000.00")
    assert fixed["rendimiento_pct"] == 3.0


def test_ahorro_fails_soft_when_market_data_is_missing():
    unvalued = api._valorizar_ahorro(
        _ahorro_row(cantidad=Decimal("100")),
        rate=None, bond_prices={}, today=date(2026, 7, 23),
    )
    assert unvalued["valorizado"] is False
    assert unvalued["valor_actual"] is None
    assert unvalued["rendimiento"] is None

    manual = api._valorizar_ahorro(
        _ahorro_row(tipo_activo="fondo", valor_manual=Decimal("120000.00")),
        rate=None, bond_prices={}, today=date(2026, 7, 23),
    )
    assert manual["valor_actual"] == Decimal("120000.00")
    assert manual["rendimiento_pct"] == 20.0


def test_ahorro_fondo_accrues_effective_annual_rate():
    # Un FCI tipo Cocos Pesos Plus: TEA 27,50%. A los 365 días el factor es
    # exactamente 1,275 (compuesto), no 1 + 0,275 simple.
    fund = api._valorizar_ahorro(
        _ahorro_row(
            tipo_activo="fondo",
            monto_aporte=Decimal("100000.00"),
            tasa=Decimal("27.50"),
            tasa_tipo="TEA",
            fecha_aporte=date(2025, 7, 23),
        ),
        rate=None, bond_prices={}, today=date(2026, 7, 23),
    )
    assert fund["valor_actual"] == Decimal("127500.00")
    assert fund["rendimiento_pct"] == 27.5
    assert "TEA 27.50%" in fund["detalle"]

    # El valor manual actualizado le gana a la tasa estimada.
    manual = api._valorizar_ahorro(
        _ahorro_row(
            tipo_activo="fondo",
            monto_aporte=Decimal("100000.00"),
            tasa=Decimal("27.50"),
            tasa_tipo="TEA",
            valor_manual=Decimal("131000.00"),
            fecha_aporte=date(2025, 7, 23),
        ),
        rate=None, bond_prices={}, today=date(2026, 7, 23),
    )
    assert manual["valor_actual"] == Decimal("131000.00")
    assert manual["detalle"] == "valor informado manualmente"


def test_ahorro_usd_remunerado_accrues_before_converting():
    position = api._valorizar_ahorro(
        _ahorro_row(
            cantidad=Decimal("100"),
            tasa=Decimal("5.00"),
            tasa_tipo="TNA",
            fecha_aporte=date(2026, 5, 11),
        ),
        rate=1500.0, bond_prices={}, today=date(2026, 7, 23),
    )
    # 73 días: 100 × (1 + 0,05 × 73/365) = 101 USD → × $1.500 = $151.500
    assert position["valor_actual"] == Decimal("151500.00")
    assert "101.00 USD" in position["detalle"]


def test_ahorro_fondo_en_dolares_convierte_con_la_cotizacion():
    fund = api._valorizar_ahorro(
        _ahorro_row(
            tipo_activo="fondo",
            moneda_aporte="USD",
            monto_aporte=Decimal("1000.00"),
            valor_manual=Decimal("1050.00"),
        ),
        rate=1500.0, bond_prices={}, today=date(2026, 7, 23),
    )
    assert fund["valor_actual"] == Decimal("1575000.00")
    assert fund["aporte_ars"] == Decimal("1500000.00")
    assert fund["rendimiento_pct"] == 5.0

    sin_cotizacion = api._valorizar_ahorro(
        _ahorro_row(
            tipo_activo="fondo",
            moneda_aporte="USD",
            monto_aporte=Decimal("1000.00"),
            valor_manual=Decimal("1050.00"),
        ),
        rate=None, bond_prices={}, today=date(2026, 7, 23),
    )
    assert sin_cotizacion["valorizado"] is False


def test_bond_price_map_prefers_ars_24h_variant():
    board = {"items": [
        {"symbol": "AL30", "currency": "USD", "settlement": "CI", "last": 59.75},
        {"symbol": "AL30", "currency": "ARS", "settlement": "48 h", "last": 86000.0},
        {"symbol": "AL30", "currency": "ARS", "settlement": "24 h", "last": 86340.0},
        {"symbol": "GD30", "currency": "ARS", "settlement": "24 h", "last": None},
    ]}
    prices = api._bond_price_map(board)
    assert prices == {"AL30": 86340.0}


def test_ahorro_model_requires_type_specific_fields():
    with pytest.raises(ValueError):
        api.AhorroIn(tipo_activo="bono", descripcion="AL30", monto_aporte="1000")
    with pytest.raises(ValueError):
        api.AhorroIn(tipo_activo="usd", descripcion="USD", monto_aporte="1000")
    with pytest.raises(ValueError):
        api.AhorroIn(tipo_activo="plazo_fijo", descripcion="PF", monto_aporte="1000")

    bono = api.AhorroIn(
        tipo_activo="bono", descripcion="AL30", monto_aporte="1000",
        simbolo=" al30 ", cantidad="100",
    )
    assert bono.simbolo == "AL30"


def test_resolver_locks_then_creates_and_marks_pending_resolved():
    pending_id = UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
    pending = {
        "id": pending_id,
        "estado": "esperando",
        "clase": "fijo",
        "moneda": "ARS",
        "cuenta": "tarjeta_credito",
        "categoria": "refinanciacion",
        "descripcion": "Resumen sintético",
        "beneficiario": "Naranja X",
        "fecha": date(2026, 8, 3),
        "ref_externa": "naranja-pend:2026-08-03",
    }
    connection = FakeConnection(pendings={pending_id: pending})

    result = asyncio.run(
        api.resolver_pendiente(pending_id, api.MontoIn(monto="88750.50"), FakePool(connection))
    )

    assert result["status"] == "creado"
    assert connection.pendings[pending_id]["estado"] == "resuelto"
    assert connection.transactions["naranja-pend:2026-08-03"]["monto"] == Decimal("88750.50")
