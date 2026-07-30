"""Fuentes externas y normalización para el módulo Pulso financiero.

Los fetchers de este módulo sólo consultan URLs constantes. No aceptan destinos
provistos por el usuario y nunca registran identificadores fiscales ni payloads.
"""

from __future__ import annotations

import asyncio
import json
import math
import re
import time
import unicodedata
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlencode, urlsplit
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

import httpx


DOLAR_API_URL = "https://dolarapi.com/v1/dolares"
BCRA_EXCHANGE_URL = (
    "https://api.bcra.gob.ar/estadisticascambiarias/v1.0/Cotizaciones/USD"
)
BCRA_INDICATORS_URL = (
    "https://api.bcra.gob.ar/estadisticas/v4.0/monetarias"
    "?categoria=Principales%20Variables&limit=1000"
)
BCRA_CREDIT_BASE_URL = "https://api.bcra.gob.ar/CentralDeDeudores/v1.0/Deudas"
BYMA_FREE_BASE_URL = (
    "https://open.bymadata.com.ar/vanoms-be-core/rest/api/bymadata/free"
)
BYMA_INDEX_URL = f"{BYMA_FREE_BASE_URL}/index-price"
BYMA_EQUITIES_URL = f"{BYMA_FREE_BASE_URL}/leading-equity"
BYMA_BONDS_URL = f"{BYMA_FREE_BASE_URL}/public-bonds"
BYMA_QUOTE_URL = f"{BYMA_FREE_BASE_URL}/bnown/fichatecnica/especies/cotizacion"
BYMA_HISTORY_URL = f"{BYMA_FREE_BASE_URL}/chart/historical-series/history"
COUNTRY_RISK_URL = (
    "https://api.argentinadatos.com/v1/finanzas/indices/riesgo-pais/ultimo"
)
DOLAR_HISTORY_BASE_URL = "https://api.argentinadatos.com/v1/cotizaciones/dolares"
# Casas que grafica el histórico, con el nombre corto que se muestra en la leyenda.
DOLAR_HISTORY_CASAS = (
    ("oficial", "Oficial"),
    ("blue", "Blue"),
    ("bolsa", "MEP"),
    ("contadoconliqui", "CCL"),
)

NEWS_FEEDS = (
    ("El Economista · Finanzas", "https://eleconomista.com.ar/finanzas/feed/"),
    ("El Economista · Economía", "https://eleconomista.com.ar/economia/feed/"),
)

ALLOWED_UPSTREAM_HOSTS = {
    "api.bcra.gob.ar",
    "api.argentinadatos.com",
    "dolarapi.com",
    "eleconomista.com.ar",
    "open.bymadata.com.ar",
    "www.eleconomista.com.ar",
}
MAX_JSON_BYTES = 2_000_000
MAX_FEED_BYTES = 1_000_000

QUOTE_ORDER = {
    "oficial": 0,
    "blue": 1,
    "bolsa": 2,
    "contadoconliqui": 3,
    "mayorista": 4,
    "tarjeta": 5,
    "cripto": 6,
}
ALLOWED_QUOTES = frozenset(QUOTE_ORDER)
QUOTE_NAMES = {
    "oficial": "Oficial",
    "blue": "Blue",
    "bolsa": "MEP",
    "contadoconliqui": "CCL",
    "mayorista": "Mayorista",
    "tarjeta": "Tarjeta",
    "cripto": "Cripto",
}

PUBLIC_CACHE_TTLS = {
    "dollars": 5 * 60,
    "markets": 5 * 60,
    "indicators": 6 * 60 * 60,
    "news": 15 * 60,
    "bonds": 5 * 60,
    # El histórico se actualiza una vez por día; la serie completa es pesada.
    "dollar_history": 12 * 60 * 60,
}
PULSE_COMPONENTS = ("dollars", "markets", "indicators", "news")
PUBLIC_FORCE_FLOOR_SECONDS = 60
_PUBLIC_CACHE: dict[str, dict] = {}
_PUBLIC_LOCKS = {key: asyncio.Lock() for key in PUBLIC_CACHE_TTLS}

# Serie histórica de bonos (endpoint UDF de BYMA). El símbolo remoto se arma
# como "ESPECIE 24hs"; la validación es estricta porque viaja en la URL.
BOND_HISTORY_RANGES = {"1m": 31, "3m": 93, "6m": 186, "1a": 366}
BOND_HISTORY_SETTLEMENTS = {
    "CI": "CI",
    "24 h": "24hs",
    "24hs": "24hs",
    "48 h": "48hs",
    "48hs": "48hs",
}
BOND_HISTORY_TTL_SECONDS = 60 * 60
_BOND_HISTORY_MAX_ENTRIES = 64
_BOND_HISTORY_CACHE: dict[tuple[str, str, str], dict] = {}
_BOND_HISTORY_LOCK = asyncio.Lock()
_BUENOS_AIRES_TZ = ZoneInfo("America/Argentina/Buenos_Aires")

SITUATION_LABELS = {
    0: "Sin clasificación",
    1: "Normal",
    2: "Riesgo bajo",
    3: "Riesgo medio",
    4: "Riesgo alto",
    5: "Irrecuperable",
}

PREFERRED_INDICATORS = (
    ("reservas internacionales", "Reservas"),
    ("tasa de politica monetaria", "Tasa de política"),
    ("unidad de valor adquisitivo", "UVA"),
    ("coeficiente de estabilizacion de referencia", "CER"),
    ("tamar", "TAMAR"),
    ("base monetaria", "Base monetaria"),
)


