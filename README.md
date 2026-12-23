# Invoice Extraction and Validation

A Python tool that reads supplier invoice PDFs in different layouts, pulls out the header fields and line items, and checks each invoice before it reaches accounts payable: line math, 12% VAT, totals, PO match and approved amount, due dates and duplicates. Clean invoices come out "Ready to post"; the rest come out with a plain reason.

![Report screenshot](screenshot.png)

## How it reads different layouts
- **Label variants:** `Invoice No.`, `Invoice #`, `Invoice Number` and `Bill No.` all map to the invoice number; PO and TIN labels work the same way.
- **Date formats:** `2026-11-28`, `28/11/2026`, `November 28, 2026`, `28 Nov 2026` and others.
- **Tables from word positions:** line items are rebuilt from where each word sits on the page, so it does not depend on one supplier's table template.
- **Supplier names in capitals** (some templates print them that way) are matched back to the PO file's spelling.

## Checks
| Check | Example message |
|---|---|
| Required fields | Missing invoice no |
| Line math | Line 'Widget': 10 x 100.00 is not 900.00 |
| Lines vs subtotal | Lines add up to 9,000.00, subtotal says 9,500.00 |
| VAT | VAT 10,930.00 is not 12% of 109,300.00 |
| Total | Total 33,428.00 is not subtotal plus VAT (32,928.00) |
| PO on file and owned by this supplier | PO PO-2026-9999 is not on file |
| PO approved amount | Total 84,840.00 is over the PO's approved 60,600.00 |
| Dates | Due date is before invoice date |
| Duplicates | Duplicate of invoice_22.pdf (same supplier and invoice number) |

A corrupt or unreadable PDF is reported and the rest of the batch still runs.

## Sample run
31 made-up invoices from 4 suppliers in 4 layouts. All 248 header fields and 95 line items were captured. 26 invoices (PHP 2,404,034) are ready to post; 5 were held, each for exactly the problem planted in it: a total that does not add up, wrong VAT, an unknown PO, a bill over the PO amount and a resent duplicate.

## Run it
```
pip install -r requirements.txt
python src/run.py              # reads data/invoices, writes output/
pytest -q                      # 24 tests
```
Outputs: `invoices.csv`, `line_items.csv`, `invoices.xlsx` (Invoices, Line items, Needs review) and `report.html`.

To make new sample PDFs: `pip install -r requirements-dev.txt` then `python src/generate_sample.py`.

## Tests
24 pytest tests cover the date formats, label variants, the subtotal vs total trap, every validation rule, capitalized supplier names, duplicates, reading a real PDF end to end, a full batch that must flag exactly the 5 planted problems, and a corrupt file in the batch (this test caught a real crash in the report step during development). GitHub Actions runs them on every push.

All suppliers, invoices and amounts are made up.

Author: Rickris Mariano. License: MIT.
