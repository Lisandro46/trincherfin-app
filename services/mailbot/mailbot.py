"""
TrincherFin — Robot de mails (mail → API)

Lee el Gmail por IMAP cada X horas, detecta movimientos en los correos de
remitentes conocidos (Ualá, ECOGAS, EPEC y Naranja X) y los carga en la API.

Dedup: cada movimiento lleva un `ref_externa` determinístico (mismo mail →
mismo ref), así el robot puede correr todas las veces que quiera sin duplicar.

Config por variables de entorno (ver .env).
"""
from __future__ import annotations

import email
import hashlib
import imaplib
import os
import re
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from email.header import decode_header, make_header
from email.utils import getaddresses
from enum import Enum
from zoneinfo import ZoneInfo

import requests


def _required_env(name: str) -> str:
    value = os.environ.get(name)
    if value is None or not value.strip():
        raise RuntimeError(f"{name} debe estar configurada y no puede estar vacía")
    return value.strip()


MAILBOT_CUTOVER_DATE = date(2026, 7, 21)
UALA_OPERATION_ID_CUTOVER = date(2026, 7, 23)
GMAIL_AUTHSERV_ID = "mx.google.com"


def _parse_mailbot_cutover(raw: str) -> date:
    try:
        parsed = date.fromisoformat(raw)
    except ValueError as exc:
        raise RuntimeError("MAILBOT_DESDE debe tener formato YYYY-MM-DD") from exc
    if parsed != MAILBOT_CUTOVER_DATE:
        raise RuntimeError(
            "MAILBOT_DESDE debe ser 2026-07-21: es el corte inmutable posterior "
            "al backfill; cambiarlo requiere una migración de identidades"
        )
    return parsed


IMAP_HOST = os.environ.get("GMAIL_IMAP_HOST", "imap.gmail.com").strip() or "imap.gmail.com"
IMAP_USER = _required_env("GMAIL_IMAP_USER")
IMAP_PASS = _required_env("GMAIL_IMAP_PASSWORD")       # contraseña de aplicación
API = os.environ.get("TRINCHERFIN_API_URL", "http://api:8010")
KEY = _required_env("TRINCHERFIN_API_KEY")
BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()  # aviso opcional
CHAT_ID = os.environ.get("ALLOWED_CHAT_ID", "").strip()
if bool(BOT_TOKEN) != bool(CHAT_ID):
    raise RuntimeError("TELEGRAM_BOT_TOKEN y ALLOWED_CHAT_ID deben configurarse juntos")
DIAS = int(os.environ.get("MAILBOT_DIAS", "3"))         # ventana de búsqueda
INTERVALO_H = int(os.environ.get("MAILBOT_INTERVAL_HORAS", "12"))
if DIAS <= 0 or INTERVALO_H <= 0:
    raise RuntimeError("MAILBOT_DIAS y MAILBOT_INTERVAL_HORAS deben ser positivos")
# No procesar correos anteriores a esta fecha (YYYY-MM-DD). Es una barrera
# obligatoria: evita que un cambio de identidad reingeste el backfill.
DESDE_CORTE_RAW = _required_env("MAILBOT_DESDE")
DESDE_CORTE = _parse_mailbot_cutover(DESDE_CORTE_RAW)

HEADERS = {"X-API-Key": KEY, "Content-Type": "application/json"}
BUSINESS_TZ = ZoneInfo("America/Argentina/Buenos_Aires")

# Beneficiarios recurrentes con concepto conocido → (categoria, clase, descripcion).
# Personalizá este diccionario con tus propios destinatarios habituales.
CONCEPTOS = {
    "juan perez": ("alquiler", "fijo", "Alquiler mensual"),
    "clinica ejemplo sa": ("salud", "variable", "Consulta médica"),
}
# No cargar transferencias a uno mismo (poné acá tus propias variantes de nombre):
PROPIOS = ("nombre apellido", "apellido nombre")


def log(*a):
    print(_business_now().strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)


class ParseError(ValueError):
    pass


class ApiOutcome(str, Enum):
    CREADO = "creado"
    DUPLICADO = "duplicado"
    COLISION = "colision"
    ERROR = "error"


@dataclass(frozen=True)
class ApiResult:
    outcome: ApiOutcome
    detail: str = ""
    payload: dict | None = None


