"""Pull header fields and line items out of supplier invoice PDFs, then validate them.

Works across different layouts by looking for label variants (Invoice No., Invoice #,
Bill No., ...) and several date formats, and by rebuilding table rows from word
positions on the page instead of relying on one supplier's template.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

import pymupdf

VAT_RATE = 0.12
TOLERANCE = 1.00  # pesos; allows for rounding on the supplier's side

LABELS = {
    "invoice_no": r"(?:Invoice\s*(?:No\.?|Number|#)|Bill\s*No\.?)\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-/]+)",
    "invoice_date": r"(?<!Due )Date:\s*([^\n]+)",
    "due_date": r"Due\s*Date:\s*([^\n]+)",
    "po_number": r"P\.?O\.?\s*(?:No\.?|Number|#)\s*[:\-]?\s*([A-Z0-9\-]+)",
    "tin": r"TIN\s*[:\-]?\s*(\d{3}-\d{3}-\d{3}-\d{3})",
    "subtotal": r"Subtotal\s*:?\s*(?:PHP|₱)?\s*([\d,]+\.\d{2})",
    "vat": r"VAT[^:\n]*:\s*(?:PHP|₱)?\s*([\d,]+\.\d{2})",
    "total": r"(?<![A-Za-z])Total(?:\s*Amount)?(?:\s*Due)?\s*:?\s*(?:PHP|₱)?\s*([\d,]+\.\d{2})",
}
DATE_FORMATS = ["%Y-%m-%d", "%d/%m/%Y", "%B %d, %Y", "%b %d, %Y", "%d %b %Y", "%d %B %Y", "%m/%d/%Y"]
LINE_RE = re.compile(r"^(?P<desc>.+?)\s+(?P<qty>\d+(?:\.\d+)?)\s+(?P<price>[\d,]+\.\d{2})\s+(?P<amount>[\d,]+\.\d{2})$")


@dataclass
class LineItem:
    description: str
    qty: float
    unit_price: float
    amount: float


@dataclass
class Invoice:
    file: str
    supplier: str = ""
    tin: str = ""
    invoice_no: str = ""
    invoice_date: date | None = None
    due_date: date | None = None
    po_number: str = ""
    subtotal: float | None = None
    vat: float | None = None
    total: float | None = None
    lines: list[LineItem] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)

    @property
    def status(self) -> str:
        return "Needs review" if self.issues else "Ready to post"


def parse_date(text: str) -> date | None:
    text = text.strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def to_num(s: str) -> float:
    return float(s.replace(",", ""))


def rows_from_words(page) -> list[str]:
    """Rebuild visual rows: group words whose vertical centres are within 3 points, then sort by x."""
    words = page.get_text("words")
    rows: list[list] = []
    for w in sorted(words, key=lambda w: ((w[1] + w[3]) / 2, w[0])):
        mid = (w[1] + w[3]) / 2
        if rows and abs(rows[-1][0] - mid) <= 3:
            rows[-1][1].append(w)
        else:
            rows.append([mid, [w]])
    return [" ".join(x[4] for x in sorted(r[1], key=lambda w: w[0])) for r in rows]


def extract_text_fields(text: str, inv: Invoice) -> None:
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    inv.supplier = lines[0] if lines else ""
    for key, pattern in LABELS.items():
        m = re.search(pattern, text, flags=re.IGNORECASE)
        if not m:
            continue
        val = m.group(1).strip()
        if key in ("invoice_date", "due_date"):
            setattr(inv, key, parse_date(val))
            if getattr(inv, key) is None:
                inv.issues.append(f"Could not read {key.replace('_', ' ')} '{val}'")
        elif key in ("subtotal", "vat", "total"):
            setattr(inv, key, to_num(val))
        else:
            setattr(inv, key, val)


def extract(pdf: Path) -> Invoice:
    inv = Invoice(file=pdf.name)
    doc = pymupdf.open(pdf)
    text = "\n".join(p.get_text() for p in doc)
    extract_text_fields(text, inv)
    for page in doc:
        for row in rows_from_words(page):
            m = LINE_RE.match(row)
            if m and not row.lower().startswith(("subtotal", "vat", "total")):
                inv.lines.append(LineItem(m["desc"], to_num(m["qty"]), to_num(m["price"]), to_num(m["amount"])))
    doc.close()
    return inv


def validate(inv: Invoice, pos: dict[str, dict]) -> None:
    for f in ("invoice_no", "invoice_date", "po_number", "total"):
        if not getattr(inv, f):
            inv.issues.append(f"Missing {f.replace('_', ' ')}")
    if not inv.lines:
        inv.issues.append("No line items found")
    for li in inv.lines:
        if abs(li.qty * li.unit_price - li.amount) > TOLERANCE:
            inv.issues.append(f"Line '{li.description}': {li.qty:g} x {li.unit_price:,.2f} is not {li.amount:,.2f}")
    if inv.subtotal is not None and inv.lines and abs(sum(l.amount for l in inv.lines) - inv.subtotal) > TOLERANCE:
        inv.issues.append(f"Lines add up to {sum(l.amount for l in inv.lines):,.2f}, subtotal says {inv.subtotal:,.2f}")
    if inv.subtotal is not None and inv.vat is not None and abs(inv.subtotal * VAT_RATE - inv.vat) > TOLERANCE:
        inv.issues.append(f"VAT {inv.vat:,.2f} is not 12% of {inv.subtotal:,.2f} ({inv.subtotal * VAT_RATE:,.2f})")
    if None not in (inv.subtotal, inv.vat, inv.total) and abs(inv.subtotal + inv.vat - inv.total) > TOLERANCE:
        inv.issues.append(f"Total {inv.total:,.2f} is not subtotal plus VAT ({inv.subtotal + inv.vat:,.2f})")
    if inv.invoice_date and inv.due_date and inv.due_date < inv.invoice_date:
        inv.issues.append("Due date is before invoice date")
    if inv.po_number:
        po = pos.get(inv.po_number)
        if po is None:
            inv.issues.append(f"PO {inv.po_number} is not on file")
        else:
            if po["supplier"].casefold() == inv.supplier.casefold():
                inv.supplier = po["supplier"]  # some layouts print the name in capitals
            else:
                inv.issues.append(f"PO {inv.po_number} belongs to {po['supplier']}")
            if inv.total is not None and inv.total > po["approved_amount"] + TOLERANCE:
                inv.issues.append(f"Total {inv.total:,.2f} is over the PO's approved {po['approved_amount']:,.2f}")


def flag_duplicates(invoices: list[Invoice]) -> None:
    seen: dict[tuple, str] = {}
    for inv in invoices:
        key = (inv.supplier, inv.invoice_no)
        if inv.invoice_no and key in seen:
            inv.issues.append(f"Duplicate of {seen[key]} (same supplier and invoice number)")
        else:
            seen[key] = inv.file
