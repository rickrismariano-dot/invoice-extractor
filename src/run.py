"""Extract and validate every PDF in data/invoices and write output/.

Usage: python src/run.py [invoice_dir] [po_csv] [output_dir]
Outputs: invoices.csv, line_items.csv, invoices.xlsx (3 sheets), report.html
"""
from __future__ import annotations

import csv
import html
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import extract as ex  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def load_pos(path: Path) -> dict[str, dict]:
    with open(path, newline="") as f:
        return {r["po_number"]: {"supplier": r["supplier"], "approved_amount": float(r["approved_amount"])} for r in csv.DictReader(f)}


def header_rows(invoices):
    return [{"file": i.file, "supplier": i.supplier, "tin": i.tin, "invoice_no": i.invoice_no,
             "invoice_date": i.invoice_date.isoformat() if i.invoice_date else "", "due_date": i.due_date.isoformat() if i.due_date else "",
             "po_number": i.po_number, "lines": len(i.lines), "subtotal": i.subtotal, "vat": i.vat, "total": i.total,
             "status": i.status, "issues": " | ".join(i.issues)} for i in invoices]


def line_rows(invoices):
    return [{"file": i.file, "invoice_no": i.invoice_no, "description": l.description, "qty": l.qty, "unit_price": l.unit_price, "amount": l.amount}
            for i in invoices for l in i.lines]


def write_csv(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def write_xlsx(path, sheets):
    wb = Workbook()
    wb.remove(wb.active)
    for title, rows in sheets.items():
        ws = wb.create_sheet(title)
        if not rows:
            ws.append(["No rows"])
            continue
        cols = list(rows[0])
        ws.append([c.replace("_", " ").title() for c in cols])
        for r in rows:
            ws.append([r[c] for c in cols])
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = PatternFill("solid", fgColor="7A2E0E")
        for i, c in enumerate(cols, 1):
            ws.column_dimensions[get_column_letter(i)].width = min(max(len(c), *(len(str(r[c])) for r in rows)) + 2, 60)
            if c in ("subtotal", "vat", "total", "unit_price", "amount"):
                for row in ws.iter_rows(min_row=2, min_col=i, max_col=i):
                    row[0].number_format = "#,##0.00"
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
    wb.properties.creator = "Rickris Mariano"
    wb.properties.lastModifiedBy = "Rickris Mariano"
    wb.save(path)


def write_html(path, invoices):
    ready = [i for i in invoices if not i.issues]
    review = [i for i in invoices if i.issues]
    total_ready = sum(i.total or 0 for i in ready)
    fields = sum(1 for i in invoices for f in ("invoice_no", "invoice_date", "due_date", "po_number", "tin", "subtotal", "vat", "total") if getattr(i, f) not in (None, ""))
    cards = [("PDFs read", len(invoices)), ("Line items", sum(len(i.lines) for i in invoices)), ("Fields captured", f"{fields} of {len(invoices) * 8}"),
             ("Ready to post", f"{len(ready)} (PHP {total_ready:,.0f})"), ("Needs review", len(review))]
    card_html = "".join(f'<div class="card"><div class="k">{k}</div><div class="v">{v}</div></div>' for k, v in cards)
    rv = "".join(f"<tr><td>{html.escape(i.file)}</td><td>{html.escape(i.supplier)}</td><td>{html.escape(i.invoice_no)}</td><td>{"" if i.total is None else f"{i.total:,.2f}"}</td>"
                 f"<td>{html.escape(' | '.join(i.issues))}</td></tr>" for i in review)
    ok = "".join(f"<tr><td>{html.escape(i.supplier)}</td><td>{html.escape(i.invoice_no)}</td><td>{i.invoice_date}</td><td>{html.escape(i.po_number)}</td>"
                 f"<td>{len(i.lines)}</td><td>{"" if i.total is None else f"{i.total:,.2f}"}</td></tr>" for i in ready[:8])
    css = (ROOT / "src" / "report.css").read_text()
    path.write_text(f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Invoice extraction</title><style>{css}</style></head><body>
<header><h1>Invoice Extraction and Validation</h1><p>Supplier PDFs in 4 different layouts read into structured data, checked for math, VAT, PO match and duplicates. Sample data only.</p></header>
<main><div class="cards">{card_html}</div>
<section><h2>Needs review before posting</h2><table><thead><tr><th>File</th><th>Supplier</th><th>Invoice</th><th>Total</th><th>Why</th></tr></thead><tbody>{rv}</tbody></table></section>
<section><h2>Ready to post (first 8)</h2><table><thead><tr><th>Supplier</th><th>Invoice</th><th>Date</th><th>PO</th><th>Lines</th><th>Total</th></tr></thead><tbody>{ok}</tbody></table></section>
</main></body></html>""", encoding="utf-8")


def main(inv_dir: Path, po_csv: Path, out: Path):
    pos = load_pos(po_csv)
    invoices = []
    for pdf in sorted(inv_dir.glob("*.pdf")):
        try:
            inv = ex.extract(pdf)
        except Exception as e:  # a corrupt file should not stop the batch
            inv = ex.Invoice(file=pdf.name, issues=[f"Could not open PDF: {e.__class__.__name__}"])
        ex.validate(inv, pos)
        invoices.append(inv)
    ex.flag_duplicates(invoices)
    out.mkdir(parents=True, exist_ok=True)
    heads, lines = header_rows(invoices), line_rows(invoices)
    write_csv(out / "invoices.csv", heads)
    write_csv(out / "line_items.csv", lines)
    write_xlsx(out / "invoices.xlsx", {"Invoices": heads, "Line items": lines, "Needs review": [h for h in heads if h["issues"]]})
    write_html(out / "report.html", invoices)
    return invoices


if __name__ == "__main__":
    inv_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "invoices"
    po_csv = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "data" / "purchase_orders.csv"
    out = Path(sys.argv[3]) if len(sys.argv) > 3 else ROOT / "output"
    res = main(inv_dir, po_csv, out)
    print(f"{len(res)} invoices, {sum(1 for i in res if i.issues)} need review")
    for i in res:
        if i.issues:
            print(" ", i.file, i.issues)