MONEY_RE = re.compile(
    r"(?<![\d.,])(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d{1,2})?(?![\d.,])"
)


def _money(raw: str) -> Decimal:
    try:
        value = Decimal(raw.replace(".", "").replace(",", "."))
    except InvalidOperation as exc:
        raise ParseError(f"monto inválido: {raw}") from exc
    if not value.is_finite() or value <= 0:
        raise ParseError(f"monto no positivo: {raw}")
    if max(-value.as_tuple().exponent, 0) > 2:
        raise ParseError(f"monto con más de dos decimales: {raw}")
    return value.quantize(Decimal("0.01"))


def _money_text(value: Decimal) -> str:
    return format(value.quantize(Decimal("0.01")), ".2f")


def _business_now() -> datetime:
    return datetime.now(BUSINESS_TZ)


def strip_html(s: str) -> str:
    s = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", s)
    s = re.sub(r"(?s)<[^>]+>", " ", s)
    s = re.sub(r"&nbsp;", " ", s)
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def cuerpo(msg) -> str:
    """Texto plano del mail (prefiere text/plain, si no, limpia el HTML)."""
    plain, htmls = "", ""
    if msg.is_multipart():
        for part in msg.walk():
            ct = part.get_content_type()
            if ct == "text/plain":
                plain += _decode(part)
            elif ct == "text/html":
                htmls += _decode(part)
    else:
        (plain := _decode(msg)) if msg.get_content_type() == "text/plain" else (htmls := _decode(msg))
    return (plain or strip_html(htmls)).strip()


def _decode(part) -> str:
    try:
        return part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "ignore")
    except Exception:
        return ""


def monto(txt: str) -> Decimal | None:
    """'$ 41.760,36' o '$5500' → Decimal."""
    m = re.search(rf"\$ ?({MONEY_RE.pattern})", txt)
    if not m:
        return None
    return _money(m.group(1))


def _response_result(response) -> ApiResult:
    try:
        payload = response.json()
    except ValueError:
        return ApiResult(ApiOutcome.ERROR, f"http {response.status_code}: JSON inválido")
    status = payload.get("status") if isinstance(payload, dict) else None
    if response.status_code == 409 or status == "colision":
        return ApiResult(ApiOutcome.COLISION, "colisión de ref_externa", payload)
    if not 200 <= response.status_code < 300:
        return ApiResult(ApiOutcome.ERROR, f"http {response.status_code}", payload)
    if status == "creado":
        return ApiResult(ApiOutcome.CREADO, payload=payload)
    if status == "duplicado":
        return ApiResult(ApiOutcome.DUPLICADO, payload=payload)
    return ApiResult(ApiOutcome.ERROR, f"estado inesperado: {status!r}", payload)


def _pending_command(result: ApiResult) -> str:
    pending_id = str((result.payload or {}).get("id", "")).strip()
    return f"/factura {pending_id[:8]} <monto>" if len(pending_id) >= 8 else "/pendientes"


def post_tx(tx: dict) -> ApiResult:
    try:
        r = requests.post(f"{API}/tx", json=tx, headers=HEADERS, timeout=15)
        return _response_result(r)
    except Exception as e:
        return ApiResult(ApiOutcome.ERROR, str(e))


def post_pendiente(p: dict) -> ApiResult:
    try:
        r = requests.post(f"{API}/pendientes", json=p, headers=HEADERS, timeout=15)
        return _response_result(r)
    except Exception as e:
        return ApiResult(ApiOutcome.ERROR, str(e))


def telegram(msg: str) -> None:
    if not BOT_TOKEN or not CHAT_ID:
        return
    try:
        requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
                      json={"chat_id": CHAT_ID, "text": msg}, timeout=10)
    except Exception:
        pass


MAIL_MONTHS = {
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
    "jul": 7, "ago": 8, "set": 9, "sep": 9, "oct": 10, "nov": 11, "dic": 12,
}


def _numeric_date(day: str, month: str, year: str, field: str) -> date:
    full_year = int(year) + (2000 if len(year) == 2 else 0)
    try:
        return date(full_year, int(month), int(day))
    except ValueError as exc:
        raise ParseError(f"fecha inválida en {field}") from exc


