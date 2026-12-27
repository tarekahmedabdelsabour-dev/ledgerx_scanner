"""Writes the workspace, sidebar, dock and icon files for the Scanner tile (route /desk/scanner).
Run from the repo root: python3 tools/gen_desk.py"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, "ledgerx_scanner")
STAMP = "2026-12-12 07:00:00.000000"
APP, MODULE, TITLE = "ledgerx_scanner", "Scanner", "Scanner"

# (label, link_to, link_type, icon, report_ref_doctype)
ITEMS = [
	("LedgerX Scan Session", "LedgerX Scan Session", "DocType", "scan-barcode", None),
	("Scanner Settings", "Scanner Settings", "DocType", "settings", None),
]


sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dash  # noqa: E402

CARDS = [("Open Scan Sessions", "LedgerX Scan Session", [("status", "=", "Open")]), ("Finished Scan Sessions", "LedgerX Scan Session", [("status", "=", "Done")])]
CHARTS = [{"name": "Scan Sessions by Operation", "doctype": "LedgerX Scan Session", "kind": "group", "by": "kind", "type": "Donut"},
          {"name": "Scan Sessions per Day", "doctype": "LedgerX Scan Session", "kind": "Count", "date": "creation", "timespan": "Last Month", "interval": "Daily", "type": "Bar"}]


def dump(path, data):
	os.makedirs(os.path.dirname(path), exist_ok=True)
	with open(path, "w", encoding="utf-8") as fh:
		json.dump(data, fh, indent=1, ensure_ascii=False)
		fh.write("\n")


def shortcuts():
	out = []
	for label, link, kind, _icon, ref in ITEMS:
		s = {"label": label, "link_to": link, "type": kind}
		if kind == "DocType":
			s["doc_view"] = "List"
		else:
			s["report_ref_doctype"] = ref
		out.append(s)
	# the scanner page itself: a plain link
	out.insert(0, {"label": "Open Scanner", "type": "URL", "url": "/scanner"})
	return out


content = [{"id": "sc_header", "type": "header", "data": {"text": '<span class="h4"><b>Scanner</b></span>', "col": 12}}]
dash_blocks, nc_rows, ch_rows = dash.build(os.path.join(PKG, "scanner"), MODULE, STAMP, "sc", CARDS, CHARTS)
content.extend(dash_blocks)
content.append({"id": "sc_sc_url", "type": "shortcut", "data": {"shortcut_name": "Open Scanner", "col": 3}})
for i, (label, *_rest) in enumerate(ITEMS):
	content.append({"id": f"sc_sc_{i}", "type": "shortcut", "data": {"shortcut_name": label, "col": 3}})

dump(os.path.join(PKG, "scanner", "workspace", "scanner", "scanner.json"), {
	"charts": ch_rows, "content": json.dumps(content), "creation": STAMP, "custom_blocks": [], "docstatus": 0, "doctype": "Workspace",
	"for_user": "", "hide_custom": 1, "icon": "scan-barcode", "idx": 1, "is_hidden": 0, "label": TITLE, "title": TITLE, "type": "Workspace", "standard": 1, "links": [],
	"modified": STAMP, "modified_by": "Administrator", "module": MODULE, "name": TITLE, "number_cards": nc_rows,
	"owner": "Administrator", "parent_page": "", "public": 1, "quick_lists": [], "roles": [], "sequence_id": 38.0,
	"shortcuts": shortcuts(),
})

items = [{"child": 0, "collapsible": 1, "doctype": "Sidebar Item", "icon": "house", "idx": 1, "indent": 0, "keep_closed": 0,
          "label": "Home", "link_to": TITLE, "link_type": "Workspace", "parentfield": "items", "parenttype": "Sidebar",
          "show_arrow": 0, "type": "Link"}]
for n, (label, link, kind, icon, _ref) in enumerate(ITEMS, start=2):
	items.append({"child": 0, "collapsible": 1, "doctype": "Sidebar Item", "icon": icon, "idx": n, "indent": 0, "keep_closed": 0,
	              "label": label, "link_to": link, "link_type": kind, "parentfield": "items", "parenttype": "Sidebar",
	              "show_arrow": 0, "type": "Link"})
dump(os.path.join(PKG, "sidebar", "scanner", "scanner.json"), {
	"app": APP, "doctype": "Sidebar", "header_icon": "scan-barcode", "items": items, "module": MODULE, "name": TITLE,
	"standard": 1, "title": TITLE,
})

dump(os.path.join(PKG, "dock", APP, APP + ".json"), {
	"app": APP, "creation": STAMP, "docstatus": 0, "doctype": "Dock", "idx": 0,
	"items": [{"added": 0, "hidden": 0, "icon": "scan-soft", "link_to": TITLE, "link_type": "Sidebar", "title": TITLE}],
	"modified": STAMP, "modified_by": "Administrator", "name": APP, "owner": "Administrator", "standard": 1,
})

os.makedirs(os.path.join(PKG, "public", "icons"), exist_ok=True)
with open(os.path.join(PKG, "public", "icons", "module-icons.svg"), "w", encoding="utf-8") as fh:
	fh.write('''<?xml version="1.0" encoding="UTF-8"?>
<svg id="ledgerx-scanner-symbols" aria-hidden="true" style="display: none;" class="icon" xmlns="http://www.w3.org/2000/svg">
	<style>.lx-l{fill:var(--duotone-light,#ddcfdb);stroke:none}.lx-d{fill:none;stroke:var(--duotone-dark,#654b63);stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round}</style>
	<symbol id="icon-scan-soft" viewBox="0 0 24 24"><rect x="2" y="3" width="20" height="18" rx="5" class="lx-l"/><path d="M5 8V6a1 1 0 011-1h2M16 5h2a1 1 0 011 1v2M19 16v2a1 1 0 01-1 1h-2M8 19H6a1 1 0 01-1-1v-2M8 9v6M11 9v6M14 9v6M17 9v6" class="lx-d"/></symbol>
</svg>
''')