class UpstreamError(RuntimeError):
    """Error seguro de una fuente remota; no incluye URL ni datos sensibles."""

    def __init__(self, source: str, reason: str = "no disponible"):
        super().__init__(f"{source}: {reason}")
        self.source = source
        self.reason = reason


# Nombre histórico conservado en la capa HTTP de la aplicación.
PulseSourceError = UpstreamError


def normalize_identifier(value: object) -> str:
    """Normaliza CUIT/CUIL/CDI y exige exactamente los 11 dígitos del BCRA."""
    if not isinstance(value, str):
        raise ValueError("Ingresá un CUIT, CUIL o CDI válido")
    normalized = re.sub(r"[\s.-]", "", value.strip())
    if not re.fullmatch(r"[0-9]{11}", normalized):
        raise ValueError("El CUIT, CUIL o CDI debe tener exactamente 11 dígitos")
    return normalized


def mask_identifier(identifier: str) -> str:
    return f"••-•••••-{identifier[-4:]}"


def _plain(value: object, *, limit: int = 180) -> str:
    text = " ".join(str(value or "").split())
    return text[:limit]


def _number(value: object) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _fold(value: object) -> str:
    text = unicodedata.normalize("NFKD", _plain(value, limit=500))
    return "".join(char for char in text if not unicodedata.combining(char)).lower()


def _iso_datetime(value: object) -> str | None:
    raw = _plain(value, limit=80)
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        try:
            parsed = parsedate_to_datetime(raw)
        except (TypeError, ValueError, OverflowError):
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _safe_https_url(value: object, *, hosts: set[str]) -> str | None:
    raw = _plain(value, limit=1000)
    if not raw:
        return None
    parsed = urlsplit(raw)
    hostname = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or hostname not in hosts:
        return None
    return raw


def _validate_final_host(response: httpx.Response, source: str) -> None:
    host = (response.url.host or "").lower()
    if response.url.scheme != "https" or host not in ALLOWED_UPSTREAM_HOSTS:
        raise UpstreamError(source, "redirección rechazada")


async def _get_bytes(
    client: httpx.AsyncClient,
    url: str,
    *,
    source: str,
    max_bytes: int,
    not_found_ok: bool = False,
) -> bytes | None:
    try:
        response = await client.get(url)
    except (httpx.TimeoutException, httpx.NetworkError, httpx.ProtocolError) as exc:
        raise UpstreamError(source) from exc
    _validate_final_host(response, source)
    if response.status_code == 404 and not_found_ok:
        return None
    if response.status_code != 200:
        raise UpstreamError(source, f"respuesta HTTP {response.status_code}")
    content = response.content
    if len(content) > max_bytes:
        raise UpstreamError(source, "respuesta demasiado grande")
    return content


async def _get_json(
    client: httpx.AsyncClient,
    url: str,
    *,
    source: str,
    not_found_ok: bool = False,
) -> object | None:
    content = await _get_bytes(
        client,
        url,
        source=source,
        max_bytes=MAX_JSON_BYTES,
        not_found_ok=not_found_ok,
    )
    if content is None:
        return None
    try:
        return json.loads(content)
    except (TypeError, ValueError) as exc:
        raise UpstreamError(source, "JSON inválido") from exc


async def _post_json(
    client: httpx.AsyncClient,
    url: str,
    *,
    source: str,
    payload: dict,
) -> object:
    try:
        response = await client.post(url, json=payload)
    except (httpx.TimeoutException, httpx.NetworkError, httpx.ProtocolError) as exc:
        raise UpstreamError(source) from exc
    _validate_final_host(response, source)
    if response.status_code != 200:
        raise UpstreamError(source, f"respuesta HTTP {response.status_code}")
    if len(response.content) > MAX_JSON_BYTES:
        raise UpstreamError(source, "respuesta demasiado grande")
    try:
        return json.loads(response.content)
    except (TypeError, ValueError) as exc:
        raise UpstreamError(source, "JSON inválido") from exc


def _unwrap_results(payload: object) -> object | None:
    if not isinstance(payload, dict):
        return None
    status = payload.get("status")
    if status not in (None, 200):
        return None
    return payload.get("results")


