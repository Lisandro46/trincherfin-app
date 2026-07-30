import asyncio
import json

import httpx

from api import pulse


FINANCE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
  <item>
    <title>El mercado abre con nuevas señales</title>
    <link>https://eleconomista.com.ar/finanzas/mercado-prueba-n1</link>
    <category>Finanzas</category>
    <description><![CDATA[Este contenido no debe llegar a la API.]]></description>
    <pubDate>Wed, 22 Jul 2026 12:00:00 -0300</pubDate>
  </item>
</channel></rss>
""".encode("utf-8")

ECONOMY_XML = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel>
  <item>
    <title>Reservas y tasas marcan la agenda</title>
    <link>https://eleconomista.com.ar/economia/reservas-prueba-n2</link>
    <category>Economía</category>
    <pubDate>Wed, 22 Jul 2026 11:00:00 -0300</pubDate>
  </item>
</channel></rss>
""".encode("utf-8")


def response(request, payload, status=200):
    return httpx.Response(status, json=payload, request=request)


def test_public_pulse_normalizes_sources_and_reuses_short_cache():
    calls = []

    def handler(request):
        calls.append(str(request.url))
        if request.url.host == "dolarapi.com":
            return response(request, [
                {"casa": "blue", "nombre": "Blue", "compra": 1530, "venta": 1550, "fechaActualizacion": "2026-07-22T15:59:00Z"},
                {"casa": "bolsa", "nombre": "Bolsa", "compra": 1509.8, "venta": 1512.6, "fechaActualizacion": "2026-07-22T15:59:00Z"},
                {"casa": "oficial", "nombre": "Oficial", "compra": 1450, "venta": 1500, "fechaActualizacion": "2026-07-22T13:00:00Z"},
            ])
        if request.url.host == "api.bcra.gob.ar" and "estadisticascambiarias" in request.url.path:
            return response(request, {"status": 200, "results": [{
                "fecha": "2026-07-21",
                "detalle": [{"codigoMoneda": "USD", "tipoCotizacion": 1481.5}],
            }]})
        if request.url.host == "api.bcra.gob.ar" and "monetarias" in request.url.path:
            return response(request, {"status": 200, "results": [
                {"idVariable": 1, "descripcion": "Reservas internacionales", "unidadExpresion": "En millones de USD", "periodicidad": "D", "ultFechaInformada": "2026-07-21", "ultValorInformado": 48273},
                {"idVariable": 31, "descripcion": "Unidad de Valor Adquisitivo (UVA)", "unidadExpresion": "En pesos", "periodicidad": "D", "ultFechaInformada": "2026-07-21", "ultValorInformado": 1789.2},
            ]})
        if request.url.host == "open.bymadata.com.ar" and request.url.path.endswith("/index-price"):
            return response(request, {"data": [{
                "symbol": "M", "price": 3363758.82, "variation": 0.0249,
                "date": "2026-07-22",
            }]})
        if request.url.host == "open.bymadata.com.ar" and request.url.path.endswith("/leading-equity"):
            return response(request, {"data": [
                {"symbol": "GGAL", "settlementType": "2", "trade": 8215, "imbalance": 0.032, "bidPrice": 8210, "offerPrice": 8220},
                {"symbol": "YPFD", "settlementType": "2", "trade": 82000, "imbalance": 0.017, "bidPrice": 81975, "offerPrice": 82000},
            ]})
        if request.url.host == "open.bymadata.com.ar" and request.url.path.endswith("/public-bonds"):
            return response(request, {"data": [
                {"symbol": "AL30", "settlementType": "2", "trade": 86340, "imbalance": 0.0053, "bidPrice": 86330, "offerPrice": 86340},
                {"symbol": "AL35", "settlementType": "2", "trade": 123040, "imbalance": 0.0085, "bidPrice": 123040, "offerPrice": 123050},
            ]})
        if request.url.host == "open.bymadata.com.ar" and request.url.path.endswith("/cotizacion"):
            return response(request, {"data": [
                {"symbol": "GD30", "settlementType": "2", "trade": 88170, "imbalance": 0.0034, "bidPrice": 88170, "offerPrice": 88180},
            ]})
        if request.url.host == "api.argentinadatos.com":
            return response(request, {"valor": 416, "fecha": "2026-07-20"})
        if request.url.path == "/finanzas/feed/":
            return httpx.Response(200, content=FINANCE_XML, request=request)
        if request.url.path == "/economia/feed/":
            return httpx.Response(200, content=ECONOMY_XML, request=request)
        raise AssertionError(f"URL inesperada: {request.url}")

    async def run():
        pulse.reset_caches_for_tests()
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler), follow_redirects=True
        ) as client:
            first = await pulse.fetch_pulse(client)
            second = await pulse.fetch_pulse(client)
        return first, second

    first, second = asyncio.run(run())

    assert [item["name"] for item in first["dollars"]["items"]] == [
        "Oficial", "Blue", "MEP"
    ]
    assert first["dollars"]["bcra_reference"]["value"] == 1481.5
    assert first["markets"]["items"][0]["name"] == "S&P Merval"
    assert first["markets"]["items"][0]["change_percent"] == 2.49
    assert next(item for item in first["markets"]["items"] if item["symbol"] == "AL30")["value"] == 86340
    assert next(item for item in first["markets"]["items"] if item["symbol"] == "GD30")["value"] == 88170
    assert first["indicators"]["items"][0]["value"] == 48273
    assert first["news"]["items"][0]["title"] == "El mercado abre con nuevas señales"
    assert "description" not in first["news"]["items"][0]
    assert len(calls) == 10
    assert second["dollars"]["cached"] is True
    assert second["markets"]["cached"] is True
    assert second["news"]["cached"] is True