def _named_date(day: str, month: str, year: str, field: str) -> date:
    month_number = MAIL_MONTHS.get(month.casefold())
    if month_number is None:
        raise ParseError(f"mes inválido en {field}: {month}")
    full_year = int(year) + (2000 if len(year) == 2 else 0)
    try:
        return date(full_year, month_number, int(day))
    except ValueError as exc:
        raise ParseError(f"fecha inválida en {field}") from exc


def _message_identity(mid: str) -> str:
    normalized = mid.strip().lower()
    if not normalized:
        raise ParseError("el correo no tiene Message-ID")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:24]


def _authenticated_sender(msg, expected_sender: str) -> None:
    """Acepta solo un From exacto con DMARC aprobado por Gmail.

    Authentication-Results no es confiable por sí mismo. Como este servicio
    consume directamente el buzón de Gmail, únicamente se usa el primer
    resultado agregado dentro de esa frontera y se exige authserv-id exacto.
    """
    from_headers = msg.get_all("From", [])
    addresses = [address.casefold() for _, address in getaddresses(from_headers) if address]
    expected = expected_sender.casefold()
    if len(from_headers) != 1 or addresses != [expected]:
        raise ParseError(f"remitente inesperado; se esperaba {expected_sender}")

    authentication_results = msg.get_all("Authentication-Results", [])
    if not authentication_results:
        raise ParseError("correo sin Authentication-Results de Gmail")
    trusted_result = " ".join(authentication_results[0].split())
    authserv = trusted_result.split(";", 1)[0].strip().split()
    if not authserv or authserv[0].casefold().rstrip(".") != GMAIL_AUTHSERV_ID:
        raise ParseError("Authentication-Results no fue emitido por Gmail")

    expected_domain = expected.rsplit("@", 1)[1]
    for result in trusted_result.split(";")[1:]:
        if not re.match(r"\s*dmarc(?:/\d+)?\s*=\s*pass\b", result, re.I):
            continue
        header_from = re.search(r"\bheader\.from\s*=\s*([^\s;]+)", result, re.I)
        if header_from and header_from.group(1).strip('"<>').casefold().rstrip(".") == expected_domain:
            return
    raise ParseError("DMARC no pasó o no está alineado con el remitente")


def _uala_external_reference(txt: str, fecha: str, mid: str) -> str:
    mail_date = date.fromisoformat(fecha)
    if mail_date < UALA_OPERATION_ID_CUTOVER:
        return f"uala:mid:{_message_identity(mid)}"
    operation = re.search(
        r"\bId\.\s*Op\.\s*:\s*([A-Za-z0-9_-]{16,64})(?=\s|<|$)",
        txt,
        re.I,
    )
    if not operation:
        raise ParseError("transferencia Ualá sin Id. Op.")
    return f"uala:op:{operation.group(1).casefold()}"


# ─── Parsers por remitente ─────────────────────────────────────────────────
def parse_uala(subj, txt, fecha, mid):
    if "transferencia" not in (subj + " " + txt).lower():
        return None
    try:
        date.fromisoformat(fecha)
    except ValueError as exc:
        raise ParseError("fecha de correo Ualá inválida") from exc
    mm = re.search(rf"Monto:?\s*\$\s?({MONEY_RE.pattern})", txt, re.I)
    bm = re.search(r"Destinatario:?\s*(.+?)\s*(?:\r?\n|CBU)", txt, re.I)
    if not mm or not bm:
        raise ParseError("transferencia Ualá sin monto o destinatario")
    mnt = _money(mm.group(1))
    benef = bm.group(1).strip(" :\t").title()
    if not benef or any(p in benef.lower() for p in PROPIOS):
        return None  # vacío, o movimiento entre cuentas propias
    cat, clase, desc = "transferencias", "variable", f"Transferencia a {benef}"
    for k, v in CONCEPTOS.items():
        if k in benef.lower():
            cat, clase, desc = v
            break
    return dict(tipo="gasto", clase=clase, monto=_money_text(mnt), moneda="ARS", cuenta="uala",
                categoria=cat, beneficiario=benef, descripcion=desc, fecha=fecha,
                origen="mail", ref_externa=_uala_external_reference(txt, fecha, mid))


