from pathlib import Path

import pytest

from pdfmacro import PdfParseError, parse_macro_pdf


FIXTURE = Path(__file__).parent / "fixtures" / "macro_ok.txt"


def fixture_text() -> str:
    return FIXTURE.read_text(encoding="utf-8")


def test_pdf_reconciles_each_currency_exactly():
    result = parse_macro_pdf(fixture_text())

    assert result["fecha_vto"] == "2026-07-06"
    assert result["cierre"] == "2026-06-25"
    assert result["totales"] == {"ARS": "175.50", "USD": "10.00"}
    assert len(result["items"]) == 4
    assert [item["ref_externa"] for item in result["items"]] == [
        "macro:2026-07:00", "macro:2026-07:01", "macro:2026-07:02", "macro:2026-07:03"
    ]
    assert result["items"][1]["categoria"] == "impuestos"
    assert result["items"][2]["categoria"] == "intereses"
    assert result["items"][3]["moneda"] == "USD"


def test_pdf_rejects_one_cent_mismatch_before_any_upload():
    text = fixture_text().replace("ARS $ 175,50", "ARS $ 175,51")
    with pytest.raises(PdfParseError, match="no reconcilia ARS"):
        parse_macro_pdf(text)


@pytest.mark.parametrize("missing", ["BANCO MACRO", "VISA", "CIERRE ACTUAL", "VENCIMIENTO ACTUAL"])
def test_pdf_requires_identity_and_dates(missing):
    with pytest.raises(PdfParseError):
        parse_macro_pdf(fixture_text().replace(missing, "OMITIDO"))


def test_pdf_accepts_well_delimited_ungrouped_four_digit_amount():
    text = fixture_text().replace("ARS $ 175,50", "ARS $ 1.310,06")
    text = text.replace("ARS $ 100,00", "ARS $ 1234,56")
    text = text.replace("FARMACIA CENTRAL                         100,00", "FARMACIA CENTRAL                        1234,56")
    result = parse_macro_pdf(text)
    assert result["items"][0]["monto"] == "1234.56"


def test_pdf_rejects_credit_instead_of_turning_it_into_expense():
    text = fixture_text().replace("FARMACIA CENTRAL", "CREDITO FARMACIA")
    with pytest.raises(PdfParseError, match="crédito"):
        parse_macro_pdf(text)


def test_pdf_does_not_confuse_consumption_subtotal_with_final_total():
    result = parse_macro_pdf(fixture_text())
    assert result["totales"]["ARS"] == "175.50"


def test_iva_requires_a_token_boundary_and_does_not_match_privada():
    text = fixture_text().replace("FARMACIA CENTRAL", "CLINICA PRIVADA CENTRAL")
    result = parse_macro_pdf(text)
    assert result["items"][0]["categoria"] != "impuestos"


def test_pdf_rejects_wrong_consumption_subtotal():
    text = fixture_text().replace("ARS $ 100,00 USD", "ARS $ 100,01 USD")
    with pytest.raises(PdfParseError, match="subtotal de consumos ARS"):
        parse_macro_pdf(text)


def test_pdf_rejects_amount_prefix_inside_malformed_token():
    text = fixture_text().replace("100,00", "100,00.99")
    with pytest.raises(PdfParseError):
        parse_macro_pdf(text)