async def fetch_dollars(client: httpx.AsyncClient) -> dict:
    dolar_result, bcra_result = await asyncio.gather(
        _get_json(client, DOLAR_API_URL, source="DolarAPI"),
        _get_json(client, BCRA_EXCHANGE_URL, source="BCRA cambiario"),
        return_exceptions=True,
    )

    quotes: list[dict] = []
    if isinstance(dolar_result, list):
        for raw in dolar_result:
            if not isinstance(raw, dict):
                continue
            code = _plain(raw.get("casa"), limit=40).lower()
            buy = _number(raw.get("compra"))
            sell = _number(raw.get("venta"))
            if code not in ALLOWED_QUOTES or buy is None or sell is None:
                continue
            if buy < 0 or sell <= 0:
                continue
            quotes.append(
                {
                    "code": code,
                    "name": QUOTE_NAMES[code],
                    "buy": buy,
                    "sell": sell,
                    "updated_at": _iso_datetime(raw.get("fechaActualizacion")),
                }
            )
    quotes.sort(key=lambda item: QUOTE_ORDER[item["code"]])

    official_sell = next(
        (item["sell"] for item in quotes if item["code"] == "oficial"), None
    )
    for quote in quotes:
        quote["gap_percent"] = (
            round((quote["sell"] / official_sell - 1) * 100, 2)
            if official_sell and quote["code"] != "oficial"
            else 0.0
        )

    bcra_reference = None
    if isinstance(bcra_result, dict):
        results = _unwrap_results(bcra_result)
        rows = results if isinstance(results, list) else [results]
        for row in rows:
            if not isinstance(row, dict):
                continue
            detail = row.get("detalle")
            for item in detail if isinstance(detail, list) else []:
                if not isinstance(item, dict) or item.get("codigoMoneda") != "USD":
                    continue
                value = _number(item.get("tipoCotizacion"))
                if value is not None and value > 0:
                    bcra_reference = {
                        "value": value,
                        "date": _plain(row.get("fecha"), limit=20) or None,
                    }
                    break
            if bcra_reference:
                break

    sources = [
        {
            "name": "DolarAPI",
            "ok": bool(quotes),
            "url": "https://dolarapi.com/docs/argentina/",
        },
        {
            "name": "BCRA",
            "ok": bcra_reference is not None,
            "url": "https://www.bcra.gob.ar/apis-banco-central/",
        },
    ]
    if not quotes and bcra_reference is None:
        raise UpstreamError("Mercados")
    return {"items": quotes, "bcra_reference": bcra_reference, "sources": sources}


async def fetch_indicators(client: httpx.AsyncClient) -> dict:
    payload = await _get_json(client, BCRA_INDICATORS_URL, source="BCRA monetario")
    results = _unwrap_results(payload)
    if not isinstance(results, list):
        raise UpstreamError("BCRA monetario", "estructura inesperada")

    candidates = [item for item in results if isinstance(item, dict)]
    selected: list[dict] = []
    used_ids: set[int] = set()
    for needle, short_name in PREFERRED_INDICATORS:
        match = next(
            (
                item
                for item in candidates
                if needle in _fold(item.get("descripcion"))
                and isinstance(item.get("idVariable"), int)
                and item["idVariable"] not in used_ids
                and _number(item.get("ultValorInformado")) is not None
            ),
            None,
        )
        if match is None:
            continue
        used_ids.add(match["idVariable"])
        selected.append(
            {
                "id": match["idVariable"],
                "name": short_name,
                "description": _plain(match.get("descripcion"), limit=150),
                "value": _number(match.get("ultValorInformado")),
                "unit": _plain(match.get("unidadExpresion"), limit=80),
                "date": _plain(match.get("ultFechaInformada"), limit=20) or None,
                "periodicity": _plain(match.get("periodicidad"), limit=10),
            }
        )
        if len(selected) >= 6:
            break

    if not selected:
        raise UpstreamError("BCRA monetario", "sin variables reconocidas")
    return {
        "items": selected,
        "source": {
            "name": "BCRA · Estadísticas monetarias v4",
            "url": "https://www.bcra.gob.ar/apis-banco-central/",
        },
    }


def _byma_rows(payload: object) -> list[dict]:
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        return []
    return [row for row in payload["data"] if isinstance(row, dict)]


def _byma_security(rows: list[dict], symbol: str) -> dict | None:
    matches = [row for row in rows if _plain(row.get("symbol"), limit=20) == symbol]
    if not matches:
        return None
    # BYMA usa 1 para contado inmediato y 2 para 24 horas. Para una referencia
    # cotidiana preferimos 24 h, y caemos a CI si ese ticker no está disponible.
    matches.sort(key=lambda row: 0 if str(row.get("settlementType")) == "2" else 1)
    return matches[0]


def _byma_market_item(
    row: dict,
    *,
    symbol: str,
    name: str,
    group: str,
) -> dict | None:
    value = _number(row.get("trade"))
    if value is None or value <= 0:
        return None
    raw_change = _number(row.get("imbalance"))
    return {
        "symbol": symbol,
        "name": name,
        "group": group,
        "value": value,
        "unit": "ARS",
        "change_percent": round(raw_change * 100, 2) if raw_change is not None else None,
        "bid": _number(row.get("bidPrice")),
        "ask": _number(row.get("offerPrice")),
        "settlement": "24 h" if str(row.get("settlementType")) == "2" else "CI",
        "delayed": True,
    }


