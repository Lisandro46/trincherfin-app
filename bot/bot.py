"""
TrincherFin — Bot de Telegram (carga desde el cel)

Escribís en lenguaje natural y lo registra vía la API:
    nafta 8000 efectivo
    super 15300 tarjeta comida
    +50000 cliente uala            → ingreso
    usd 19.99 inner circle tarjeta → gasto en dólares
    alquiler 250000 banco fijo

Comandos:
    /start /ayuda   → cómo se usa
    /hoy            → movimientos de hoy
    /mes            → balance del mes + top categorías
    /saldo          → neto por cuenta
    /deudas         → deudas/cuotas activas

Seguridad: solo responde al ALLOWED_CHAT_ID (tu chat). Ignora a cualquier otro.
"""
from __future__ import annotations

import os
import re
import subprocess
import tempfile
from datetime import datetime
from decimal import Decimal, InvalidOperation
from enum import Enum
from zoneinfo import ZoneInfo

import httpx
from telegram import Update
from telegram.ext import (
    Application, CommandHandler, MessageHandler, ContextTypes, filters,
)

from pdfmacro import PdfParseError, parse_macro_pdf


def _required_env(name: str) -> str:
    value = os.environ.get(name)
    if value is None or not value.strip():
        raise RuntimeError(f"{name} debe estar configurada y no puede estar vacía")
    return value.strip()


BOT_TOKEN = _required_env("TELEGRAM_BOT_TOKEN")
API_URL = os.environ.get("TRINCHERFIN_API_URL", "http://api:8010")
API_KEY = _required_env("TRINCHERFIN_API_KEY")
ALLOWED_CHAT_ID = int(_required_env("ALLOWED_CHAT_ID"))  # tu chat_id de Telegram

HEADERS = {"X-API-Key": API_KEY}
BUSINESS_TZ = ZoneInfo("America/Argentina/Buenos_Aires")

# Resumen automático: "semanal" (lunes 09:00) y/o "mensual" (día 1 09:00).
RESUMEN_AUTO = {
    parte.strip().lower()
    for parte in os.environ.get("RESUMEN_AUTO", "semanal,mensual").split(",")
    if parte.strip()
}
RESUMEN_HORA = 9  # hora local de Córdoba en que salen los resúmenes
BUDGET_WARN_THRESHOLD = 80.0

# ─── Diccionarios de reconocimiento ────────────────────────────────────────
CUENTAS = {
    "efectivo": "efectivo", "efe": "efectivo", "cash": "efectivo",
    "uala": "uala", "ualá": "uala",
    "banco": "banco", "debito": "tarjeta_debito", "débito": "tarjeta_debito",
    "tarjeta": "tarjeta_credito", "credito": "tarjeta_credito", "crédito": "tarjeta_credito",
    "visa": "tarjeta_credito", "master": "tarjeta_credito", "naranja": "tarjeta_credito",
    "mp": "mercadopago", "mercadopago": "mercadopago", "mercado": "mercadopago",
    "fondo": "fondo", "ahorro": "fondo", "inversion": "fondo", "inversión": "fondo",
}
# categoría -> (categoria_normalizada, clase fijo/variable)
CATEGORIAS = {
    "alquiler": ("alquiler", "fijo"),
    "luz": ("servicios", "fijo"), "gas": ("servicios", "fijo"),
    "agua": ("servicios", "fijo"), "internet": ("servicios", "fijo"),
    "servicios": ("servicios", "fijo"), "expensas": ("servicios", "fijo"),
    "suscripcion": ("suscripciones", "fijo"), "suscripción": ("suscripciones", "fijo"),
    "netflix": ("suscripciones", "fijo"), "spotify": ("suscripciones", "fijo"),
    "super": ("supermercado", "variable"), "súper": ("supermercado", "variable"),
    "supermercado": ("supermercado", "variable"), "mandados": ("supermercado", "variable"),
    "comida": ("comida", "variable"), "resto": ("comida", "variable"),
    "delivery": ("comida", "variable"),
    "nafta": ("transporte", "variable"), "combustible": ("transporte", "variable"),
    "transporte": ("transporte", "variable"), "uber": ("transporte", "variable"),
    "salud": ("salud", "variable"), "farmacia": ("salud", "variable"),
    "remedios": ("salud", "variable"),
    "colegio": ("educacion", "fijo"), "cuota": ("educacion", "fijo"),
    "educacion": ("educacion", "fijo"),
    "familia": ("familia", "variable"), "chicos": ("familia", "variable"),
    "ocio": ("ocio", "variable"), "salida": ("ocio", "variable"),
}
INGRESO_KWS = {"ingreso", "cobre", "cobré", "cobro", "sueldo", "cliente", "entro", "entró"}


