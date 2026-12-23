import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import extract as ex  # noqa: E402
import run  # noqa: E402

POS = {"PO-1": {"supplier": "Acme Trading", "approved_amount": 1120.0}}


@pytest.mark.parametrize("text,expected", [("2026-11-28", date(2026, 11, 28)), ("28/11/2026", date(2026, 11, 28)),
                                           ("November 28, 2026", date(2026, 11, 28)), ("28 Nov 2026", date(2026, 11, 28)), ("someday", None)])
def test_date_formats(text, expected):
    assert ex.parse_date(text) == expected


@pytest.mark.parametrize("label", ["Invoice No.", "Invoice #", "Bill No.", "Invoice Number"])
def test_invoice_number_label_variants(label):
    inv = ex.Invoice(file="x")
    ex.extract_text_fields(f"Acme Trading\n{label} AC-123\nDate: 2026-11-28\nSubtotal: PHP 1,000.00\nVAT (12%): PHP 120.00\nTotal Amount Due: PHP 1,120.00", inv)
    assert inv.invoice_no == "AC-123" and inv.supplier == "Acme Trading"


def test_total_is_not_confused_with_subtotal():
    inv = ex.Invoice(file="x")
    ex.extract_text_fields("Acme\nSubtotal: PHP 1,000.00\nVAT (12%): PHP 120.00\nTotal Amount Due: PHP 1,120.00", inv)
    assert (inv.subtotal, inv.vat, inv.total) == (1000.0, 120.0, 1120.0)


def make(**kw):
    base = dict(file="x.pdf", supplier="Acme Trading", invoice_no="AC-1", invoice_date=date(2026, 11, 1), due_date=date(2026, 12, 1),
                po_number="PO-1", subtotal=1000.0, vat=120.0, total=1120.0, lines=[ex.LineItem("Widget", 10, 100.0, 1000.0)])
    base.update(kw)
    return ex.Invoice(**base)


def test_clean_invoice_passes():
    inv = make()
    ex.validate(inv, POS)
    assert inv.issues == [] and inv.status == "Ready to post"


@pytest.mark.parametrize("change,needle", [
    (dict(vat=100.0, total=1100.0), "not 12%"),
    (dict(total=1500.0), "not subtotal plus VAT"),
    (dict(lines=[ex.LineItem("Widget", 10, 100.0, 900.0)]), "is not 900.00"),
    (dict(po_number="PO-404"), "not on file"),
    (dict(supplier="Other Co."), "belongs to"),
    (dict(due_date=date(2026, 10, 1)), "before invoice date"),
    (dict(invoice_no=""), "Missing invoice no"),
    (dict(subtotal=2000.0, vat=240.0, total=2240.0, lines=[ex.LineItem("Widget", 20, 100.0, 2000.0)]), "over the PO"),
])
def test_validation_rules(change, needle):
    inv = make(**change)
    ex.validate(inv, POS)
    assert any(needle in i for i in inv.issues), inv.issues


def test_supplier_name_in_capitals_still_matches_po():
    inv = make(supplier="ACME TRADING")
    ex.validate(inv, POS)
    assert inv.issues == [] and inv.supplier == "Acme Trading"


def test_duplicates_flag_second_copy_only():
    a, b, c = make(file="a.pdf"), make(file="b.pdf"), make(file="c.pdf", invoice_no="AC-2")
    ex.flag_duplicates([a, b, c])
    assert a.issues == [] and "Duplicate of a.pdf" in b.issues[0] and c.issues == []


def test_reads_a_real_pdf():
    inv = ex.extract(ROOT / "data" / "invoices" / "invoice_02.pdf")
    assert inv.supplier == "Northpoint Networks Inc." and inv.invoice_no == "NO-24007"
    assert inv.invoice_date == date(2026, 11, 28) and len(inv.lines) == 3
    assert sum(l.amount for l in inv.lines) == inv.subtotal == 23100.0


def test_batch_flags_exactly_the_planted_problems(tmp_path):
    invoices = run.main(ROOT / "data" / "invoices", ROOT / "data" / "purchase_orders.csv", tmp_path)
    flagged = sorted(i.file for i in invoices if i.issues)
    assert flagged == ["invoice_07.pdf", "invoice_10.pdf", "invoice_14.pdf", "invoice_18.pdf", "invoice_22_resent.pdf"]
    assert all(i.lines for i in invoices)
    assert (tmp_path / "invoices.xlsx").exists()


def test_corrupt_pdf_does_not_stop_the_batch(tmp_path):
    d = tmp_path / "in"
    d.mkdir()
    (d / "broken.pdf").write_bytes(b"not a pdf")
    (d / "good.pdf").write_bytes((ROOT / "data" / "invoices" / "invoice_02.pdf").read_bytes())
    invoices = run.main(d, ROOT / "data" / "purchase_orders.csv", tmp_path / "out")
    status = {i.file: i.issues for i in invoices}
    assert status["broken.pdf"][0].startswith("Could not open PDF") and status["good.pdf"] == []
