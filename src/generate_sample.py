"""Make 30 made-up supplier invoice PDFs in 4 different layouts, plus a PO list.

Needs WeasyPrint (HTML to PDF) and PyMuPDF (to clean PDF metadata).
Some invoices carry planted problems so the validator has something to catch.
"""
from __future__ import annotations

import csv
import random
import tempfile
from datetime import date, timedelta
from pathlib import Path

import pymupdf
import weasyprint

ROOT = Path(__file__).resolve().parent.parent
SUPPLIERS = [
    {"name": "Bayside Office Supply Co.", "tin": "123-456-789-000", "style": "classic", "no_label": "Invoice No.", "date_fmt": "%B %d, %Y",
     "items": [("A4 bond paper, ream", 245.0), ("Ballpen, box of 12", 96.0), ("Toner cartridge 85A", 1850.0), ("Stapler, heavy duty", 420.0)]},
    {"name": "Northpoint Networks Inc.", "tin": "234-567-891-000", "style": "modern", "no_label": "Invoice #", "date_fmt": "%Y-%m-%d",
     "items": [("Cat6 cable, 305m box", 7400.0), ("RJ45 connectors, pack of 100", 650.0), ("8-port PoE switch", 5200.0), ("Patch panel 24-port", 2300.0)]},
    {"name": "Silverline Security Systems", "tin": "345-678-912-000", "style": "boxed", "no_label": "Bill No.", "date_fmt": "%d/%m/%Y",
     "items": [("4MP dome camera", 3900.0), ("8TB surveillance HDD", 9800.0), ("Installation labor, per camera", 1200.0), ("16-channel NVR", 14500.0)]},
    {"name": "Greenleaf Facilities Services", "tin": "456-789-123-000", "style": "plain", "no_label": "Invoice Number", "date_fmt": "%d %b %Y",
     "items": [("Aircon cleaning, per unit", 1500.0), ("Janitorial service, monthly", 18000.0), ("Pest control treatment", 3500.0)]},
]
CSS = {
    "classic": "body{font-family:DejaVu Serif;font-size:11pt} h1{font-size:20pt;color:#1f3a5f} table{width:100%;border-collapse:collapse} th,td{border-bottom:1px solid #999;padding:5px;text-align:left} .r{text-align:right}",
    "modern": "body{font-family:Inter,Arial;font-size:10.5pt;color:#222} h1{font-size:24pt;color:#0f766e;margin:0} .bar{background:#0f766e;height:6px;margin:8px 0 18px} table{width:100%;border-collapse:collapse} th{background:#e6f4f2;padding:6px;text-align:left} td{padding:6px} .r{text-align:right}",
    "boxed": "body{font-family:DejaVu Sans;font-size:10pt} .box{border:2px solid #333;padding:14px} h1{font-size:18pt;text-transform:uppercase} table{width:100%;border-collapse:collapse;margin-top:10px} th,td{border:1px solid #333;padding:5px} .r{text-align:right}",
    "plain": "body{font-family:FreeSans;font-size:11pt} h1{font-size:16pt} table{width:100%} td,th{padding:4px;text-align:left} .r{text-align:right}",
}


def money(x: float) -> str:
    return f"{x:,.2f}"