async def fetch_markets(client: httpx.AsyncClient) -> dict:
    byma_body = {
        "excludeZeroPxAndQty": False,
        "T2": False,
        "T1": True,
        "T0": False,
        "Content-Type": "application/json",
    }
    index_result, equities_result, bonds_result, gd30_result, risk_result = await asyncio.gather(
        _post_json(
            client,
            BYMA_INDEX_URL,
            source="BYMA índices",
            payload={},
        ),
        _post_json(
            client,
            BYMA_EQUITIES_URL,
            source="BYMA acciones",
            payload={},
        ),
        _post_json(
            client,
            BYMA_BONDS_URL,
            source="BYMA bonos",
            payload=byma_body,
        ),
        _post_json(
            client,
            BYMA_QUOTE_URL,
            source="BYMA GD30",
            payload={
                "symbol": "GD30",
                "settlementType": "2",
                "Content-Type": "application/json",
            },
        ),
        _get_json(client, COUNTRY_RISK_URL, source="ArgentinaDatos riesgo país"),
        return_exceptions=True,
    )

    items: list[dict] = []
    index_rows = _byma_rows(index_result)
    merval = next(
        (row for row in index_rows if _plain(row.get("symbol"), limit=20) == "M"),
        None,
    )
    if merval is not None:
        value = _number(merval.get("price"))
        raw_change = _number(merval.get("variation"))
        if value is not None and value > 0:
            items.append({
                "symbol": "MERVAL",
                "name": "S&P Merval",
                "group": "Índice",
                "value": value,
                "unit": "puntos",
                "change_percent": (
                    round(raw_change * 100, 2) if raw_change is not None else None
                ),
                "date": _plain(merval.get("date"), limit=20) or None,
                "delayed": True,
            })

    if isinstance(risk_result, dict):
        risk_value = _number(risk_result.get("valor"))
        if risk_value is not None and risk_value >= 0:
            items.append({
                "symbol": "RIESGO_PAIS",
                "name": "Riesgo país",
                "group": "Riesgo",
                "value": risk_value,
                "unit": "pb",
                "change_percent": None,
                "date": _plain(risk_result.get("fecha"), limit=20) or None,
                "delayed": False,
            })

    equity_names = {
        "GGAL": "Grupo Galicia",
        "YPFD": "YPF",
        "PAMP": "Pampa Energía",
        "BMA": "Banco Macro",
    }
    equity_rows = _byma_rows(equities_result)
    for symbol, name in equity_names.items():
        row = _byma_security(equity_rows, symbol)
        item = (
            _byma_market_item(row, symbol=symbol, name=name, group="Acción líder")
            if row is not None
            else None
        )
        if item is not None:
            items.append(item)

    bond_names = {
        "AL30": "Bono AL30",
        "GD30": "Bono GD30",
        "AL35": "Bono AL35",
        "AE38": "Bono AE38",
    }
    bond_rows = _byma_rows(bonds_result) + _byma_rows(gd30_result)
    for symbol, name in bond_names.items():
        row = _byma_security(bond_rows, symbol)
        item = (
            _byma_market_item(row, symbol=symbol, name=name, group="Bono soberano")
            if row is not None
            else None
        )
        if item is not None:
            items.append(item)

    byma_ok = any(item["symbol"] != "RIESGO_PAIS" for item in items)
    risk_ok = any(item["symbol"] == "RIESGO_PAIS" for item in items)
    if not items:
        raise UpstreamError("Mercados")
    return {
        "items": items,
        "delayed": True,
        "sources": [
            {
                "name": "BYMA Open Data",
                "url": "https://open.bymadata.com.ar/",
                "ok": byma_ok,
            },
            {
                "name": "ArgentinaDatos",
                "url": "https://argentinadatos.com/docs/operations/get-finanzas-indices-riesgo-pais-ultimo",
                "ok": risk_ok,
            },
        ],
    }


def _normalize_bond_quote(raw: object) -> dict | None:
    if not isinstance(raw, dict):
        return None
    symbol = _plain(raw.get("symbol"), limit=20).upper()
    if not re.fullmatch(r"[A-Z0-9]{2,20}", symbol):
        return None
    settlement_code = str(raw.get("settlementType") or "")
    settlement = {"1": "CI", "2": "24 h", "3": "48 h"}.get(
        settlement_code, settlement_code or "—"
    )
    currency = _plain(raw.get("denominationCcy"), limit=8).upper()
    if currency not in {"ARS", "USD"}:
        currency = "OTRA"
    last = _number(raw.get("trade"))
    if last is None:
        last = _number(raw.get("settlementPrice"))
    bid = _number(raw.get("bidPrice"))
    ask = _number(raw.get("offerPrice"))
    raw_change = _number(raw.get("imbalance"))
    volume = _number(raw.get("volume"))
    if volume is None:
        volume = _number(raw.get("tradeVolume"))
    return {
        "symbol": symbol,
        "currency": currency,
        "settlement": settlement,
        "last": last if last is not None and last > 0 else None,
        "change_percent": (
            round(raw_change * 100, 2) if raw_change is not None else None
        ),
        "bid": bid if bid is not None and bid > 0 else None,
        "ask": ask if ask is not None and ask > 0 else None,
        "volume": volume if volume is not None and volume >= 0 else None,
        "operations": (
            raw.get("numberOfOrders")
            if isinstance(raw.get("numberOfOrders"), int)
            and raw["numberOfOrders"] >= 0
            else None
        ),
        "maturity_date": _plain(raw.get("maturityDate"), limit=20) or None,
        "updated_at": _plain(raw.get("tradeHour"), limit=20) or None,
    }


async def _fetch_bond_page(
    client: httpx.AsyncClient, page_number: int
) -> dict:
    payload = await _post_json(
        client,
        BYMA_BONDS_URL,
        source="BYMA panel de bonos",
        payload={
            "excludeZeroPxAndQty": False,
            "T2": True,
            "T1": True,
            "T0": True,
            "page_number": page_number,
            "page_size": 500,
            "Content-Type": "application/json",
        },
    )
    if not isinstance(payload, dict):
        raise UpstreamError("BYMA panel de bonos", "estructura inesperada")
    return payload


