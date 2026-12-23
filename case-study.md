# Invoice Extraction and Validation

**Type:** Document automation (Python, PyMuPDF, openpyxl, pytest, GitHub Actions)

**Problem:** Accounts payable teams retype supplier invoices from PDFs into a spreadsheet or ERP, then check the math and the PO by eye. Every supplier uses a different layout, so simple templates break, and errors like wrong VAT, a bill over the PO or a resent duplicate slip through and get paid.

**What I built:** A tool that reads invoice PDFs in any of several layouts, using label variants, multiple date formats and table rows rebuilt from word positions. It captures the header and line items, then runs nine checks: required fields, line math, lines vs subtotal, 12% VAT, total, PO exists and belongs to the supplier, PO approved amount, due date, and duplicates. Output is a clean Excel workbook with a Needs review sheet, CSVs and a one-page report. A corrupt file is logged without stopping the batch.

**Result on the sample batch:** 31 invoices from 4 different layouts were read with all 248 header fields and 95 line items captured. 26 (PHP 2.4M) were marked ready to post, and the 5 with planted problems were held, each with a one-line reason. 24 automated tests guard the parsing and rules.

**Skills shown:** Document data extraction, regex and layout-tolerant parsing, finance controls (PO matching, VAT checks), Excel automation, defensive batch processing, testing, CI.

All data is made up.