class ApiOutcome(str, Enum):
    CREADO = "creado"
    DUPLICADO = "duplicado"
    COLISION = "colision"
    ERROR = "error"


class AmbiguousAmountError(ValueError):
    pass


def _api_outcome(response: httpx.Response) -> ApiOutcome:
    try:
        payload = response.json()
    except ValueError:
        return ApiOutcome.ERROR
    status = payload.get("status") if isinstance(payload, dict) else None
    if response.status_code == 409 or status == "colision":
        return ApiOutcome.COLISION
    if not response.is_success:
        return ApiOutcome.ERROR
    if status == "creado":
        return ApiOutcome.CREADO
    if status == "duplicado":
        return ApiOutcome.DUPLICADO
    return ApiOutcome.ERROR


def parse_monto(raw: str) -> Decimal:
    """Interpreta formatos AR y decimal con punto sin convertir primero a float."""
    value = raw.strip().replace("$", "").replace(" ", "")
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?", value):
        normalized = value.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d+,\d{1,2}", value):
        normalized = value.replace(",", ".")
    elif re.fullmatch(r"\d+\.\d{1,2}", value) or re.fullmatch(r"\d+", value):
        normalized = value
    else:
        raise ValueError("formato de monto inválido")
    try:
        amount = Decimal(normalized)
    except InvalidOperation as exc:
        raise ValueError("formato de monto inválido") from exc
    if not amount.is_finite() or amount <= 0:
        raise ValueError("el monto debe ser positivo")
    decimals = max(-amount.as_tuple().exponent, 0)
    integer_digits = max(len(amount.as_tuple().digits) - decimals, 1)
    if decimals > 2 or integer_digits > 12:
        raise ValueError("el monto excede NUMERIC(14,2)")
    return amount.quantize(Decimal("0.01"))


def _business_today():
    return datetime.now(BUSINESS_TZ).date()


def parse(texto: str) -> dict | None:
    """Convierte texto libre en un movimiento. Devuelve dict o None si no hay monto."""
    t = texto.strip().lower()
    tokens = t.split()

    # ¿ingreso? por signo + o por palabra clave
    es_ingreso = t.startswith("+") or any(k in tokens for k in INGRESO_KWS)

    # moneda
    moneda = "ARS"
    if re.search(r"\b(usd|u\$s|dolar|dólar|dolares|dólares)\b", t):
        moneda = "USD"

    # Un único candidato evita cargar cantidades/cuotas como si fueran importes.
    candidates: list[Decimal] = []
    for tok in tokens:
        if tok.startswith("-"):
            continue
        limpio = tok.removeprefix("+").replace("$", "")
        try:
            candidates.append(parse_monto(limpio))
        except ValueError:
            continue
    if not candidates:
        return None
    if len(candidates) > 1:
        raise AmbiguousAmountError("el mensaje contiene más de un monto posible")
    monto = candidates[0]

    # cuenta
    cuenta = "efectivo"
    for tok in tokens:
        if tok in CUENTAS:
            cuenta = CUENTAS[tok]
            break

    # categoría + clase
    categoria, clase = ("otros", "variable")
    for tok in tokens:
        if tok in CATEGORIAS:
            categoria, clase = CATEGORIAS[tok]
            break

    tipo = "ingreso" if es_ingreso else "gasto"
    if tipo == "ingreso":
        clase = None
        if categoria == "otros":
            categoria = "ingreso"

    return {
        "tipo": tipo, "monto": format(monto, "f"), "moneda": moneda, "cuenta": cuenta,
        "categoria": categoria, "clase": clase, "descripcion": texto.strip(),
        "origen": "telegram", "fecha": _business_today().isoformat(),
    }