async def fetch_all_bonds(client: httpx.AsyncClient) -> dict:
    first = await _fetch_bond_page(client, 1)
    content = first.get("content") if isinstance(first.get("content"), dict) else {}
    page_count = content.get("page_count")
    page_count = page_count if isinstance(page_count, int) else 1
    # Límite defensivo: hoy BYMA responde dos páginas con tamaño 500.
    page_count = max(1, min(page_count, 5))
    remaining = await asyncio.gather(
        *(_fetch_bond_page(client, page) for page in range(2, page_count + 1)),
        return_exceptions=True,
    )
    payloads = [first, *(item for item in remaining if isinstance(item, dict))]
    partial = any(isinstance(item, Exception) for item in remaining)

    unique: dict[tuple[str, str, str], dict] = {}
    for payload in payloads:
        for raw in _byma_rows(payload):
            quote = _normalize_bond_quote(raw)
            if quote is None:
                continue
            key = (quote["symbol"], quote["currency"], quote["settlement"])
            previous = unique.get(key)
            if previous is None or (quote.get("volume") or 0) > (previous.get("volume") or 0):
                unique[key] = quote

    items = sorted(
        unique.values(),
        key=lambda item: (item["symbol"], item["currency"], item["settlement"]),
    )
    if not items:
        raise UpstreamError("BYMA panel de bonos", "sin cotizaciones reconocidas")
    total_available = content.get("total_elements_count")
    return {
        "items": items,
        "total_available": (
            total_available if isinstance(total_available, int) else len(items)
        ),
        "partial": partial,
        "warning": (
            "BYMA no respondió una de las páginas; el panel puede estar incompleto."
            if partial
            else None
        ),
        "delayed": True,
        "source": {
            "name": "BYMA Open Data",
            "url": "https://open.bymadata.com.ar/",
        },
    }


def _normalize_bond_history(payload: object, *, source: str) -> list[dict]:
    if not isinstance(payload, dict) or payload.get("s") not in {"ok", "no_data"}:
        raise UpstreamError(source, "estructura inesperada")
    times = payload.get("t")
    closes = payload.get("c")
    if not isinstance(times, list) or not isinstance(closes, list):
        raise UpstreamError(source, "estructura inesperada")
    points: list[dict] = []
    for raw_moment, raw_close in zip(times, closes):
        moment = _number(raw_moment)
        close = _number(raw_close)
        if moment is None or close is None or close <= 0:
            continue
        trade_date = datetime.fromtimestamp(moment, tz=_BUENOS_AIRES_TZ).date()
        points.append({"date": trade_date.isoformat(), "close": round(close, 4)})
    points.sort(key=lambda item: item["date"])
    return points


async def _fetch_bond_history_remote(
    client: httpx.AsyncClient, symbol: str, settlement_suffix: str, days: int
) -> dict:
    source = "BYMA serie histórica"
    now_epoch = int(time.time())
    query = urlencode(
        {
            "symbol": f"{symbol} {settlement_suffix}",
            "resolution": "D",
            "from": now_epoch - days * 86_400,
            "to": now_epoch,
        }
    )
    payload = await _get_json(client, f"{BYMA_HISTORY_URL}?{query}", source=source)
    points = _normalize_bond_history(payload, source=source)
    change_percent = None
    if len(points) >= 2 and points[0]["close"] > 0:
        change_percent = round(
            (points[-1]["close"] / points[0]["close"] - 1) * 100, 2
        )
    return {
        "points": points,
        "count": len(points),
        "change_percent": change_percent,
        "delayed": True,
        "warning": ("Sin datos para el rango elegido." if not points else None),
        "source": {
            "name": "BYMA Open Data",
            "url": "https://open.bymadata.com.ar/",
        },
    }


def _validated_bond_history_key(
    symbol: object, settlement: object, range_key: object
) -> tuple[str, str, str]:
    normalized_symbol = _plain(symbol, limit=20).upper()
    if not re.fullmatch(r"[A-Z0-9]{2,20}", normalized_symbol):
        raise ValueError("Especie inválida")
    normalized_settlement = BOND_HISTORY_SETTLEMENTS.get(_plain(settlement, limit=8))
    if normalized_settlement is None:
        raise ValueError("Plazo de liquidación inválido")
    normalized_range = _plain(range_key, limit=4)
    if normalized_range not in BOND_HISTORY_RANGES:
        raise ValueError("Rango inválido")
    return normalized_symbol, normalized_settlement, normalized_range


async def _cached_bond_history(
    client: httpx.AsyncClient, key: tuple[str, str, str], *, force: bool
) -> dict:
    symbol, settlement_suffix, range_key = key
    async with _BOND_HISTORY_LOCK:
        now = time.monotonic()
        stored = _BOND_HISTORY_CACHE.get(key)
        if stored is not None:
            age = now - stored["stored_at"]
            if age < BOND_HISTORY_TTL_SECONDS and (
                not force or age < PUBLIC_FORCE_FLOOR_SECONDS
            ):
                return {
                    **stored["payload"],
                    "status": "ok",
                    "cached": True,
                    "stale": False,
                    "fetched_at": stored["fetched_at"],
                }
        try:
            payload = await _fetch_bond_history_remote(
                client, symbol, settlement_suffix, BOND_HISTORY_RANGES[range_key]
            )
        except UpstreamError:
            if stored is None:
                raise
            return {
                **stored["payload"],
                "status": "ok",
                "cached": True,
                "stale": True,
                "fetched_at": stored["fetched_at"],
                "warning": "La fuente no respondió; mostramos la última lectura.",
            }
        payload = {
            **payload,
            "symbol": symbol,
            "settlement": settlement_suffix,
            "range": range_key,
        }
        fetched_at = _utc_now_iso()
        _BOND_HISTORY_CACHE[key] = {
            "payload": payload,
            "stored_at": time.monotonic(),
            "fetched_at": fetched_at,
        }
        while len(_BOND_HISTORY_CACHE) > _BOND_HISTORY_MAX_ENTRIES:
            oldest = min(
                _BOND_HISTORY_CACHE, key=lambda item: _BOND_HISTORY_CACHE[item]["stored_at"]
            )
            del _BOND_HISTORY_CACHE[oldest]
        return {
            **payload,
            "status": "ok",
            "cached": False,
            "stale": False,
            "fetched_at": fetched_at,
        }


