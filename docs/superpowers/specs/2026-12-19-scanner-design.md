# Scanner (ledgerx_scanner) - design

Status: approved by the owner on 2026-12-19, with three additions (below). Being built.

## Intent and why
The owner showed a mobile "barcode scanner" home screen from another ERP (scan a product to see it, scan
an operation to open it, buttons for Operations and Inventory count) and asked for the same thing for the
whole LedgerX suite, built by observing that screen's behaviour only (no code from it; that product is
closed and paid). The reason: warehouse work is done standing up with a phone or a scanner wand, and ERPNext's
own scanning lives inside each form on the desktop, with no single scanner screen.

## Approaches considered (picked: B)
- A. A page inside the core `ledgerx` app. Simple to install, but the core grows and every change touches all.
- **B. A separate app `ledgerx_scanner` with a registry of handlers. Picked by the owner.** The scanner asks every
  installed app "is this code yours?". A module adds one hook line later; modules never depend on the scanner.
- C. Only switch on ERPNext's scan fields inside forms. No standalone scanner screen, so it misses the request.

## Goals
1. One mobile-first, Arabic, RTL page `/scanner` with a scan box that is always focused (works with keyboard-style
   scanner wands and typing) and a camera button where the browser allows it.
2. Scanning a code shows what it is: an item (name, UOM, stock per warehouse), a warehouse, or an existing document
   (status + a link to open it), or whatever an installed app's handler answers.
3. **Operations:** Receive / Issue / Transfer. Pick warehouse(s), scan items (each scan adds 1, quantity editable),
   finish = a **draft Stock Entry**. Never submitted by the scanner.
4. **Inventory count:** pick a warehouse, scan items, finish = a **draft Stock Reconciliation** with the counted
   quantities. Items that were not scanned are NOT included and so are never zeroed.
5. A work-in-progress survives a page refresh or a dropped connection (stored on the server, not in the browser).
6. Handler registry (hook `ledgerx_scan_handlers`) so any LedgerX module can recognise its own codes later.

## Non-goals
- Cold start with no network at all (see Offline below).
- No serial or batch numbered items in operations or counts in this release: the scan says plainly
  "this item needs serial/batch numbers - use the ERPNext form". They can still be looked up.
- No prices shown, no picking waves, no GPS, no submit from the scanner.

## Additions the owner approved
1. **Ready handlers for Laundry and Trade**, living in those two apps (one hook line + one small file each), read-only:
   Laundry recognises a piece tag (`LO-2026-00001-01`) and shows order, customer, service, stage and a link to the
   order; Trade recognises a shipment name, a Bill of Lading / Air Waybill number or a container number and shows the
   shipment, its status and a link. Moving a piece between stages stays on the laundry screen ("Scan a Tag").
2. **Label printing**: the item result has a "Print label" button that opens the core app's `/item-labels` page for
   that item (`items=<code>&copies=<n>&price=0`). Nothing is rebuilt.
3. **Offline work** (what the web allows, said plainly): once the page is open, the user can press "Prepare for
   offline" while connected, which downloads a compact index of items (code, name, unit, barcodes, serial/batch flag)
   and warehouses to the device (IndexedDB). If the signal drops: scans resolve from that index (no stock levels, no
   handlers), lines of the open operation or count are kept on the device and marked "not synced", and they are
   pushed to the server session automatically when the connection returns. Creating the draft needs a connection.
   Not possible with plain web pages: opening the scanner for the first time with no network (needs a service worker
   with root scope, which Frappe's static files cannot be given). The guide tells users to open the page before
   going to a dead spot.

## Offline sync rules (so a retry can never double a quantity)
The device sends the whole line list ("snapshot") with a revision number that only goes up on that device. The server
keeps the highest revision and ignores an older one. Lines are a quantity per item, never a list of scan events, so
sending the same snapshot twice changes nothing. If the server holds a newer revision from another device and this
device has unsynced changes, the user chooses: use the server's copy, or keep this device's copy.

## Anti-goals (a failure even if it "works")
- A scan that silently creates or changes stock wrongly (wrong warehouse, doubled lines, zeroing uncounted items).
- A scan result that exposes a document the user cannot read.
- A broken handler in one app breaking the scanner for everything else.

## Constraints
- ERPNext/HRMS v16 only; Python package `ledgerx_scanner`; module "Scanner"; page route `/scanner`; desk workspace.
- Same conventions as the other LedgerX modules: pure-Python logic in `engine/` tested without Frappe; whitelisted
  writes are POST-only with permission checks; no invented numbers; Arabic for every label, message and option
  (the generator exits non-zero when one is missing); icon and ordering added to the core app.
- Camera needs a secure context (HTTPS or localhost). On plain `http://<LAN address>` the camera cannot open;
  wand scanners and typing still work. The page says so instead of failing silently.

## The how (decided)
- **Resolving a code** (`engine/resolve.py`, pure): the order is the installed apps' handlers first, then built-ins:
  item (through ERPNext's own `erpnext.stock.utils.scan_barcode`, which already knows item barcodes, serial and
  batch numbers), warehouse (by name), document (by exact name, from a list in Scanner Settings; default Stock Entry,
  Delivery Note, Purchase Receipt, Stock Reconciliation, Pick List, Sales Invoice, Purchase Invoice).
  The result is always `{kind, title, lines: [{label, value}], open: {doctype, name} | null}`; the client escapes all text.
- **Handlers:** hook `ledgerx_scan_handlers` = dotted paths to `fn(code) -> dict | None`. Each runs in its own
  try/except (an error is logged and skipped). The framework checks read permission on the returned `open` target and
  drops it if the user cannot read it. Handlers run as the session user and must check what they show.
- **Scan Session** (DocType `LedgerX Scan Session`, child `LedgerX Scan Line`): kind (Receive, Issue, Transfer, Count),
  source and target warehouse, status (Open, Done, Cancelled), lines (item, uom, qty), created document link.
  Owner-only (plus System Manager). One open session per user and kind is resumed rather than duplicated.
- **Finish:** server-side only. Re-checks permissions and item flags, then inserts the draft with
  `frappe.get_doc(...).insert()` (not ignoring permissions) and records the link. Stock Entry rate: the item's own
  valuation rate when it has one; otherwise left empty for the user to fill before submitting (the scanner never
  invents a rate).
- **Roles:** new role "Scanner User" opens the page and looks things up. Creating a draft also needs ERPNext's
  create permission on that document type, so a Scanner User without Stock User rights can look but not create.
- **Scanner Settings** (single): documents the scan can open, camera on/off, sound on/off.
- **Page:** big touch targets (44 px or more), scan feedback by sound and vibration where supported, a
  Logout button like the reference screen, and the LedgerX colours.
- **Desk:** a workspace "Scanner" (settings, sessions, a link to the page), icon and order in the core app.

## Left to the builder
Exact field names, the page's markup, report layout, Arabic wording, and what Stock Entry requires at save
(the builder checks and, if a rate is demanded at insert, falls back to the item's last purchase rate and says so).
