from email.message import EmailMessage

import pytest
import requests

import mailbot


UALA_TEXT = """Transferencia enviada
Monto: $ 5.000,25
Destinatario: Persona Ejemplo
CBU 0000000000000000000000
"""
UALA_OPERATION_TEXT = UALA_TEXT + "Id. Op.: ABCDEF1234567890ABCDEF\n"


def test_uala_uses_message_id_not_rounded_amount_for_identity():
    first = mailbot.parse_uala("Transferencia", UALA_TEXT, "2026-07-21", "<one@example>")
    repeated = mailbot.parse_uala("Transferencia", UALA_TEXT, "2026-07-21", "<one@example>")
    second = mailbot.parse_uala("Transferencia", UALA_TEXT, "2026-07-21", "<two@example>")

    assert first["ref_externa"] == repeated["ref_externa"]
    assert first["ref_externa"].startswith("uala:mid:")
    assert first["ref_externa"] != second["ref_externa"]
    assert first["monto"] == "5000.25"


def test_uala_uses_operation_id_after_identity_cutover():
    first = mailbot.parse_uala(
        "Transferencia", UALA_OPERATION_TEXT, "2026-07-23", "<one@example>"
    )
    repeated_from_another_message = mailbot.parse_uala(
        "Transferencia", UALA_OPERATION_TEXT, "2026-07-23", "<two@example>"
    )

    assert first["ref_externa"] == "uala:op:abcdef1234567890abcdef"
    assert first["ref_externa"] == repeated_from_another_message["ref_externa"]


def test_uala_requires_operation_id_after_identity_cutover():
    with pytest.raises(mailbot.ParseError, match="sin Id. Op"):
        mailbot.parse_uala("Transferencia", UALA_TEXT, "2026-07-23", "<x@example>")


def test_uala_recognized_but_malformed_is_an_error():
    with pytest.raises(mailbot.ParseError):
        mailbot.parse_uala("Transferencia", "transferencia sin campos", "2026-07-21", "<x@example>")


def test_ecogas_does_not_fallback_to_mail_date_without_due_date():
    text = "Total a pagar: $ 41.760,36 cuenta: 12345678"
    with pytest.raises(mailbot.ParseError, match="sin vencimiento"):
        mailbot.parse_ecogas("Factura", text, "2026-07-21", "<gas@example>")


def test_ecogas_template_change_is_reported_instead_of_ignored():
    with pytest.raises(mailbot.ParseError, match="reconocido"):
        mailbot.parse_ecogas(
            "Tu factura ECOGAS", "Nueva plantilla sin campos", "2026-07-21", "<gas@example>"
        )


def test_naranja_uses_real_due_date_for_pending_and_reference():
    result = mailbot.parse_naranja(
        "Tu resumen Naranja X Vto. 03/Ago/26", "", "2026-07-21", "<nx@example>"
    )
    assert result["fecha"] == "2026-08-03"
    assert result["ref_externa"] == "naranja-pend:2026-08-03"


def test_epec_rejects_partial_multi_invoice_parse():
    text = (
        "Titular : Uno Descargar Documento Vencimiento Saldo 123 03/08/26 $ 10.000,00 "
        "Titular : Dos Descargar Documento Vencimiento Saldo fila rota"
    )
    with pytest.raises(mailbot.ParseError, match="parcialmente"):
        mailbot.parse_epec("Facturas", text, "2026-07-21", "<epec@example>")


def test_epec_template_change_is_reported_instead_of_ignored():
    with pytest.raises(mailbot.ParseError, match="reconocido"):
        mailbot.parse_epec(
            "Tus facturas EPEC", "Nuevo formato sin filas", "2026-07-21", "<epec@example>"
        )


def test_mail_header_date_is_normalized_to_buenos_aires():
    msg = EmailMessage()
    msg["Date"] = "Tue, 21 Jul 2026 01:00:00 +0000"
    assert mailbot._fecha(msg).isoformat() == "2026-07-20"


def test_naive_mail_header_has_explicit_buenos_aires_semantics():
    msg = EmailMessage()
    msg["Date"] = "Tue, 21 Jul 2026 01:00:00"
    assert mailbot._fecha(msg).isoformat() == "2026-07-21"


def _authenticated_message(sender: str, authentication_results: list[str]) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = sender
    for result in authentication_results:
        msg["Authentication-Results"] = result
    return msg


def _transfer_message(authentication_results: list[str]) -> bytes:
    msg = _authenticated_message("no-reply@uala.com.ar", authentication_results)
    msg["Date"] = "Tue, 21 Jul 2026 12:00:00 -0300"
    msg["Subject"] = "Transferencia enviada"
    msg["Message-ID"] = "<authenticated@example>"
    msg.set_content(UALA_TEXT)
    return msg.as_bytes()