def test_bond_board_loads_every_page_normalizes_and_reuses_cache():
    requested_pages = []

    def handler(request):
        assert request.url.path.endswith("/public-bonds")
        body = json.loads(request.content)
        requested_pages.append(body["page_number"])
        assert body["page_size"] == 500
        assert body["T0"] is True
        assert body["T1"] is True
        assert body["T2"] is True
        if body["page_number"] == 1:
            return response(request, {
                "content": {
                    "page_number": 1,
                    "page_count": 2,
                    "page_size": 500,
                    "total_elements_count": 4,
                },
                "data": [
                    {
                        "symbol": "AL30",
                        "settlementType": "2",
                        "denominationCcy": "ARS",
                        "trade": 86340,
                        "imbalance": 0.0053,
                        "bidPrice": 86330,
                        "offerPrice": 86340,
                        "volume": 100,
                    },
                    {"symbol": "símbolo inválido", "trade": 1},
                ],
            })
        assert body["page_number"] == 2
        return response(request, {
            "content": {
                "page_number": 2,
                "page_count": 2,
                "page_size": 500,
                "total_elements_count": 4,
            },
            "data": [
                {
                    "symbol": "AL30",
                    "settlementType": "2",
                    "denominationCcy": "ARS",
                    "trade": 86400,
                    "imbalance": 0.006,
                    "bidPrice": 86390,
                    "offerPrice": 86400,
                    "volume": 200,
                },
                {
                    "symbol": "GD30D",
                    "settlementType": "1",
                    "denominationCcy": "USD",
                    "trade": 59.75,
                    "imbalance": -0.002,
                    "bidPrice": 59.7,
                    "offerPrice": 59.8,
                    "volume": 80,
                },
            ],
        })

    async def run():
        pulse.reset_caches_for_tests()
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler), follow_redirects=False
        ) as client:
            first = await pulse.fetch_bond_board(client)
            second = await pulse.fetch_bond_board(client)
        return first, second

    first, second = asyncio.run(run())

    assert requested_pages == [1, 2]
    assert first["total_available"] == 4
    assert first["partial"] is False
    assert [item["symbol"] for item in first["items"]] == ["AL30", "GD30D"]
    assert first["items"][0]["last"] == 86400
    assert first["items"][0]["change_percent"] == 0.6
    assert first["items"][1]["currency"] == "USD"
    assert first["items"][1]["settlement"] == "CI"
    assert second["cached"] is True