def render(sup: dict, inv_no: str, inv_date: date, terms: int, po: str, lines: list[tuple], vat_override: float | None = None, total_override: float | None = None) -> str:
    subtotal = round(sum(q * p for _, q, p in lines), 2)
    vat = round(subtotal * 0.12, 2) if vat_override is None else vat_override
    total = round(subtotal + vat, 2) if total_override is None else total_override
    rows = "".join(f"<tr><td>{d}</td><td class='r'>{q}</td><td class='r'>{money(p)}</td><td class='r'>{money(q * p)}</td></tr>" for d, q, p in lines)
    due = inv_date + timedelta(days=terms)
    body = f"""<h1>{sup['name']}</h1>{'<div class="bar"></div>' if sup['style'] == 'modern' else ''}
<p>TIN: {sup['tin']}<br>Unit 5, Sample Business Park, Metro Manila</p>
<p><b>{sup['no_label']}</b> {inv_no}<br><b>Date:</b> {inv_date.strftime(sup['date_fmt'])}<br><b>Due Date:</b> {due.strftime(sup['date_fmt'])}<br><b>PO Number:</b> {po}</p>
<p><b>Bill To:</b> Sample Client Corp., Pasig City</p>
<table><thead><tr><th>Description</th><th class='r'>Qty</th><th class='r'>Unit Price</th><th class='r'>Amount</th></tr></thead><tbody>{rows}</tbody></table>
<p class='r'>Subtotal: PHP {money(subtotal)}<br>VAT (12%): PHP {money(vat)}<br><b>Total Amount Due: PHP {money(total)}</b></p>
<p style='font-size:9pt;color:#666'>Sample invoice for a portfolio demo. Not a real document.</p>"""
    if sup["style"] == "boxed":
        body = f"<div class='box'>{body}</div>"
    return f"<html><head><meta charset='utf-8'><style>@page{{size:A4;margin:18mm}} {CSS[sup['style']]}</style></head><body>{body}</body></html>"


def write_pdf(html: str, path: Path) -> None:
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d) / "t.pdf"
        weasyprint.HTML(string=html).write_pdf(tmp)
        doc = pymupdf.open(tmp)
        doc.set_metadata({"author": "Rickris Mariano", "creator": "", "producer": "", "creationDate": "", "modDate": "", "title": path.stem})
        doc.save(path, garbage=4, deflate=True, no_new_id=True)


def main(seed: int = 5) -> None:
    rng = random.Random(seed)
    inv_dir = ROOT / "data" / "invoices"
    inv_dir.mkdir(parents=True, exist_ok=True)
    for old in inv_dir.glob("*.pdf"):
        old.unlink()
    pos = []
    made = 0
    for n in range(30):
        sup = SUPPLIERS[n % 4]
        po = f"PO-2026-{1100 + n:04d}"
        lines = [(d, rng.randint(1, 12), p) for d, p in rng.sample(sup["items"], rng.randint(2, len(sup["items"])))]
        subtotal = round(sum(q * p for _, q, p in lines), 2)
        po_amount = round(subtotal * 1.12 * rng.choice([1.0, 1.0, 1.05, 1.2]), 2)
        pos.append({"po_number": po, "supplier": sup["name"], "approved_amount": po_amount})
        inv_no = f"{sup['name'][:2].upper()}-{24000 + n * 7}"
        inv_date = date(2026, 11, 2) + timedelta(days=rng.randint(0, 40))
        kwargs = {}
        if n == 6:
            kwargs["total_override"] = round(subtotal * 1.12 + 500, 2)  # total does not add up
        if n == 9:
            kwargs["vat_override"] = round(subtotal * 0.10, 2)  # wrong VAT
        if n == 13:
            po = "PO-2026-9999"  # PO not on file
        if n == 17:
            pos[-1]["approved_amount"] = round(subtotal * 0.8, 2)  # bills more than the PO allows
        write_pdf(render(sup, inv_no, inv_date, rng.choice([15, 30, 45]), po, lines, **kwargs), inv_dir / f"invoice_{n + 1:02d}.pdf")
        made += 1
        if n == 21:  # same invoice sent twice
            write_pdf(render(sup, inv_no, inv_date, 30, po, lines), inv_dir / f"invoice_{n + 1:02d}_resent.pdf")
            made += 1
    with open(ROOT / "data" / "purchase_orders.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["po_number", "supplier", "approved_amount"])
        w.writeheader()
        w.writerows(pos)
    print(f"wrote {made} invoices and {len(pos)} POs")


if __name__ == "__main__":
    main()