class _FakeImap:
    def __init__(self, message: bytes):
        self.message = message

    def search(self, *_args):
        return "OK", [b"1"]

    def fetch(self, *_args):
        return "OK", [(b"1 (RFC822)", self.message)]


def test_sender_requires_exact_from_and_gmail_aligned_dmarc():
    msg = _authenticated_message(
        "Ualá <no-reply@uala.com.ar>",
        [
            "mx.google.com; dkim=pass header.i=@uala.com.ar; "
            "spf=pass smtp.mailfrom=amazonses.com; "
            "dmarc=pass header.from=uala.com.ar"
        ],
    )

    mailbot._authenticated_sender(msg, "no-reply@uala.com.ar")


@pytest.mark.parametrize(
    ("sender", "results", "error"),
    [
        (
            "otro@uala.com.ar",
            ["mx.google.com; dmarc=pass header.from=uala.com.ar"],
            "remitente inesperado",
        ),
        (
            "no-reply@uala.com.ar",
            ["attacker.example; dmarc=pass header.from=uala.com.ar"],
            "no fue emitido por Gmail",
        ),
        (
            "no-reply@uala.com.ar",
            ["mx.google.com; dmarc=pass header.from=otro.example"],
            "DMARC no pasó",
        ),
        (
            "no-reply@uala.com.ar",
            ["mx.google.com; dkim=pass header.i=@uala.com.ar"],
            "DMARC no pasó",
        ),
    ],
)
def test_sender_authentication_fails_closed(sender, results, error):
    with pytest.raises(mailbot.ParseError, match=error):
        mailbot._authenticated_sender(_authenticated_message(sender, results), "no-reply@uala.com.ar")


def test_later_forged_authentication_result_cannot_override_first_header():
    msg = _authenticated_message(
        "no-reply@uala.com.ar",
        [
            "untrusted.example; dmarc=fail header.from=uala.com.ar",
            "mx.google.com; dmarc=pass header.from=uala.com.ar",
        ],
    )

    with pytest.raises(mailbot.ParseError, match="no fue emitido por Gmail"):
        mailbot._authenticated_sender(msg, "no-reply@uala.com.ar")


def test_mail_rules_use_the_observed_exact_sender_addresses():
    assert [sender for sender, _ in mailbot.REGLAS] == [
        "no-reply@uala.com.ar",
        "avisos@avisos.ecogas.com.ar",
        "avisos@oficinaepec.com.ar",
        "avisos@info.naranjax.com",
    ]


def test_processor_rejects_unauthenticated_mail_before_posting(monkeypatch):
    posted = []
    monkeypatch.setattr(mailbot, "REGLAS", [("no-reply@uala.com.ar", mailbot.parse_uala)])
    monkeypatch.setattr(mailbot, "post_tx", lambda tx: posted.append(tx))
    message = _transfer_message(["mx.google.com; dmarc=fail header.from=uala.com.ar"])

    assert mailbot.procesar(_FakeImap(message)) == (0, 0, 1)
    assert posted == []


def test_processor_posts_authenticated_mail(monkeypatch):
    posted = []
    monkeypatch.setattr(mailbot, "REGLAS", [("no-reply@uala.com.ar", mailbot.parse_uala)])
    monkeypatch.setattr(
        mailbot,
        "post_tx",
        lambda tx: posted.append(tx) or mailbot.ApiResult(mailbot.ApiOutcome.CREADO),
    )
    message = _transfer_message(["mx.google.com; dmarc=pass header.from=uala.com.ar"])

    assert mailbot.procesar(_FakeImap(message)) == (1, 0, 0)
    assert len(posted) == 1


@pytest.mark.parametrize("raw", ["$ 19.99", "$ 1,234.56", "$ 1.234,567"])
def test_money_parser_rejects_unsupported_format_instead_of_taking_a_prefix(raw):
    assert mailbot.monto(raw) is None


def test_uala_malformed_money_is_fail_closed():
    text = UALA_TEXT.replace("5.000,25", "1,234.56")
    with pytest.raises(mailbot.ParseError, match="sin monto"):
        mailbot.parse_uala("Transferencia", text, "2026-07-21", "<bad@example>")


def test_pending_notification_always_contains_stable_selector():
    response = requests.Response()
    response.status_code = 200
    response._content = (
        b'{"status":"creado","id":"abcdef12-0000-0000-0000-000000000000"}'
    )

    result = mailbot._response_result(response)

    assert mailbot._pending_command(result) == "/factura abcdef12 <monto>"
def test_mailbot_cutover_is_immutable() -> None:
    assert mailbot._parse_mailbot_cutover("2026-07-21").isoformat() == "2026-07-21"
    with pytest.raises(RuntimeError, match="corte inmutable"):
        mailbot._parse_mailbot_cutover("2026-07-20")
    with pytest.raises(RuntimeError, match="YYYY-MM-DD"):
        mailbot._parse_mailbot_cutover("21/07/2026")
