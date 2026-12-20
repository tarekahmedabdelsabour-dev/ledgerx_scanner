import json

import frappe
from frappe import _
from frappe.utils import now_datetime

from ledgerx_scanner.engine import offline, resolve, session

SESSION = "LedgerX Scan Session"
ALLOWED_ROLES = {"Scanner User", "System Manager", "Stock User", "Stock Manager"}
BIN_ROWS = 9


def _need():
	"""Every call: a signed-in user holding one of the scanner or stock roles."""
	if frappe.session.user == "Guest" or not (set(frappe.get_roles()) & ALLOWED_ROLES):
		frappe.throw(_("You do not have permission for this"), frappe.PermissionError)


def _can_read(doctype, name):
	try:
		return bool(frappe.has_permission(doctype, "read", doc=name))
	except Exception:
		return False


def _fmt(x):
	return ("%f" % x).rstrip("0").rstrip(".") if x is not None else "0"


# ---------------------------------------------------------------------------------------------- scanning
def _item_info(item_code):
	row = frappe.db.get_value("Item", item_code, ["item_name", "stock_uom", "disabled", "has_serial_no", "has_batch_no"], as_dict=True)
	if not row:
		return None
	return {"item_code": item_code, "item_name": row.item_name or item_code, "uom": row.stock_uom or "",
		"serial": bool(row.has_serial_no), "batch": bool(row.has_batch_no), "disabled": bool(row.disabled)}


def _real_name(doctype, code):
	"""The stored spelling of a name (the database matches without regard to case)."""
	return frappe.db.get_value(doctype, code, "name") if code else None


def _item_handler(code):
	if not frappe.has_permission("Item", "select"):
		return None
	item_code = _real_name("Item", code)
	if not item_code:
		from erpnext.stock.utils import scan_barcode

		item_code = (scan_barcode(code) or {}).get("item_code")
	if not item_code or not _can_read("Item", item_code):
		return None
	info = _item_info(item_code)
	lines = [{"label": _("Item"), "value": info["item_code"]}, {"label": _("Unit"), "value": info["uom"]}]
	if info["disabled"]:
		lines.append({"label": _("Status"), "value": _("Disabled")})
	if info["serial"] or info["batch"]:
		lines.append({"label": _("Note"), "value": _("This item needs serial or batch numbers: use the ERPNext form")})
	if frappe.has_permission("Bin", "read"):    # without it the stock part is simply left out
		bins = frappe.get_list("Bin", filters={"item_code": item_code, "actual_qty": ["!=", 0]}, fields=["warehouse", "actual_qty"],
			order_by="actual_qty desc", limit_page_length=BIN_ROWS)
		for b in bins:
			lines.append({"label": b.warehouse, "value": "%s %s" % (_fmt(b.actual_qty), info["uom"])})
		if not bins:
			lines.append({"label": _("Stock"), "value": _("No stock")})
	return {"kind": "item", "title": info["item_name"], "lines": lines, "open": {"doctype": "Item", "name": item_code}}


def _warehouse_handler(code):
	row = frappe.db.get_value("Warehouse", code, ["name", "company", "disabled", "is_group"], as_dict=True)
	if not row or row.disabled or not _can_read("Warehouse", row.name):
		return None
	lines = [{"label": _("Company"), "value": row.company}]
	if row.is_group:
		lines.append({"label": _("Note"), "value": _("This is a group warehouse: choose one that holds stock")})
	return {"kind": "warehouse", "title": row.name, "lines": lines, "open": {"doctype": "Warehouse", "name": row.name}}


def _document_types():
	return [r.document_type for r in frappe.get_single("Scanner Settings").openable_documents if r.document_type]