def _guard(update: Update) -> bool:
    return update.effective_chat and update.effective_chat.id == ALLOWED_CHAT_ID


def fmt(n) -> str:
    return f"{Decimal(str(n)):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _pending_lines(pend: list[dict]) -> list[str]:
    lines = []
    for pending in pend:
        selector = str(pending["id"])[:8]
        fecha = pending.get("fecha") or "sin fecha"
        beneficiario = pending.get("beneficiario") or "sin beneficiario"
        descripcion = pending.get("descripcion") or "sin descripción"
        lines.append(f"• `{selector}` · {fecha} · {beneficiario} · {descripcion}")
    return lines


def _select_pending(pend: list[dict], selector: str) -> dict | None:
    selector = selector.strip().lower()
    if len(selector) < 6:
        return None
    matches = [p for p in pend if str(p["id"]).lower().startswith(selector)]
    return matches[0] if len(matches) == 1 else None


async def _get_api_json(path: str, *, params: dict | None = None, expected_type=None):
    async with httpx.AsyncClient() as client:
        response = await client.get(f"{API_URL}{path}", params=params, headers=HEADERS)
    response.raise_for_status()
    payload = response.json()
    if expected_type is not None and not isinstance(payload, expected_type):
        raise ValueError("respuesta JSON con tipo inesperado")
    if expected_type is list and not all(isinstance(item, dict) for item in payload):
        raise ValueError("la lista JSON contiene elementos inválidos")
    return payload


def _require_keys(items: list[dict], required: set[str]) -> None:
    if any(not required.issubset(item) for item in items):
        raise ValueError("respuesta JSON incompleta")


async def _fetch_budgets() -> list[dict]:
    data = await _get_api_json("/presupuestos", expected_type=dict)
    items = data.get("presupuestos")
    if not isinstance(items, list) or not all(isinstance(i, dict) for i in items):
        raise ValueError("presupuestos inválidos")
    _require_keys(items, {"categoria", "monto", "moneda", "gastado"})
    return items


def budget_alert_line(items: list[dict], categoria: str, moneda: str) -> str | None:
    """Aviso al cruzar el 80% o el 100% del presupuesto de la categoría."""
    for item in items:
        if item.get("categoria") != categoria or item.get("moneda") != moneda:
            continue
        pct = item.get("porcentaje")
        if not isinstance(pct, (int, float)):
            return None
        limite = f"límite {moneda} {fmt(item['monto'])}"
        if pct >= 100:
            return f"🚨 Presupuesto de {categoria} superado: {pct:.0f}% ({limite})"
        if pct >= BUDGET_WARN_THRESHOLD:
            return f"⚠️ Presupuesto de {categoria} al {pct:.0f}% ({limite})"
        return None
    return None


def _budget_lines(items: list[dict], *, solo_alertas: bool = False) -> list[str]:
    lines = []
    for item in items:
        pct = item.get("porcentaje")
        if not isinstance(pct, (int, float)):
            continue
        if solo_alertas and pct < BUDGET_WARN_THRESHOLD:
            continue
        icon = "🚨" if pct >= 100 else ("⚠️" if pct >= BUDGET_WARN_THRESHOLD else "✅")
        lines.append(
            f"{icon} {item['categoria']}: {item['moneda']} {fmt(item['gastado'])} "
            f"de {fmt(item['monto'])} ({pct:.0f}%)"
        )
    return lines


# ─── Handlers ──────────────────────────────────────────────────────────────
AYUDA = (
    "💰 *TrincherFin* — cargá gastos escribiendo normal:\n\n"
    "`nafta 8000 efectivo`\n"
    "`super 15300 tarjeta`\n"
    "`+50000 cliente uala`  _(ingreso)_\n"
    "`usd 19.99 inner circle tarjeta`  _(dólares)_\n"
    "`alquiler 250000 banco`\n\n"
    "*Comandos:*\n"
    "/hoy — movimientos de hoy\n"
    "/mes — balance del mes\n"
    "/saldo — neto por cuenta\n"
    "/deudas — deudas activas\n"
    "/presupuestos — cómo venís contra tus límites\n"
    "/pendientes — facturas que el robot no pudo leer\n"
    "/factura <monto> — cargar el monto de una factura pendiente"
)