def parse_ecogas(subj, txt, fecha, mid):
    mm = re.search(rf"Total a pagar:?\s*\$\s?({MONEY_RE.pattern})", txt, re.I)
    cm = re.search(r"cuenta:?\s*(\d{6,})", txt, re.I)
    vm = re.search(r"vence\s+el\s+(\d{2})/(\d{2})/(\d{2}|\d{4})", txt, re.I)
    if not mm and not cm:
        recognized = re.search(
            r"\b(?:factura|vencimiento|vence|total\s+a\s+pagar|ecogas)\b",
            f"{subj}\n{txt}",
            re.I,
        )
        if recognized:
            raise ParseError("correo ECOGAS reconocido pero sin campos extraíbles")
        return None
    if not mm or not cm:
        raise ParseError("factura ECOGAS sin monto o cuenta")
    if not vm:
        raise ParseError("factura ECOGAS sin vencimiento")
    val = _money(mm.group(1))
    cuenta = cm.group(1)
    due = _numeric_date(*vm.groups(), "vencimiento ECOGAS")
    mes = due.strftime("%Y-%m")
    fvenc = due.isoformat()
    return dict(tipo="gasto", clase="fijo", monto=_money_text(val), moneda="ARS", cuenta="otro",
                categoria="servicios", beneficiario="ECOGAS",
                descripcion=f"Gas — cuenta {cuenta}", fecha=fvenc,
                origen="mail", ref_externa=f"ecogas:{cuenta}:{mes}")


def parse_naranja(subj, txt, fecha, mid):
    """Naranja no trae el monto en el texto (viene en un link) → deja pendiente."""
    if "resumen" not in subj.lower():
        return None
    vm = re.search(r"Vto\.?\s*(\d{2})/([A-Za-z]{3})/(\d{2}|\d{4})", subj, re.I)
    if not vm:
        raise ParseError("resumen Naranja X sin vencimiento")
    due = _named_date(*vm.groups(), "vencimiento Naranja X")
    venc = due.isoformat()
    return dict(pendiente=True, beneficiario="Naranja X", categoria="refinanciacion",
                clase="fijo", cuenta="tarjeta_credito", moneda="ARS",
                descripcion=f"Resumen Naranja X · vto {venc}", fecha=venc,
                ref_externa=f"naranja-pend:{venc}")


def parse_epec(subj, txt, fecha, mid):
    """EPEC (luz, Córdoba). El mail lista una o más facturas en tabla:
    'Titular : X  Descargar Documento Vencimiento Saldo <doc> <dd/mm/aa> $ <monto>'.
    Se cargan todas (Licha paga todas las que le llegan). Fecha = vencimiento,
    para que impacte en el mes en que se paga (igual criterio que ECOGAS)."""
    pat = re.compile(
        r"Titular\s*:\s*(.+?)\s+Descargar\s+Documento\s+Vencimiento\s+Saldo\s+"
        rf"(\d+)\s+(\d{{2}})/(\d{{2}})/(\d{{2}}|\d{{4}})\s+\$\s*({MONEY_RE.pattern})",
        re.I,
    )
    markers = len(re.findall(r"Descargar\s+Documento\s+Vencimiento\s+Saldo", txt, re.I))
    if not markers:
        if re.search(
            r"\b(?:facturas?|vencimientos?|saldos?)\b", f"{subj}\n{txt}", re.I
        ):
            raise ParseError("correo EPEC reconocido pero sin filas extraíbles")
        return None
    matches = pat.findall(txt)
    if len(matches) != markers:
        raise ParseError("factura EPEC parcialmente reconocida")
    out = []
    for tit, doc, dd, mm, yy, mon in matches:
        val = _money(mon)
        fvenc = _numeric_date(dd, mm, yy, "vencimiento EPEC").isoformat()
        titular = tit.strip().title()
        out.append(dict(tipo="gasto", clase="fijo", monto=_money_text(val), moneda="ARS", cuenta="otro",
                        categoria="servicios", beneficiario="EPEC",
                        descripcion=f"Luz EPEC — {titular} (doc {doc})", fecha=fvenc,
                        origen="mail", ref_externa=f"epec:{doc}:{fvenc}"))
    return out


REGLAS = [
    ("no-reply@uala.com.ar", parse_uala),
    ("avisos@avisos.ecogas.com.ar", parse_ecogas),
    ("avisos@oficinaepec.com.ar", parse_epec),
    # Macro se carga exclusivamente por el batch reconciliado del PDF de Telegram.
    ("avisos@info.naranjax.com", parse_naranja),
]