async def fetch_bond_history(
    symbol: object,
    settlement: object,
    range_key: object,
    client: httpx.AsyncClient | None = None,
    *,
    force: bool = False,
) -> dict:
    """Serie histórica diaria de una especie. Valida antes de tocar la red."""
    key = _validated_bond_history_key(symbol, settlement, range_key)
    if client is not None:
        return await _cached_bond_history(client, key, force=force)
    async with _client() as owned_client:
        return await _cached_bond_history(owned_client, key, force=force)


def _parse_feed(content: bytes, source_name: str) -> list[dict]:
    upper_content = content.upper()
    if b"<!DOCTYPE" in upper_content or b"<!ENTITY" in upper_content:
        raise UpstreamError(source_name, "RSS rechazado")
    try:
        root = ElementTree.fromstring(content)
    except ElementTree.ParseError as exc:
        raise UpstreamError(source_name, "RSS inválido") from exc
    items: list[dict] = []
    for node in root.findall("./channel/item")[:20]:
        title = _plain(node.findtext("title"), limit=220)
        link = _safe_https_url(
            node.findtext("link"), hosts={"eleconomista.com.ar", "www.eleconomista.com.ar"}
        )
        if not title or link is None:
            continue
        items.append(
            {
                "title": title,
                "url": link,
                "source": source_name,
                "published_at": _iso_datetime(node.findtext("pubDate")),
                "category": _plain(node.findtext("category"), limit=50),
            }
        )
    return items


async def fetch_news(client: httpx.AsyncClient) -> dict:
    results = await asyncio.gather(
        *(
            _get_bytes(
                client,
                url,
                source=name,
                max_bytes=MAX_FEED_BYTES,
            )
            for name, url in NEWS_FEEDS
        ),
        return_exceptions=True,
    )
    news: list[dict] = []
    sources: list[dict] = []
    for (name, url), result in zip(NEWS_FEEDS, results, strict=True):
        ok = isinstance(result, bytes)
        sources.append({"name": name, "url": url, "ok": ok})
        if ok:
            news.extend(_parse_feed(result, name))

    unique: dict[str, dict] = {}
    for item in news:
        unique.setdefault(item["url"], item)
    ordered = sorted(
        unique.values(),
        key=lambda item: item.get("published_at") or "",
        reverse=True,
    )[:12]
    if not ordered:
        raise UpstreamError("Noticias")
    return {"items": ordered, "sources": sources}


def _normalize_entity(raw: object, *, historical: bool = False) -> dict | None:
    if not isinstance(raw, dict):
        return None
    entity = _plain(raw.get("entidad"), limit=150)
    amount_thousands = _number(raw.get("monto"))
    if not entity or amount_thousands is None or amount_thousands < 0:
        return None
    situation_raw = raw.get("situacion")
    situation = situation_raw if isinstance(situation_raw, int) else 0
    if situation not in SITUATION_LABELS:
        situation = 0
    flags = []
    if not historical:
        flag_labels = {
            "refinanciaciones": "Refinanciación",
            "recategorizacionOblig": "Recategorización obligatoria",
            "situacionJuridica": "Situación jurídica",
            "irrecDisposicionTecnica": "Irrecuperable técnico",
            "enRevision": "En revisión",
            "procesoJud": "Proceso judicial",
        }
        flags = [label for key, label in flag_labels.items() if raw.get(key) is True]
    return {
        "entity": entity,
        "situation": situation,
        "situation_label": SITUATION_LABELS[situation],
        "amount": round(amount_thousands * 1000, 2),
        "days_overdue": (
            raw.get("diasAtrasoPago")
            if isinstance(raw.get("diasAtrasoPago"), int)
            and raw["diasAtrasoPago"] >= 0
            else 0
        ),
        "normal_since": _plain(raw.get("fechaSit1"), limit=20) or None,
        "flags": flags,
    }


def _normalize_period(raw: object, *, historical: bool = False) -> dict | None:
    if not isinstance(raw, dict):
        return None
    period = _plain(raw.get("periodo"), limit=6)
    if not re.fullmatch(r"[0-9]{6}", period):
        return None
    entities = []
    for item in raw.get("entidades") if isinstance(raw.get("entidades"), list) else []:
        normalized = _normalize_entity(item, historical=historical)
        if normalized is not None:
            entities.append(normalized)
    entities.sort(key=lambda item: item["amount"], reverse=True)
    return {
        "period": period,
        "total_amount": round(sum(item["amount"] for item in entities), 2),
        "max_situation": max((item["situation"] for item in entities), default=0),
        "entities_count": len(entities),
        "entities": entities,
    }


