"""Parser estricto del texto producido por ``pdftotext -layout`` para Visa Macro."""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation


MESES = {
    "ene": 1, "feb": 2, "mar": 3, "abr": 4, "may": 5, "jun": 6,
    "jul": 7, "ago": 8, "set": 9, "sep": 9, "oct": 10, "nov": 11, "dic": 12,
}

NON_ITEM_KW = ("SALDO ANTERIOR", "SU PAGO", "PAGO DE TARJETA", "PAGO TARJETA")
CREDIT_KW = ("CREDITO", "CRÉDITO", "DEVOLUCION", "DEVOLUCIÓN", "AJUSTE A FAVOR")
SUSCRIPCIONES_KW = (
    "GOOGLE", "NETFLIX", "SPOTIFY", "DISNEY", "HBO", "YOUTUBE",
    "PARAMOUNT", "AMAZON PRIME", "APPLE.COM", "CHATGPT", "OPENAI",
)

AMOUNT_PATTERN = r"(?<![\d.,])(?:\d{1,3}(?:\.\d{3})+|\d+),\d{2}(?![\d.,])"
AMOUNT_RE = re.compile(AMOUNT_PATTERN)
ITEM_LINE_RE = re.compile(r"^\s*(\d{2})\.(\d{2})\.(\d{2})\s+(.+)$")
IMPUESTO_RE = re.compile(
    r"\b(?:IMPUESTOS?|IVA|IIBB|PERCEP\w*|SELLOS?|DB[.]RG|RG\s+(?:5617|4240))\b",
    re.IGNORECASE,
)
INTERES_RE = re.compile(r"\b(?:INTER[ÉE]S(?:ES)?|PUNIT\w*)\b", re.IGNORECASE)


class PdfParseError(ValueError):
    """El PDF no cumple el contrato mínimo para una carga contable segura."""


def _monto(raw: str) -> Decimal:
    try:
        value = Decimal(raw.replace(".", "").replace(",", "."))
    except InvalidOperation as exc:
        raise PdfParseError(f"monto inválido: {raw}") from exc
    if not value.is_finite() or value <= 0:
        raise PdfParseError(f"monto no positivo: {raw}")
    return value.quantize(Decimal("0.01"))


def _money_text(value: Decimal) -> str:
    return format(value.quantize(Decimal("0.01")), ".2f")


def _parse_named_date(day: str, month: str, year: str, field: str) -> date:
    month_number = MESES.get(month.casefold())
    if month_number is None:
        raise PdfParseError(f"mes desconocido en {field}: {month}")
    full_year = int(year) + (2000 if len(year) == 2 else 0)
    try:
        return date(full_year, month_number, int(day))
    except ValueError as exc:
        raise PdfParseError(f"fecha inválida en {field}") from exc


def _required_date(text: str, label: str, field: str) -> date:
    match = re.search(
        rf"{label}\s*:?[ \t]*(\d{{2}})[ \t]+([A-Za-z]{{3}})[ \t]+(\d{{2}}|\d{{4}})",
        text,
        re.IGNORECASE,
    )
    if not match:
        raise PdfParseError(f"falta {field}")
    return _parse_named_date(*match.groups(), field)


def _set_total(
    totals: dict[str, Decimal], currency: str, raw: str, control: str
) -> None:
    value = _monto(raw) if raw not in ("0,00", "0.00") else Decimal("0.00")
    previous = totals.get(currency)
    if previous is not None and previous != value:
        raise PdfParseError(f"hay dos {control} {currency} diferentes")
    totals[currency] = value


def _amounts_by_currency(line: str) -> dict[str, str]:
    amounts: dict[str, str] = {}
    ars = re.search(rf"(?:ARS|PESOS?)\s*:?[ \t]*(?:\$)?[ \t]*({AMOUNT_PATTERN})", line, re.I)
    if not ars:
        ars = re.search(rf"(?<![Uu])\$[ \t]*({AMOUNT_PATTERN})", line)
    usd = re.search(rf"(?:USD|U\$S|D[ÓO]LARES?)\s*:?[ \t]*(?:U\$S|\$)?[ \t]*({AMOUNT_PATTERN})", line, re.I)
    if ars:
        amounts["ARS"] = ars.group(1)
    if usd:
        amounts["USD"] = usd.group(1)
    return amounts