def test_bond_history_normalizes_series_validates_input_and_reuses_cache():
    calls = []

    def handler(request):
        assert request.url.path.endswith("/chart/historical-series/history")
        params = dict(request.url.params)
        calls.append(params)
        assert params["symbol"] == "GD30 24hs"
        assert params["resolution"] == "D"
        return response(request, {
            "s": "ok",
            "t": [1776826800, 1776913200, 1776999600],
            "c": [1250.5, None, 1301.25],
            "o": [], "h": [], "l": [], "v": [],
        })

    async def run():
        pulse.reset_caches_for_tests()
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler), follow_redirects=False
        ) as client:
            first = await pulse.fetch_bond_history("gd30", "24 h", "3m", client)
            second = await pulse.fetch_bond_history("GD30", "24hs", "3m", client)
        return first, second

    first, second = asyncio.run(run())

    assert len(calls) == 1, "la segunda lectura sale del caché"
    assert first["symbol"] == "GD30"
    assert first["settlement"] == "24hs"
    assert first["range"] == "3m"
    # El None del medio se descarta; las fechas se leen en huso de Buenos Aires.
    assert first["points"] == [
        {"date": "2026-04-22", "close": 1250.5},
        {"date": "2026-04-24", "close": 1301.25},
    ]
    assert first["change_percent"] == 4.06
    assert second["cached"] is True

    for invalid in (
        ("gd30!", "24 h", "3m"),
        ("GD30", "72 h", "3m"),
        ("GD30", "24 h", "2semanas"),
    ):
        try:
            asyncio.run(pulse.fetch_bond_history(*invalid))
        except ValueError:
            pass
        else:
            raise AssertionError(f"entrada aceptada: {invalid!r}")


def test_bond_history_serves_stale_cache_when_source_fails():
    failures = {"active": False}

    def handler(request):
        if failures["active"]:
            return httpx.Response(503, request=request)
        return response(request, {
            "s": "ok",
            "t": [1776826800, 1776913200],
            "c": [100.0, 110.0],
        })

    async def run():
        pulse.reset_caches_for_tests()
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler), follow_redirects=False
        ) as client:
            fresh = await pulse.fetch_bond_history("AL30", "CI", "1m", client)
            failures["active"] = True
            pulse._BOND_HISTORY_CACHE[("AL30", "CI", "1m")]["stored_at"] -= 10_000
            stale = await pulse.fetch_bond_history("AL30", "CI", "1m", client)
        return fresh, stale

    fresh, stale = asyncio.run(run())

    assert fresh["stale"] is False
    assert stale["stale"] is True
    assert stale["points"] == fresh["points"]
    assert "última lectura" in stale["warning"]


def test_dollar_history_normalizes_series_and_skips_bad_rows():
    def handler(request):
        assert request.url.host == "api.argentinadatos.com"
        casa = request.url.path.rsplit("/", 1)[-1]
        if casa == "bolsa":  # una casa caída: la serie queda parcial, no rompe
            return httpx.Response(503, request=request)
        return response(request, [
            {"casa": casa, "compra": 1000, "venta": 1010.5, "fecha": "2026-07-20"},
            {"casa": casa, "compra": 1005, "venta": 0, "fecha": "2026-07-21"},  # venta inválida
            {"casa": casa, "compra": 1015, "venta": 1025.25, "fecha": "2026-07-19"},
            {"casa": casa, "venta": 1030, "fecha": "no-es-fecha"},  # fecha inválida
        ])

    async def run():
        pulse.reset_caches_for_tests()
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler), follow_redirects=False
        ) as client:
            first = await pulse.fetch_dollar_history_board(client)
            second = await pulse.fetch_dollar_history_board(client)
        return first, second

    first, second = asyncio.run(run())

    codes = [serie["code"] for serie in first["series"]]
    assert "bolsa" not in codes  # la fuente caída se omite
    assert first["partial"] is True
    blue = next(serie for serie in first["series"] if serie["code"] == "blue")
    # Solo sobreviven las filas válidas, ordenadas por fecha ascendente.
    assert blue["points"] == [
        {"date": "2026-07-19", "value": 1025.25},
        {"date": "2026-07-20", "value": 1010.5},
    ]
    assert second["cached"] is True


