# LedgerX Scanner

Barcode scanner for the whole LedgerX suite (`/scanner`): scan items, warehouses, documents or any code a module knows; build draft stock entries (receive / issue / transfer) and inventory counts; keeps working through short connection drops. Drafts only, nothing is submitted. Modules add their own codes with the `ledgerx_scan_handlers` hook. See `docs/GUIDE_AR.md`.
