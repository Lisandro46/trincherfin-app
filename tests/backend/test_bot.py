from decimal import Decimal

import httpx
import pytest

import bot as telegram_bot


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("88750", Decimal("88750.00")),
        ("88750,50", Decimal("88750.50")),
        ("88.750,50", Decimal("88750.50")),
        ("19.99", Decimal("19.99")),
        ("$ 1.234", Decimal("1234.00")),
    ],
)
def test_parse_monto_supported_formats(raw, expected):
    assert telegram_bot.parse_monto(raw) == expected


@pytest.mark.parametrize("raw", ["0", "-1", "1.2.3", "1,234.56", "12,345", "9999999999999"])
def test_parse_monto_rejects_invalid_or_ambiguous_values(raw):
    with pytest.raises(ValueError):
        telegram_bot.parse_monto(raw)


def test_natural_parser_keeps_ambiguous_pago_and_factura_as_expenses():
    assert telegram_bot.parse("pago 1500")["tipo"] == "gasto"
    assert telegram_bot.parse("factura 1500")["tipo"] == "gasto"
    assert telegram_bot.parse("+1500 cliente")["tipo"] == "ingreso"
    assert telegram_bot.parse("usd 19.99 servicio")["monto"] == "19.99"


@pytest.mark.parametrize("text", ["2 pizzas 15000", "cuota 2 de 12 50000"])
def test_natural_parser_rejects_multiple_numeric_candidates(text):
    with pytest.raises(telegram_bot.AmbiguousAmountError):
        telegram_bot.parse(text)
    assert telegram_bot.parse("gasto -1500") is None


def test_pending_selector_must_be_unique_and_long_enough():
    pending = [
        {"id": "abcdef12-0000-0000-0000-000000000000"},
        {"id": "abcdef34-0000-0000-0000-000000000000"},
    ]
    assert telegram_bot._select_pending(pending, "abcdef") is None
    assert telegram_bot._select_pending(pending, "abcdef12")["id"].startswith("abcdef12")
    assert telegram_bot._select_pending(pending, "abc") is None


@pytest.mark.parametrize(
    ("status_code", "payload", "expected"),
    [
        (200, {"status": "creado"}, telegram_bot.ApiOutcome.CREADO),
        (200, {"status": "duplicado"}, telegram_bot.ApiOutcome.DUPLICADO),
        (409, {"status": "colision"}, telegram_bot.ApiOutcome.COLISION),
        (500, {"detail": "boom"}, telegram_bot.ApiOutcome.ERROR),
    ],
)
def test_api_outcomes_are_not_all_counted_as_duplicates(status_code, payload, expected):
    response = httpx.Response(status_code, json=payload)
    assert telegram_bot._api_outcome(response) == expected


def test_budget_alert_line_only_fires_at_80_and_100_percent():
    items = [{
        "categoria": "supermercado", "moneda": "ARS",
        "monto": "100000", "gastado": "87000", "porcentaje": 87.0,
    }]
    warning = telegram_bot.budget_alert_line(items, "supermercado", "ARS")
    assert warning.startswith("⚠️") and "87%" in warning

    items[0]["porcentaje"] = 104.0
    exceeded = telegram_bot.budget_alert_line(items, "supermercado", "ARS")
    assert exceeded.startswith("🚨") and "104%" in exceeded

    items[0]["porcentaje"] = 30.0
    assert telegram_bot.budget_alert_line(items, "supermercado", "ARS") is None
    assert telegram_bot.budget_alert_line(items, "otra", "ARS") is None
    assert telegram_bot.budget_alert_line(items, "supermercado", "USD") is None


def test_build_resumen_text_includes_every_section(monkeypatch):
    import asyncio

    async def fake_get(path, *, params=None, expected_type=None):
        if path == "/resumen":
            return {
                "mes": "2026-07",
                "balance": [{"moneda": "ARS", "ingresos": 100000, "gastos": 40000, "balance": 60000}],
                "categorias": [{"categoria": "supermercado", "moneda": "ARS", "total": 30000}],
                "saldo_cuenta": [],
            }
        if path == "/presupuestos":
            return {"mes": "2026-07", "presupuestos": [{
                "categoria": "supermercado", "moneda": "ARS",
                "monto": 35000, "gastado": 30000, "porcentaje": 85.7,
            }]}
        if path == "/deudas":
            return [{"descripcion": "Préstamo", "moneda": "ARS", "monto_cuota": 10000, "dia_venc": 5}]
        if path == "/pendientes":
            return [{"id": "aaaaaaaa-0000-0000-0000-000000000000"}]
        raise AssertionError(f"ruta inesperada: {path}")

    monkeypatch.setattr(telegram_bot, "_get_api_json", fake_get)
    texto = asyncio.run(telegram_bot.build_resumen_text("semanal"))

    assert "arranca la semana" in texto
    assert "60.000,00" in texto
    assert "supermercado" in texto
    assert "Presupuestos al límite" in texto
    assert "Vencimientos del mes" in texto
    assert "factura(s) pendiente(s)" in texto


def test_build_resumen_text_degrades_when_api_is_down(monkeypatch):
    import asyncio

    async def failing_get(path, *, params=None, expected_type=None):
        raise httpx.ConnectError("sin red")

    monkeypatch.setattr(telegram_bot, "_get_api_json", failing_get)
    texto = asyncio.run(telegram_bot.build_resumen_text("mensual"))

    assert "arranca el mes" in texto
    assert "No pude leer el balance del mes" in texto