def _flatten_checks(results: object) -> list[dict]:
    if not isinstance(results, dict):
        return []
    checks: list[dict] = []
    causals = results.get("causales")
    for causal in causals if isinstance(causals, list) else []:
        if not isinstance(causal, dict):
            continue
        reason = _plain(causal.get("causal"), limit=80)
        entities = causal.get("entidades")
        for entity in entities if isinstance(entities, list) else []:
            if not isinstance(entity, dict):
                continue
            entity_code = _plain(entity.get("entidad"), limit=30)
            detail = entity.get("detalle")
            for raw in detail if isinstance(detail, list) else []:
                if not isinstance(raw, dict):
                    continue
                amount = _number(raw.get("monto"))
                if amount is None or amount < 0:
                    continue
                checks.append(
                    {
                        "reason": reason,
                        "entity_code": entity_code,
                        "number": _plain(raw.get("nroCheque"), limit=40),
                        "rejected_at": _plain(raw.get("fechaRechazo"), limit=20) or None,
                        "amount": round(amount, 2),
                        "paid_at": _plain(raw.get("fechaPago"), limit=20) or None,
                        "fine_paid_at": _plain(raw.get("fechaPagoMulta"), limit=20) or None,
                        "fine_status": _plain(raw.get("estadoMulta"), limit=40) or None,
                        "company": _plain(raw.get("denomJuridica"), limit=150) or None,
                        "under_review": raw.get("enRevision") is True,
                        "legal_process": raw.get("procesoJud") is True,
                    }
                )
    checks.sort(key=lambda item: item.get("rejected_at") or "", reverse=True)
    return checks


async def fetch_credit_situation(
    client: httpx.AsyncClient, identification: str
) -> dict:
    identifier = normalize_identifier(identification)
    current_url = f"{BCRA_CREDIT_BASE_URL}/{identifier}"
    historical_url = f"{BCRA_CREDIT_BASE_URL}/Historicas/{identifier}"
    checks_url = f"{BCRA_CREDIT_BASE_URL}/ChequesRechazados/{identifier}"
    raw_results = await asyncio.gather(
        _get_json(
            client,
            current_url,
            source="BCRA deudas actuales",
            not_found_ok=True,
        ),
        _get_json(
            client,
            historical_url,
            source="BCRA deudas históricas",
            not_found_ok=True,
        ),
        _get_json(
            client,
            checks_url,
            source="BCRA cheques rechazados",
            not_found_ok=True,
        ),
        return_exceptions=True,
    )

    if all(isinstance(item, Exception) for item in raw_results):
        raise UpstreamError("BCRA Central de Deudores")
    warnings = [
        item.source
        for item in raw_results
        if isinstance(item, UpstreamError)
    ]
    current_payload, historical_payload, checks_payload = (
        None if isinstance(item, Exception) else item for item in raw_results
    )
    current_results = _unwrap_results(current_payload)
    historical_results = _unwrap_results(historical_payload)
    checks_results = _unwrap_results(checks_payload)

    name = ""
    for result in (current_results, historical_results, checks_results):
        if isinstance(result, dict) and result.get("denominacion"):
            name = _plain(result["denominacion"], limit=160)
            break

    current_periods = []
    if isinstance(current_results, dict) and isinstance(current_results.get("periodos"), list):
        current_periods = [
            period
            for raw in current_results["periodos"]
            if (period := _normalize_period(raw)) is not None
        ]
    current_periods.sort(key=lambda item: item["period"], reverse=True)
    current = current_periods[0] if current_periods else None

    history = []
    if isinstance(historical_results, dict) and isinstance(
        historical_results.get("periodos"), list
    ):
        history = [
            period
            for raw in historical_results["periodos"]
            if (period := _normalize_period(raw, historical=True)) is not None
        ]
    history.sort(key=lambda item: item["period"])
    for period in history:
        period.pop("entities", None)

    checks = _flatten_checks(checks_results)
    max_situation = current["max_situation"] if current else 0
    if current is not None:
        current["situation_label"] = SITUATION_LABELS[max_situation]
    return {
        "available": True,
        "record_found": bool(current or history or checks or name),
        "name": name or None,
        "current": current,
        "max_situation": max_situation,
        "situation_label": SITUATION_LABELS[max_situation],
        "history": history,
        "rejected_checks": {
            "count": len(checks),
            "total_amount": round(sum(item["amount"] for item in checks), 2),
            "items": checks[:50],
        },
        "partial_warnings": warnings,
        "source": {
            "name": "BCRA · Central de Deudores",
            "url": "https://www.bcra.gob.ar/situacion-crediticia/",
        },
        "correction_url": (
            "https://www.bcra.gob.ar/corregir-datos-desactualizados-en-la-central-de-deudores/"
        ),
    }


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