def test_public_pulse_keeps_other_components_when_one_source_is_down():
    def handler(request):
        if request.url.host == "dolarapi.com" or "estadisticascambiarias" in request.url.path:
            return httpx.Response(503, request=request)
        if request.url.host == "api.bcra.gob.ar":
            return response(request, {"status": 200, "results": [{
                "idVariable": 1,
                "descripcion": "Reservas internacionales",
                "unidadExpresion": "En millones de USD",
                "ultFechaInformada": "2026-07-21",
                "ultValorInformado": 48273,
            }]})
        return httpx.Response(200, content=FINANCE_XML, request=request)

    async def run():
        pulse.reset_caches_for_tests()
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler), follow_redirects=True
        ) as client:
            return await pulse.fetch_pulse(client)

    result = asyncio.run(run())

    assert result["dollars"]["status"] == "error"
    assert result["indicators"]["status"] == "ok"
    assert result["news"]["status"] == "ok"


def test_credit_snapshot_converts_debt_thousands_and_never_returns_identifier():
    identification = "20123456786"

    def handler(request):
        path = request.url.path
        if "/Historicas/" in path:
            return response(request, {"status": 200, "results": {
                "identificacion": identification,
                "denominacion": "PERSONA DE PRUEBA",
                "periodos": [
                    {"periodo": "202606", "entidades": [{"entidad": "BANCO TEST", "situacion": 1, "monto": 59.0, "enRevision": False, "procesoJud": False}]},
                    {"periodo": "202605", "entidades": [{"entidad": "BANCO TEST", "situacion": 2, "monto": 41.5, "enRevision": False, "procesoJud": False}]},
                ],
            }})
        if "/ChequesRechazados/" in path:
            return response(request, {"status": 200, "results": {
                "identificacion": identification,
                "denominacion": "PERSONA DE PRUEBA",
                "causales": [{"causal": "SIN FONDOS", "entidades": [{"entidad": 1, "detalle": [{
                    "nroCheque": 752395,
                    "fechaRechazo": "2026-06-08",
                    "monto": 115000,
                    "fechaPago": None,
                    "fechaPagoMulta": None,
                    "estadoMulta": "IMPAGA",
                    "enRevision": False,
                    "procesoJud": False,
                }]}]}],
            }})
        return response(request, {"status": 200, "results": {
            "identificacion": identification,
            "denominacion": "PERSONA DE PRUEBA",
            "periodos": [{"periodo": "202606", "entidades": [{
                "entidad": "BANCO TEST",
                "situacion": 1,
                "fechaSit1": "2026-05-30",
                "monto": 59.0,
                "diasAtrasoPago": 0,
                "refinanciaciones": False,
                "recategorizacionOblig": False,
                "situacionJuridica": False,
                "irrecDisposicionTecnica": False,
                "enRevision": False,
                "procesoJud": False,
            }]}],
        }})

    async def run():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler), follow_redirects=True
        ) as client:
            return await pulse.fetch_credit_snapshot(identification, client)

    result = asyncio.run(run())

    assert result["current"]["total_amount"] == 59000
    assert result["current"]["situation_label"] == "Normal"
    assert result["situation_label"] == "Normal"
    assert result["history"][0]["total_amount"] == 41500
    assert result["rejected_checks"]["items"][0]["amount"] == 115000
    assert identification not in json.dumps(result)


def test_identifier_accepts_formatting_but_rejects_non_digits_and_wrong_length():
    assert pulse.normalize_identifier("20-12345678-6") == "20123456786"
    for invalid in ("20-1234", "20-12345678-X", 20123456786):
        try:
            pulse.normalize_identifier(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError(f"identificador aceptado: {invalid!r}")
