---
tags: [code, tools, actions]
module: src/tools/notice_drafter.py
---
# notice_drafter

Generates citation-backed vendor dispute emails and compliance hold notices plus Markdown/PDF report exports (`fpdf2`).

## Key Responsibilities
- Extracts vendor billing email and verbatim `Clause 4.1` / `Clause 6.2` text directly from `MSA_<vendor_id>.docx`.
- Populates exact USD overcharges or penalty deductions from [[audit_engine]].
- Exports reports cleanly into `exports/*.md` and `exports/*.pdf`.

## Connected Modules
- Depends on: [[config]], [[data_factory]], [[parsers]], [[audit_engine]]
- Used by: [[registry]], [[watcher]], [[app]]
- Back to [[Home]]