def _document_handler(code):
	for doctype in _document_types():
		try:
			real = _real_name(doctype, code)
		except Exception:     # a type that was removed from the site since it was listed
			continue
		if not real or not _can_read(doctype, real):
			continue
		code = real
		meta = frappe.get_meta(doctype)
		fields = ["docstatus"] + [f for f in ("status", "posting_date", "transaction_date") if meta.has_field(f)]
		row = frappe.db.get_value(doctype, code, fields, as_dict=True)
		state = {0: _("Draft"), 1: _("Submitted"), 2: _("Cancelled")}.get(row.docstatus, "")
		lines = [{"label": _("Type"), "value": _(doctype)}, {"label": _("State"), "value": state}]
		if row.get("status"):
			lines.append({"label": _("Status"), "value": _(row.status)})
		for f in ("posting_date", "transaction_date"):
			if row.get(f):
				lines.append({"label": _("Date"), "value": str(row[f])})
				break
		return {"kind": "document", "title": code, "lines": lines, "open": {"doctype": doctype, "name": code}}
	return None


def _guarded(fn):
	"""Whatever a handler says, it is shown only when the user may read the document it points to."""
	def run(code):
		answer = resolve.normalize(fn(code))
		if answer and answer["open"] and not _can_read(answer["open"]["doctype"], answer["open"]["name"]):
			return None
		return answer
	return run


def _handlers():
	# the built-in answers come first, so a module can add codes but never hide an item or a warehouse
	out = [("item", _guarded(_item_handler)), ("warehouse", _guarded(_warehouse_handler)), ("document", _guarded(_document_handler))]
	for path in frappe.get_hooks("ledgerx_scan_handlers") or []:
		def call(code, path=path):
			return frappe.get_attr(path)(code)
		out.append((path, _guarded(call)))
	return out


def _log_handler_error(name, exc):
	frappe.log_error(title=f"ledgerx_scanner handler failed: {name}", message=frappe.get_traceback())


@frappe.whitelist(methods=["GET"])
def scan(code=None):
	"""What a scanned code is. Not finding anything is an answer, not an error."""
	_need()
	code = resolve.clean_code(code)
	if not code:
		return {"found": False, "code": ""}
	answer = resolve.first_match(code, _handlers(), on_error=_log_handler_error)
	if not answer:
		return {"found": False, "code": code}
	answer["found"] = True
	if answer["source"] == "item":
		answer["item"] = _item_info(answer["open"]["name"])
	elif answer["source"] == "warehouse" and not frappe.db.get_value("Warehouse", answer["open"]["name"], "is_group"):
		answer["warehouse"] = answer["open"]["name"]   # a group warehouse is shown, never chosen
	return answer


@frappe.whitelist(methods=["GET"])
def ping():
	"""A cheap call the page uses to find out whether the connection is back."""
	_need()
	return {"ok": 1}


@frappe.whitelist(methods=["GET"])
def warehouses():
	_need()
	return frappe.get_list("Warehouse", filters={"disabled": 0, "is_group": 0}, fields=["name", "company"], order_by="name", limit_page_length=2000)


# ---------------------------------------------------------------------------------------------- offline
@frappe.whitelist(methods=["GET"])
def offline_index():
	"""A compact copy of the items the user may read, for scanning when the signal drops."""
	_need()
	items = frappe.get_list("Item", filters={"disabled": 0, "has_variants": 0}, fields=["name", "item_name", "stock_uom", "has_serial_no", "has_batch_no"],
		order_by="name", limit_page_length=offline.MAX_INDEX + 1)
	barcodes = frappe.get_all("Item Barcode", fields=["parent", "barcode"], limit_page_length=200000)
	return {"index": offline.build_index(items, barcodes), "warehouses": warehouses(), "generated": str(now_datetime())}


# ---------------------------------------------------------------------------------------------- sessions
def _public(doc):
	return {"name": doc.name, "kind": doc.kind, "source": doc.source_warehouse or "", "target": doc.target_warehouse or "", "rev": doc.rev or 0,
		"lines": [{"item_code": r.item_code, "item_name": r.item_name or "", "uom": r.uom or "", "qty": r.qty} for r in doc.lines]}