def _extract_totals(text: str) -> tuple[dict[str, Decimal], dict[str, Decimal]]:
    """Devuelve (total final, subtotal de consumos) sin confundir controles."""
    grand_totals: dict[str, Decimal] = {}
    consumption_totals: dict[str, Decimal] = {}
    for line in text.splitlines():
        if re.search(r"TOTAL\s+(?:DE\s+)?CONSUMOS", line, re.I):
            target = consumption_totals
            control = "subtotales de consumos"
        elif re.search(r"TOTAL\s+(?:DEL\s+)?RESUMEN|SALDO\s+ACTUAL", line, re.I):
            target = grand_totals
            control = "totales finales"
        else:
            continue
        for currency, raw in _amounts_by_currency(line).items():
            _set_total(target, currency, raw, control)

    # Algunas variantes imprimen los saldos finales fuera de una línea TOTAL.
    pesos = re.search(rf"SALDO\s+EN\s+PESOS\s*:?[ \t]*\$?[ \t]*({AMOUNT_PATTERN})", text, re.I)
    dolares = re.search(
        rf"SALDO\s+EN\s+D[ÓO]LARES\s*:?[ \t]*(?:U\$S|USD|\$)?[ \t]*({AMOUNT_PATTERN})",
        text,
        re.I,
    )
    if pesos:
        _set_total(grand_totals, "ARS", pesos.group(1), "totales finales")
    if dolares:
        _set_total(grand_totals, "USD", dolares.group(1), "totales finales")
    if not grand_totals:
        raise PdfParseError("faltan totales finales de control con moneda explícita")
    return grand_totals, consumption_totals


def _limpiar_comercio(nombre: str) -> str:
    value = nombre.strip()
    value = re.sub(r"\s*\d+(?:[.,]\d+)?\s*%.*$", "", value)
    value = re.sub(r"\s+\d{6,}\s*$", "", value)
    value = re.sub(r"^MERPAGO\*?\s*", "", value, flags=re.I)
    value = re.sub(r"[\s(\$]+$", "", value)
    return value.strip() or "(sin detalle)"


def _categoria(comercio: str, tipo: str) -> str:
    if tipo == "impuesto":
        return "impuestos"
    if tipo == "interes":
        return "intereses"
    upper = comercio.upper()
    if "YPF" in upper:
        return "transporte"
    if "CABLESAT" in upper:
        return "servicios"
    if any(keyword in upper for keyword in SUSCRIPCIONES_KW):
        return "suscripciones"
    if "SUPER" in upper or "BECERRA" in upper:
        return "supermercado"
    return "varios"


def _commerce(rest: str) -> str:
    body = re.sub(r"^\d{4,}\s+", "", rest)
    body = re.split(r"\s{2,}|(?=\bUSD\b)|(?=\bU\$S\b)|(?=\bCuota\b)|(?=\s\$)", body)[0]
    return _limpiar_comercio(body)