async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _guard(update):
        return
    await update.message.reply_text(AYUDA, parse_mode="Markdown")


async def cmd_pendientes(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _guard(update):
        return
    try:
        async with httpx.AsyncClient() as c:
            r = await c.get(f"{API_URL}/pendientes", headers=HEADERS)
        r.raise_for_status()
        pend = r.json()
        if not isinstance(pend, list):
            raise ValueError("respuesta inválida")
    except (httpx.HTTPError, ValueError):
        await update.message.reply_text("⚠️ No pude consultar las facturas pendientes.")
        return
    if not pend:
        await update.message.reply_text("No tenés facturas pendientes 👌")
        return
    lineas = _pending_lines(pend)
    instruccion = "/factura <monto>" if len(pend) == 1 else "/factura <código> <monto>"
    await update.message.reply_text(
        "*Facturas pendientes:*\n" + "\n".join(lineas) + f"\n\nRespondé: `{instruccion}`",
        parse_mode="Markdown")


async def cmd_factura(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Resuelve una factura; con varias exige un selector estable de UUID."""
    if not _guard(update):
        return
    try:
        async with httpx.AsyncClient() as c:
            r = await c.get(f"{API_URL}/pendientes", headers=HEADERS)
        r.raise_for_status()
        pend = r.json()
        if not isinstance(pend, list):
            raise ValueError("respuesta inválida")
    except (httpx.HTTPError, ValueError):
        await update.message.reply_text("⚠️ No pude consultar las facturas pendientes.")
        return
    if not pend:
        await update.message.reply_text("No tenés facturas pendientes 👌")
        return
    if not ctx.args:
        lineas = _pending_lines(pend)
        instruccion = "/factura <monto>" if len(pend) == 1 else "/factura <código> <monto>"
        await update.message.reply_text(
            "*Pendientes:*\n" + "\n".join(lineas) + f"\n\nRespondé: `{instruccion}`",
            parse_mode="Markdown")
        return

    if len(pend) == 1:
        p = pend[0]
        raw = ctx.args[-1]
    else:
        if len(ctx.args) != 2:
            await update.message.reply_text(
                "Hay varias facturas. Usá `/factura <código> <monto>`.",
                parse_mode="Markdown",
            )
            return
        p = _select_pending(pend, ctx.args[0])
        if p is None:
            await update.message.reply_text("No encontré un pendiente único con ese código.")
            return
        raw = ctx.args[1]
    try:
        monto = parse_monto(raw)
    except ValueError:
        await update.message.reply_text(
            "No entendí el monto. Ej: `/factura 88.750,50`", parse_mode="Markdown"
        )
        return
    try:
        async with httpx.AsyncClient() as c:
            r2 = await c.post(
                f"{API_URL}/pendientes/{p['id']}/resolver",
                json={"monto": format(monto, "f")},
                headers=HEADERS,
            )
    except httpx.HTTPError:
        await update.message.reply_text("⚠️ Error de red; el pendiente no se confirmó.")
        return
    outcome = _api_outcome(r2)
    if outcome == ApiOutcome.CREADO:
        await update.message.reply_text(
            f"✅ Cargado: {p['beneficiario']} {p['moneda']} {fmt(monto)} · {p['categoria']}")
    elif outcome == ApiOutcome.DUPLICADO:
        await update.message.reply_text("ℹ️ La factura ya estaba cargada; cerré el pendiente.")
    elif outcome == ApiOutcome.COLISION:
        await update.message.reply_text(
            "⚠️ La referencia ya existe con datos distintos. No modifiqué el pendiente."
        )
    else:
        await update.message.reply_text("⚠️ No pude cargar; el pendiente no se confirmó.")


async def cmd_hoy(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _guard(update):
        return
    hoy = _business_today().isoformat()
    try:
        rows = await _get_api_json(
            "/tx",
            params={"desde": hoy, "hasta": hoy, "limit": 50},
            expected_type=list,
        )
        _require_keys(rows, {"tipo", "moneda", "monto", "categoria", "cuenta"})
    except (httpx.HTTPError, ValueError):
        await update.message.reply_text("⚠️ No pude consultar los movimientos de hoy.")
        return
    if not rows:
        await update.message.reply_text("Hoy no cargaste nada todavía.")
        return
    lineas = [
        f"{'🟢' if x['tipo']=='ingreso' else '🔴'} {x['moneda']} {fmt(x['monto'])} · {x['categoria']} · {x['cuenta']}"
        for x in rows
    ]
    await update.message.reply_text("*Hoy:*\n" + "\n".join(lineas), parse_mode="Markdown")


async def cmd_mes(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _guard(update):
        return
    try:
        d = await _get_api_json(
            "/resumen",
            params={"mes": _business_today().strftime("%Y-%m")},
            expected_type=dict,
        )
        if not isinstance(d.get("balance"), list) or not isinstance(d.get("categorias"), list):
            raise ValueError("resumen incompleto")
        _require_keys(d["balance"], {"moneda", "ingresos", "gastos", "balance"})
        _require_keys(d["categorias"], {"categoria", "moneda", "total"})
        if not isinstance(d.get("mes"), str):
            raise ValueError("mes inválido")
    except (httpx.HTTPError, ValueError):
        await update.message.reply_text("⚠️ No pude consultar el resumen del mes.")
        return
    out = [f"*Mes {d['mes']}*"]
    for b in d["balance"]:
        out.append(f"\n{b['moneda']}: 🟢 {fmt(b['ingresos'])}  🔴 {fmt(b['gastos'])}  = *{fmt(b['balance'])}*")
    top = d["categorias"][:5]
    if top:
        out.append("\n\n_Top gastos:_")
        for cat in top:
            out.append(f"• {cat['categoria']} ({cat['moneda']}): {fmt(cat['total'])}")
    await update.message.reply_text("\n".join(out), parse_mode="Markdown")


async def cmd_saldo(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _guard(update):
        return
    try:
        summary = await _get_api_json("/resumen", expected_type=dict)
        saldos = summary.get("saldo_cuenta")
        if not isinstance(saldos, list):
            raise ValueError("saldo incompleto")
        _require_keys(saldos, {"cuenta", "moneda", "neto"})
    except (httpx.HTTPError, ValueError):
        await update.message.reply_text("⚠️ No pude consultar los saldos.")
        return
    if not saldos:
        await update.message.reply_text("Sin movimientos cargados.")
        return
    lineas = [f"• {s['cuenta']} ({s['moneda']}): {fmt(s['neto'])}" for s in saldos]
    await update.message.reply_text("*Neto por cuenta:*\n" + "\n".join(lineas), parse_mode="Markdown")


async def cmd_presupuestos(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _guard(update):
        return
    try:
        items = await _fetch_budgets()
    except (httpx.HTTPError, ValueError):
        await update.message.reply_text("⚠️ No pude consultar los presupuestos.")
        return
    if not items:
        await update.message.reply_text(
            "No tenés presupuestos definidos. Se cargan desde el panel, pestaña ➕ Cargar."
        )
        return
    lineas = _budget_lines(items)
    await update.message.reply_text(
        "*Presupuestos del mes:*\n" + "\n".join(lineas), parse_mode="Markdown"
    )


async def cmd_deudas(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _guard(update):
        return
    try:
        rows = await _get_api_json("/deudas", expected_type=list)
        _require_keys(rows, {"descripcion", "moneda"})
    except (httpx.HTTPError, ValueError):
        await update.message.reply_text("⚠️ No pude consultar las deudas.")
        return
    if not rows:
        await update.message.reply_text("No tenés deudas cargadas. 👌")
        return
    lineas = []
    for x in rows:
        cuotas = f" ({x['cuotas_pagas']}/{x['cuotas_total']})" if x.get("cuotas_total") else ""
        venc = f" · vence día {x['dia_venc']}" if x.get("dia_venc") else ""
        cuota = fmt(x["monto_cuota"]) if x.get("monto_cuota") else "?"
        lineas.append(f"• {x['descripcion']}: {x['moneda']} {cuota}{cuotas}{venc}")
    await update.message.reply_text("*Deudas activas:*\n" + "\n".join(lineas), parse_mode="Markdown")


async def on_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not _guard(update):
        return
    try:
        mov = parse(update.message.text)
    except AmbiguousAmountError:
        await update.message.reply_text(
            "Veo más de un número. Mandá un solo monto, por ejemplo: `pizzas 15000`.",
            parse_mode="Markdown",
        )
        return
    if mov is None:
        await update.message.reply_text("No encontré un monto. Probá: `nafta 8000 efectivo`", parse_mode="Markdown")
        return
    try:
        async with httpx.AsyncClient() as c:
            r = await c.post(f"{API_URL}/tx", json=mov, headers=HEADERS)
    except httpx.HTTPError:
        await update.message.reply_text("⚠️ Error de red al cargar. Reintentá.")
        return
    outcome = _api_outcome(r)
    if outcome == ApiOutcome.CREADO:
        emoji = "🟢" if mov["tipo"] == "ingreso" else "🔴"
        clase = f" · {mov['clase']}" if mov.get("clase") else ""
        lineas = [
            f"{emoji} Cargado: {mov['moneda']} {fmt(mov['monto'])} · {mov['categoria']} · {mov['cuenta']}{clase}"
        ]
        if mov["tipo"] == "gasto":
            # Aviso best-effort: la carga ya se confirmó aunque esto falle.
            try:
                alerta = budget_alert_line(
                    await _fetch_budgets(), mov["categoria"], mov["moneda"]
                )
            except (httpx.HTTPError, ValueError):
                alerta = None
            if alerta:
                lineas.append(alerta)
        await update.message.reply_text("\n".join(lineas))
    elif outcome == ApiOutcome.DUPLICADO:
        await update.message.reply_text("ℹ️ Ese movimiento ya estaba cargado.")
    elif outcome == ApiOutcome.COLISION:
        await update.message.reply_text("⚠️ Referencia repetida con datos distintos; no cargué nada.")
    else:
        await update.message.reply_text(f"⚠️ Error al cargar ({r.status_code}). Reintentá.")


async def on_document(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Recibe un PDF de resumen de tarjeta, lo parsea y carga el desglose."""
    if not _guard(update):
        return
    doc = update.message.document
    if not doc or not (doc.file_name or "").lower().endswith(".pdf"):
        await update.message.reply_text("Mandame un PDF de resumen de tarjeta 📄")
        return
    await update.message.reply_text("📄 Recibí el PDF, procesando…")
    tg_file = await doc.get_file()
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as temp_pdf:
        path = temp_pdf.name
    try:
        await tg_file.download_to_drive(path)
        converted = subprocess.run(
            ["pdftotext", "-layout", path, "-"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if converted.returncode != 0:
            raise PdfParseError("pdftotext no pudo extraer el contenido")
        r = parse_macro_pdf(converted.stdout)
        async with httpx.AsyncClient() as c:
            resp = await c.post(
                f"{API_URL}/tx/batch",
                json={"transactions": r["items"]},
                headers=HEADERS,
                timeout=30,
            )
        outcome = _api_outcome(resp)
        if outcome in (ApiOutcome.CREADO, ApiOutcome.DUPLICADO):
            payload = resp.json()
            await update.message.reply_text(
                f"✅ {r['tarjeta']} · resumen {r['resumen_mes']}\n"
                f"{payload['creados']} consumos cargados "
                f"({payload['duplicados']} ya estaban).\n"
                f"Control ARS {r['totales']['ARS']} · USD {r['totales']['USD']}.\n"
                f"Miralo en 💳 Tarjetas o en 📋 Análisis."
            )
        elif outcome == ApiOutcome.COLISION:
            await update.message.reply_text(
                "⚠️ El resumen choca con datos distintos ya cargados. No se escribió ninguna línea."
            )
        else:
            await update.message.reply_text(
                f"⚠️ La API rechazó el resumen ({resp.status_code}); no se confirmó la carga."
            )
    except PdfParseError as exc:
        await update.message.reply_text(f"⚠️ Resumen rechazado: {exc}")
    except httpx.HTTPError:
        await update.message.reply_text("⚠️ Error de red; no se confirmó la carga del resumen.")
    except Exception as e:
        await update.message.reply_text(f"⚠️ No pude procesar el PDF: {e}")
    finally:
        if os.path.exists(path):
            os.unlink(path)


# ─── Resumen automático ────────────────────────────────────────────────────
async def build_resumen_text(etiqueta: str) -> str:
    """Arma el resumen periódico. Cada sección degrada sola si su fuente falla."""
    titulo = "arranca la semana" if etiqueta == "semanal" else "arranca el mes"
    out = [f"📬 *Tu resumen — {titulo}*"]

    try:
        d = await _get_api_json(
            "/resumen",
            params={"mes": _business_today().strftime("%Y-%m")},
            expected_type=dict,
        )
        _require_keys(d.get("balance") or [], {"moneda", "ingresos", "gastos", "balance"})
        for b in d["balance"]:
            out.append(
                f"{b['moneda']}: 🟢 {fmt(b['ingresos'])}  🔴 {fmt(b['gastos'])}  = *{fmt(b['balance'])}*"
            )
        top = [
            c for c in (d.get("categorias") or [])
            if isinstance(c, dict) and {"categoria", "moneda", "total"}.issubset(c)
        ][:5]
        if top:
            out.append("\n_Top gastos del mes:_")
            out.extend(
                f"• {c['categoria']} ({c['moneda']}): {fmt(c['total'])}" for c in top
            )
    except (httpx.HTTPError, ValueError):
        out.append("⚠️ No pude leer el balance del mes.")

    try:
        alertas = _budget_lines(await _fetch_budgets(), solo_alertas=True)
        if alertas:
            out.append("\n_Presupuestos al límite:_")
            out.extend(alertas)
    except (httpx.HTTPError, ValueError):
        pass

    try:
        deudas = await _get_api_json("/deudas", expected_type=list)
        _require_keys(deudas, {"descripcion", "moneda"})
        proximas = [x for x in deudas if x.get("dia_venc")]
        if proximas:
            out.append("\n_Vencimientos del mes:_")
            for x in proximas:
                cuota = fmt(x["monto_cuota"]) if x.get("monto_cuota") else "?"
                out.append(f"• {x['descripcion']}: {x['moneda']} {cuota} · día {x['dia_venc']}")
    except (httpx.HTTPError, ValueError):
        pass

    try:
        pend = await _get_api_json("/pendientes", expected_type=list)
        if pend:
            out.append(f"\n📄 Tenés {len(pend)} factura(s) pendiente(s): /pendientes")
    except (httpx.HTTPError, ValueError):
        pass

    return "\n".join(out)


async def job_resumen_diario(context: ContextTypes.DEFAULT_TYPE) -> None:
    """Corre todos los días a las 09:00; decide solo si hoy toca mandar algo."""
    hoy = datetime.now(BUSINESS_TZ)
    if "mensual" in RESUMEN_AUTO and hoy.day == 1:
        etiqueta = "mensual"
    elif "semanal" in RESUMEN_AUTO and hoy.weekday() == 0:
        etiqueta = "semanal"
    else:
        return
    try:
        texto = await build_resumen_text(etiqueta)
    except Exception:  # noqa: BLE001 — el job no debe tumbar el scheduler
        return
    await context.bot.send_message(
        chat_id=ALLOWED_CHAT_ID, text=texto, parse_mode="Markdown"
    )


def main() -> None:
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler(["start", "ayuda"], cmd_start))
    app.add_handler(CommandHandler("hoy", cmd_hoy))
    app.add_handler(CommandHandler("mes", cmd_mes))
    app.add_handler(CommandHandler("saldo", cmd_saldo))
    app.add_handler(CommandHandler("deudas", cmd_deudas))
    app.add_handler(CommandHandler("presupuestos", cmd_presupuestos))
    app.add_handler(CommandHandler("pendientes", cmd_pendientes))
    app.add_handler(CommandHandler("factura", cmd_factura))
    app.add_handler(MessageHandler(filters.Document.PDF, on_document))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    if RESUMEN_AUTO and app.job_queue is not None:
        from datetime import time as dtime

        app.job_queue.run_daily(
            job_resumen_diario, time=dtime(RESUMEN_HORA, 0, tzinfo=BUSINESS_TZ)
        )
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