def _open_session_name(kind, for_update=False):
	if for_update:
		# one writer per user at a time: two first pushes cannot both create an open session
		frappe.db.get_value("User", frappe.session.user, "name", for_update=True)
	rows = frappe.get_all(SESSION, filters={"owner": frappe.session.user, "kind": kind, "status": "Open"}, pluck="name", order_by="creation desc",
		limit_page_length=1, for_update=for_update)
	return rows[0] if rows else None


def _own(doc):
	if doc.owner != frappe.session.user and "System Manager" not in frappe.get_roles():
		frappe.throw(_("You do not have permission for this"), frappe.PermissionError)


@frappe.whitelist(methods=["GET"])
def get_session(kind=None):
	_need()
	if kind not in session.KINDS:
		frappe.throw(_(session.PROBLEM_TEXT["bad_kind"]))
	name = _open_session_name(kind)
	return _public(frappe.get_doc(SESSION, name)) if name else None


def _lookup(codes):
	"""typed spelling -> stored name, flags by stored name, valuation rates by stored name."""
	codes = list(codes)
	rows = frappe.get_all("Item", filters={"name": ["in", codes]}, fields=["name", "has_serial_no", "has_batch_no", "disabled", "valuation_rate"]) if codes else []
	by_lower = {r.name.lower(): r for r in rows}
	real = {c: by_lower[c.lower()].name for c in codes if c.lower() in by_lower}
	flags = {r.name: {"serial": bool(r.has_serial_no), "batch": bool(r.has_batch_no), "disabled": bool(r.disabled)} for r in rows}
	return real, flags, {r.name: r.valuation_rate for r in rows}


@frappe.whitelist(methods=["POST"])
def save_session(snapshot=None):
	"""Stores the device's copy of the operation or count. Compare-and-swap: the copy is taken only when it was built
	from exactly the version the server holds, so an older device can never overwrite newer work, and a retry whose
	first try already landed changes nothing."""
	_need()
	snap = frappe.parse_json(snapshot) if isinstance(snapshot, str) else snapshot
	if not isinstance(snap, dict) or snap.get("kind") not in session.KINDS:
		frappe.throw(_(session.PROBLEM_TEXT["bad_kind"]))
	raw = snap.get("lines") or []
	if not isinstance(raw, list) or not all(isinstance(r, dict) for r in raw) or not session.quantities_ok(raw):
		frappe.throw(_(session.PROBLEM_TEXT["bad_qty"]))
	if len(raw) > session.MAX_LINES * 2:
		frappe.throw(_(session.PROBLEM_TEXT["too_many"]))
	kind = snap["kind"]
	lines = session.merge_lines(raw)
	if len(lines) > session.MAX_LINES:
		frappe.throw(_(session.PROBLEM_TEXT["too_many"]))
	real, flags, _rates = _lookup([r["item_code"] for r in lines])
	lines = session.merge_lines([{"item_code": real.get(r["item_code"], r["item_code"]), "qty": r["qty"]} for r in lines])
	source, target = snap.get("source_warehouse") or None, snap.get("target_warehouse") or None
	base = snap.get("base")
	name = _open_session_name(kind, for_update=True)
	if not name and not lines and not source and not target and base == 0:
		return {"status": "empty"}
	doc = frappe.get_doc(SESSION, name, for_update=True) if name else frappe.new_doc(SESSION)
	if name:
		_own(doc)
	same = bool(name) and session.fingerprint(doc.source_warehouse, doc.target_warehouse, session.merge_lines([{"item_code": r.item_code, "qty": r.qty} for r in doc.lines])) \
		== session.fingerprint(source, target, lines)
	decision = session.accept(bool(name), doc.rev or 0, base, same)
	if decision == "bad":
		frappe.throw(_("Something went wrong. Try again."))
	if decision == "gone":
		return {"status": "gone"}
	if decision == "stale":
		return {"status": "stale", "server": _public(doc)}
	if decision == "same":
		return {"status": "ok", "name": doc.name, "rev": doc.rev}
	missing = [r["item_code"] for r in lines if r["item_code"] not in flags]
	if missing:
		frappe.throw(_(session.PROBLEM_TEXT["unknown_item"]) + ": " + ", ".join(missing[:10]))
	if not name:
		doc.kind = kind
	doc.source_warehouse = source
	doc.target_warehouse = target
	doc.rev = (doc.rev or 0) + 1
	doc.set("lines", [])
	for r in lines:
		doc.append("lines", {"item_code": r["item_code"], "uom": frappe.db.get_value("Item", r["item_code"], "stock_uom"), "qty": r["qty"]})
	doc.save() if name else doc.insert()
	return {"status": "ok", "name": doc.name, "rev": doc.rev}