def parse_macro_pdf(texto: str, tarjeta: str = "Visa Macro") -> dict:
    upper = texto.upper()
    if "BANCO MACRO" not in upper or "VISA" not in upper:
        raise PdfParseError("el documento no se identifica como Visa Banco Macro")

    cierre = _required_date(texto, r"CIERRE\s+ACTUAL", "cierre")
    vencimiento = _required_date(texto, r"VENCIMIENTO(?:\s+ACTUAL)?", "vencimiento")
    if cierre > vencimiento:
        raise PdfParseError("el cierre es posterior al vencimiento")
    declared_totals, declared_consumptions = _extract_totals(texto)

    items = []
    calculated = {"ARS": Decimal("0.00"), "USD": Decimal("0.00")}
    calculated_consumptions = {"ARS": Decimal("0.00"), "USD": Decimal("0.00")}
    for line in texto.splitlines():
        match = ITEM_LINE_RE.match(line)
        if not match:
            continue
        day, month, year, rest = match.groups()
        line_upper = rest.upper()
        if any(keyword in line_upper for keyword in NON_ITEM_KW):
            continue
        try:
            purchase_date = date(2000 + int(year), int(month), int(day))
        except ValueError as exc:
            raise PdfParseError(f"fecha de compra inválida: {day}.{month}.{year}") from exc
        if purchase_date > cierre:
            raise PdfParseError("hay una compra posterior al cierre")

        amounts = [found.group(0) for found in AMOUNT_RE.finditer(rest)]
        if not amounts:
            raise PdfParseError(f"línea fechada sin monto soportado: {day}.{month}.{year}")
        if any(keyword in line_upper for keyword in CREDIT_KW):
            raise PdfParseError("el resumen contiene un crédito no soportado")
        last_amount = amounts[-1]
        if re.search(rf"-\s*{re.escape(last_amount)}|{re.escape(last_amount)}\s*-", rest):
            raise PdfParseError("el resumen contiene un importe negativo no soportado")

        if IMPUESTO_RE.search(rest):
            item_type = "impuesto"
        elif INTERES_RE.search(rest):
            item_type = "interes"
        else:
            item_type = "consumo"
            if len(amounts) != 1:
                raise PdfParseError("un consumo contiene más de un monto y es ambiguo")

        has_usd = bool(re.search(r"\bUSD\b|U\$S", rest, re.I))
        has_ars = bool(re.search(r"\bARS\b", rest, re.I))
        if has_usd and has_ars:
            raise PdfParseError("una línea declara dos monedas")
        currency = "USD" if has_usd else "ARS"
        value = _monto(last_amount)
        calculated[currency] += value
        if item_type == "consumo":
            calculated_consumptions[currency] += value
        comercio = _commerce(rest)
        # Conserva el payload legacy para que re-subir un resumen ya cargado sea idempotente.
        description = f"{tarjeta} · compra {day}/{month}"
        installment = re.search(r"Cuota\s+(\d{1,2}/\d{1,2})", rest, re.I)
        if installment:
            description += f" · cuota {installment.group(1)}"
        items.append({
            "tipo": "gasto",
            "clase": "variable",
            "monto": _money_text(value),
            "moneda": currency,
            "cuenta": "tarjeta_credito",
            "categoria": _categoria(comercio, item_type),
            "beneficiario": comercio,
            "descripcion": description,
            "fecha": vencimiento.isoformat(),
            "cierre": cierre.isoformat(),
            "origen": "tarjeta",
            "ref_externa": f"macro:{vencimiento:%Y-%m}:{len(items):02d}",
        })

    if not items:
        raise PdfParseError("el resumen no contiene consumos")
    for currency in ("ARS", "USD"):
        declared = declared_totals.get(currency)
        actual = calculated[currency].quantize(Decimal("0.01"))
        if declared is None:
            if actual != Decimal("0.00"):
                raise PdfParseError(f"falta el total declarado {currency}")
            declared = Decimal("0.00")
        if actual != declared:
            raise PdfParseError(
                f"no reconcilia {currency}: líneas {_money_text(actual)} != total {_money_text(declared)}"
            )
        if declared_consumptions:
            declared_consumption = declared_consumptions.get(currency)
            actual_consumption = calculated_consumptions[currency].quantize(Decimal("0.01"))
            if declared_consumption is None:
                if actual_consumption != Decimal("0.00"):
                    raise PdfParseError(f"falta el subtotal de consumos {currency}")
            elif actual_consumption != declared_consumption:
                raise PdfParseError(
                    f"no reconcilia subtotal de consumos {currency}: líneas "
                    f"{_money_text(actual_consumption)} != subtotal "
                    f"{_money_text(declared_consumption)}"
                )

    return {
        "tarjeta": tarjeta,
        "resumen_mes": vencimiento.strftime("%Y-%m"),
        "fecha_vto": vencimiento.isoformat(),
        "cierre": cierre.isoformat(),
        "totales": {currency: _money_text(calculated[currency]) for currency in ("ARS", "USD")},
        "items": items,
    }