def procesar(imap) -> tuple[int, int, int]:
    desde = (_business_now() - timedelta(days=DIAS)).strftime("%d-%b-%Y")
    cargados = duplicados = errores = 0
    for remitente, parser in REGLAS:
        typ, data = imap.search(None, f'(FROM "{remitente}" SINCE {desde})')
        if typ != "OK":
            errores += 1
            log("  ! error IMAP buscando", remitente)
            continue
        nums = data[0].split()
        log(f"  {remitente}: {len(nums)} correos en la ventana")
        for num in nums:
            try:
                fetch_type, msgdata = imap.fetch(num, "(RFC822)")
                if fetch_type != "OK" or not msgdata or not msgdata[0]:
                    raise ParseError("IMAP no devolvió el correo")
                msg = email.message_from_bytes(msgdata[0][1])
                _authenticated_sender(msg, remitente)
                subj = _subj(msg)
                fecha_date = _fecha(msg)
                if DESDE_CORTE and fecha_date < DESDE_CORTE:
                    continue  # ya cubierto por el backfill
                fecha = fecha_date.isoformat()
                mid = msg.get("Message-ID", "")
                txt = cuerpo(msg)
                res = parser(subj, txt, fecha, mid)
            except ParseError as exc:
                errores += 1
                log("  ! error de parseo:", str(exc), f"mail={num.decode()}")
                continue
            except Exception as exc:
                errores += 1
                log("  ! error procesando correo:", type(exc).__name__, f"mail={num.decode()}")
                continue
            if not res:
                log(f"    · ignorado: '{subj[:50]}' ({fecha})")
                continue
            for tx in (res if isinstance(res, list) else [res]):
                if tx.get("pendiente"):
                    p = {k: v for k, v in tx.items() if k != "pendiente"}
                    result = post_pendiente(p)
                    if result.outcome == ApiOutcome.CREADO:
                        cargados += 1
                        telegram(
                            f"📄 Llegó una factura que no pude leer sola:\n"
                            f"{p['descripcion']}\n\n"
                            f"¿Cuánto es? Respondé:\n{_pending_command(result)}"
                        )
                        log("  ?", "pendiente →", p["beneficiario"], p["descripcion"])
                    elif result.outcome == ApiOutcome.DUPLICADO:
                        duplicados += 1
                    else:
                        errores += 1
                        log("  ! error pendiente:", result.outcome.value, result.detail)
                    continue
                result = post_tx(tx)
                if result.outcome == ApiOutcome.CREADO:
                    cargados += 1
                    log("  +", tx["beneficiario"], tx["moneda"], tx["monto"], tx["categoria"])
                elif result.outcome == ApiOutcome.DUPLICADO:
                    duplicados += 1
                else:
                    errores += 1
                    log("  ! error:", result.outcome.value, result.detail, tx.get("ref_externa"))
    return cargados, duplicados, errores


def _subj(msg) -> str:
    try:
        return str(make_header(decode_header(msg.get("Subject", ""))))
    except (LookupError, UnicodeError) as exc:
        raise ParseError("asunto MIME inválido") from exc


def _fecha(msg) -> date:
    try:
        parsed = email.utils.parsedate_to_datetime(msg["Date"])
        if parsed is None:
            raise ValueError("Date ausente")
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=BUSINESS_TZ)
        return parsed.astimezone(BUSINESS_TZ).date()
    except (TypeError, ValueError, OverflowError) as exc:
        raise ParseError("header Date inválido") from exc


def ciclo():
    log(f"Conectando a {IMAP_HOST} como {IMAP_USER}…")
    imap = imaplib.IMAP4_SSL(IMAP_HOST)
    imap.login(IMAP_USER, IMAP_PASS)
    imap.select("INBOX")
    c, d, e = procesar(imap)
    imap.logout()
    log(f"Listo. Cargados: {c} · Duplicados: {d} · Errores: {e}")


def main():
    while True:
        try:
            ciclo()
        except Exception as e:
            log("ERROR en el ciclo:", e)
        log(f"Durmiendo {INTERVALO_H}h…")
        time.sleep(INTERVALO_H * 3600)


if __name__ == "__main__":
    main()