def _check_warehouse(name):
	row = frappe.db.get_value("Warehouse", name, ["disabled", "is_group", "company"], as_dict=True)
	if not row or row.disabled or row.is_group or not _can_read("Warehouse", name):
		frappe.throw(_("Warehouse {0} cannot be used").format(name))
	return row.company


def _locked_session(name):
	"""The session, read with a lock (so two finishes cannot both see it open), owned by the caller and still open."""
	if not isinstance(name, str) or not name.strip():
		frappe.throw(_("Something went wrong. Try again."))
	doc = frappe.get_doc(SESSION, name, for_update=True)
	_own(doc)
	if doc.status != "Open":
		frappe.throw(_("This session is already finished"))
	return doc


@frappe.whitelist(methods=["POST"])
def finish_session(name=None):
	"""Turns the session into a DRAFT Stock Entry or Stock Reconciliation. Never submitted from here."""
	_need()
	doc = _locked_session(name)
	lines = session.merge_lines([{"item_code": r.item_code, "qty": r.qty} for r in doc.lines])
	bad = session.problems(doc.kind, doc.source_warehouse, doc.target_warehouse, lines)
	if bad:
		frappe.throw(_(session.PROBLEM_TEXT[bad[0]]))
	_real, flags, rates = _lookup([r["item_code"] for r in lines])
	blocked = session.blocked(lines, flags)
	if blocked["unknown"]:
		frappe.throw(_(session.PROBLEM_TEXT["unknown_item"]) + ": " + ", ".join(blocked["unknown"][:10]))
	if blocked["disabled"]:
		frappe.throw(_(session.PROBLEM_TEXT["disabled"]) + ": " + ", ".join(blocked["disabled"][:10]))
	if blocked["serial_batch"]:
		frappe.throw(_(session.PROBLEM_TEXT["blocked"]) + ": " + ", ".join(blocked["serial_batch"][:10]))
	for code in (r["item_code"] for r in lines):
		if not _can_read("Item", code):
			frappe.throw(_("You do not have permission for this"), frappe.PermissionError)
	companies = {_check_warehouse(w) for w in (doc.source_warehouse, doc.target_warehouse) if w}
	if len(companies) != 1:
		frappe.throw(_("The warehouses belong to different companies"))
	company = companies.pop()
	if doc.kind == "Count":
		payload = session.reconciliation_payload(doc.target_warehouse, lines, company)
	else:
		payload = session.stock_entry_payload(doc.kind, doc.source_warehouse, doc.target_warehouse, lines, rates=rates)
		payload["company"] = company
	frappe.has_permission(payload["doctype"], "create", throw=True)
	draft = frappe.get_doc(payload).insert()
	doc.status = "Done"
	doc.created_doctype = draft.doctype
	doc.created_name = draft.name
	doc.finished_on = now_datetime()
	doc.save()
	return {"doctype": draft.doctype, "name": draft.name}


@frappe.whitelist(methods=["POST"])
def cancel_session(name=None):
	_need()
	doc = _locked_session(name)
	doc.status = "Cancelled"
	doc.save()
	return {"status": "Cancelled"}