async def _cached_public_component(
    key: str,
    loader,
    client: httpx.AsyncClient,
    *,
    force: bool,
) -> dict:
    now = time.monotonic()
    stored = _PUBLIC_CACHE.get(key)
    if stored is not None:
        age = now - stored["stored_at"]
        if age < PUBLIC_CACHE_TTLS[key] and (
            not force or age < PUBLIC_FORCE_FLOOR_SECONDS
        ):
            return {
                **stored["payload"],
                "status": "ok",
                "cached": True,
                "stale": False,
                "fetched_at": stored["fetched_at"],
            }

    async with _PUBLIC_LOCKS[key]:
        now = time.monotonic()
        stored = _PUBLIC_CACHE.get(key)
        if stored is not None:
            age = now - stored["stored_at"]
            if age < PUBLIC_CACHE_TTLS[key] and (
                not force or age < PUBLIC_FORCE_FLOOR_SECONDS
            ):
                return {
                    **stored["payload"],
                    "status": "ok",
                    "cached": True,
                    "stale": False,
                    "fetched_at": stored["fetched_at"],
                }
        try:
            payload = await loader(client)
        except UpstreamError:
            if stored is None:
                raise
            return {
                **stored["payload"],
                "status": "ok",
                "cached": True,
                "stale": True,
                "fetched_at": stored["fetched_at"],
                "warning": "La fuente no respondió; mostramos la última lectura.",
            }

        fetched_at = _utc_now_iso()
        _PUBLIC_CACHE[key] = {
            "payload": payload,
            "stored_at": time.monotonic(),
            "fetched_at": fetched_at,
        }
        return {
            **payload,
            "status": "ok",
            "cached": False,
            "stale": False,
            "fetched_at": fetched_at,
        }


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=httpx.Timeout(10.0, connect=4.0),
        # Las fuentes son una allowlist fija. No seguir redirecciones evita que
        # una fuente comprometida pueda desviar al servidor hacia otra red.
        follow_redirects=False,
        headers={
            "Accept": "application/json, application/rss+xml, application/xml, text/xml",
            "Accept-Language": "es-AR",
            "User-Agent": "TrincherFin/1.0 (+https://finanzas.example.com)",
        },
    )


async def _fetch_pulse_with_client(client: httpx.AsyncClient, *, force: bool) -> dict:
    results = await asyncio.gather(
        _cached_public_component("dollars", fetch_dollars, client, force=force),
        _cached_public_component("markets", fetch_markets, client, force=force),
        _cached_public_component("indicators", fetch_indicators, client, force=force),
        _cached_public_component("news", fetch_news, client, force=force),
        return_exceptions=True,
    )
    response = {}
    for key, result in zip(PULSE_COMPONENTS, results, strict=True):
        if isinstance(result, Exception):
            response[key] = {
                "status": "error",
                "message": "Fuente temporalmente no disponible",
                "cached": False,
                "stale": False,
            }
        else:
            response[key] = result
    return response


async def fetch_pulse(
    client: httpx.AsyncClient | None = None, *, force: bool = False
) -> dict:
    if client is not None:
        return await _fetch_pulse_with_client(client, force=force)
    async with _client() as owned_client:
        return await _fetch_pulse_with_client(owned_client, force=force)


async def fetch_credit_snapshot(
    identification: str, client: httpx.AsyncClient | None = None
) -> dict:
    if client is not None:
        return await fetch_credit_situation(client, identification)
    async with _client() as owned_client:
        return await fetch_credit_situation(owned_client, identification)


async def fetch_dollar_history(client: httpx.AsyncClient) -> dict:
    """Serie histórica diaria (venta) de las principales casas de dólar."""
    async def one(code: str) -> object | None:
        return await _get_json(
            client,
            f"{DOLAR_HISTORY_BASE_URL}/{code}",
            source=f"ArgentinaDatos {code}",
        )

    results = await asyncio.gather(
        *(one(code) for code, _ in DOLAR_HISTORY_CASAS),
        return_exceptions=True,
    )
    series: list[dict] = []
    partial = False
    for (code, name), result in zip(DOLAR_HISTORY_CASAS, results, strict=True):
        if not isinstance(result, list):
            partial = True
            continue
        points: list[dict] = []
        for raw in result:
            if not isinstance(raw, dict):
                continue
            fecha = _plain(raw.get("fecha"), limit=10)
            value = _number(raw.get("venta"))
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fecha) or value is None or value <= 0:
                continue
            points.append({"date": fecha, "value": round(value, 2)})
        points.sort(key=lambda item: item["date"])
        if points:
            series.append({"code": code, "name": name, "points": points})
    if not series:
        raise UpstreamError("ArgentinaDatos histórico", "sin series reconocidas")
    return {
        "series": series,
        "partial": partial,
        "warning": (
            "Alguna serie de dólar no respondió; el gráfico puede estar incompleto."
            if partial
            else None
        ),
        "delayed": True,
        "source": {
            "name": "ArgentinaDatos",
            "url": "https://argentinadatos.com/docs/",
        },
    }


async def fetch_dollar_rates(
    client: httpx.AsyncClient | None = None, *, force: bool = False
) -> dict:
    """Sección de dólares (con caché compartido); para valorizar tenencias."""
    if client is not None:
        return await _cached_public_component(
            "dollars", fetch_dollars, client, force=force
        )
    async with _client() as owned_client:
        return await _cached_public_component(
            "dollars", fetch_dollars, owned_client, force=force
        )


async def fetch_bond_board(
    client: httpx.AsyncClient | None = None, *, force: bool = False
) -> dict:
    if client is not None:
        return await _cached_public_component(
            "bonds", fetch_all_bonds, client, force=force
        )
    async with _client() as owned_client:
        return await _cached_public_component(
            "bonds", fetch_all_bonds, owned_client, force=force
        )


async def fetch_dollar_history_board(
    client: httpx.AsyncClient | None = None, *, force: bool = False
) -> dict:
    if client is not None:
        return await _cached_public_component(
            "dollar_history", fetch_dollar_history, client, force=force
        )
    async with _client() as owned_client:
        return await _cached_public_component(
            "dollar_history", fetch_dollar_history, owned_client, force=force
        )


def reset_caches_for_tests() -> None:
    _PUBLIC_CACHE.clear()
    _BOND_HISTORY_CACHE.clear()
