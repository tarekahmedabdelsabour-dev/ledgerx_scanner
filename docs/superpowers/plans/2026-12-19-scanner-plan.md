# Scanner Implementation Plan

> Executed inline (executing-plans). Spec: `docs/superpowers/specs/2026-12-19-scanner-design.md`.

**Goal:** `ledgerx_scanner`: a mobile scanner page for the whole LedgerX suite, drafts of Stock Entry and Stock
Reconciliation, handler registry, label link, offline queue.

## Global Constraints
- Python package `ledgerx_scanner`, module "Scanner", page `/scanner`, role "Scanner User".
- Pure logic in `engine/` (no frappe import), tested with pytest; client logic in `public/js/scanner_core.js`
  (no DOM), tested with node from pytest (skipped when node is missing).
- Reads may be GET; every write endpoint is POST. No `ignore_permissions` on the documents the user asks for.
- Arabic for every string (generator exits 1 on a gap). No invented prices. Drafts only.

## Review Focus
1. Same snapshot sent twice never doubles a quantity. 2. A broken handler never breaks a scan.
3. A handler cannot show a document the user cannot read. 4. Serial/batch items never reach a draft.
5. Count never includes items that were not scanned. 6. HTML in any text (item name, handler text) is escaped.

## Tasks
1. Skeleton + generator + DocTypes (Scan Session, Scan Line, Scanner Settings, Scanner Document row) + roles + hooks.
2. `engine/resolve.py` (code cleaning, handler runner, result normaliser) with tests.
3. `engine/session.py` (kinds, snapshot rules, merge, drafts' payloads, blocked items) with tests.
4. `engine/offline.py` (index builder) + `scanner_core.js` with node tests.
5. `api.py` (resolve, context, offline_index, get/save/finish/cancel session) + static guards.
6. `www/scanner.html|py`, `scanner.js`, `scanner.css`.
7. Handlers in `ledgerx_laundry` and `ledgerx_trade`; icon + order in core `ledgerx`.
8. Guide (Arabic), independent review, fixes, push.
