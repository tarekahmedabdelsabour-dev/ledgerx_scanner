"""Rules for an operation or a count in progress, and the drafts it ends in (pure: no frappe)."""
import math

KINDS = ("Receive", "Issue", "Transfer", "Count")
STOCK_ENTRY_TYPE = {"Receive": "Material Receipt", "Issue": "Material Issue", "Transfer": "Material Transfer"}
MAX_LINES = 500
MAX_QTY = 1e9

PROBLEM_TEXT = {
	"bad_kind": "Unknown operation",
	"need_source": "Choose the warehouse the stock leaves",
	"need_target": "Choose the warehouse",
	"same_warehouse": "The two warehouses must be different",
	"no_lines": "Scan at least one item",
	"bad_qty": "A quantity is not valid",
	"too_many": "Too many items in one session",
	"blocked": "These items need serial or batch numbers: use the ERPNext form",
	"unknown_item": "These items were not found",
	"disabled": "These items are switched off",
}


def _qty_ok(kind, qty):
	if isinstance(qty, bool) or not isinstance(qty, (int, float)) or not math.isfinite(qty):
		return False
	if qty > MAX_QTY:
		return False
	return qty >= 0 if kind == "Count" else qty > 0


def problems(kind, source, target, lines):
	"""Codes for everything wrong with the session as it stands; [] means it can be finished."""
	if kind not in KINDS:
		return ["bad_kind"]
	out = []
	if kind in ("Issue", "Transfer") and not source:
		out.append("need_source")
	if kind in ("Receive", "Transfer", "Count") and not target:
		out.append("need_target")
	if kind == "Transfer" and source and target and source == target:
		out.append("same_warehouse")
	rows = lines or []
	if not rows:
		out.append("no_lines")
	elif len(rows) > MAX_LINES:
		out.append("too_many")
	if any(not _qty_ok(kind, (r or {}).get("qty")) for r in rows if isinstance(r, dict)) or any(not isinstance(r, dict) for r in rows):
		out.append("bad_qty")
	return out


def merge_lines(lines):
	"""One row per item: quantities of the same item are added, first-seen order is kept."""
	order, totals = [], {}
	for row in lines or []:
		if not isinstance(row, dict):
			continue
		code = row.get("item_code")
		if not isinstance(code, str) or not code.strip():
			continue
		code = code.strip()
		qty = row.get("qty")
		qty = float(qty) if isinstance(qty, (int, float)) and not isinstance(qty, bool) else 0.0
		if code not in totals:
			order.append(code)
			totals[code] = 0.0
		totals[code] += qty
	return [{"item_code": c, "qty": _tidy(totals[c])} for c in order]


def _tidy(x):
	return int(x) if float(x).is_integer() else x


def _int(x):
	return isinstance(x, int) and not isinstance(x, bool) and x >= 0


def accept(exists, server_rev, base, same_content):
	"""Compare-and-swap. `base` is the server revision the device's copy was built from (0 = it never had one).
	apply: the device's copy is based on exactly what the server has (or there is no session and the device never had one).
	gone: there is no open session but the device built on one: it was finished or cancelled elsewhere.
	same: the server moved on but already holds exactly this content: a retry whose first try landed.
	stale: the server has something the device has not seen. bad: `base` is not a number."""
	if not _int(base):
		return "bad"
	if not exists:
		return "apply" if base == 0 else "gone"
	if base == (server_rev or 0) and base > 0:
		return "apply"
	return "same" if same_content else "stale"


def fingerprint(source, target, lines):
	"""A stable summary of a session's content, so a retry can be told from a real change."""
	rows = sorted((str(r["item_code"]), float(r["qty"])) for r in lines)
	return repr((source or "", target or "", rows))


def quantities_ok(lines):
	for r in lines:
		q = r.get("qty") if isinstance(r, dict) else None
		if isinstance(q, bool) or not isinstance(q, (int, float)) or not math.isfinite(q) or q < 0 or q > MAX_QTY:
			return False
	return True


def blocked(lines, flags):
	"""Items that cannot go into a draft here: serial or batch numbered ones, switched-off ones, and ones that were not found."""
	serial_batch, disabled, unknown = [], [], []
	for row in lines:
		code = row["item_code"]
		info = flags.get(code)
		if info is None:
			unknown.append(code)
		elif info.get("disabled"):
			disabled.append(code)
		elif info.get("serial") or info.get("batch"):
			serial_batch.append(code)
	return {"serial_batch": serial_batch, "disabled": disabled, "unknown": unknown}


def stock_entry_payload(kind, source, target, lines, rates=None):
	if kind not in STOCK_ENTRY_TYPE:
		raise ValueError(kind)
	rates = rates or {}
	doc = {"doctype": "Stock Entry", "stock_entry_type": STOCK_ENTRY_TYPE[kind], "purpose": STOCK_ENTRY_TYPE[kind], "items": []}
	if kind in ("Issue", "Transfer"):
		doc["from_warehouse"] = source
	if kind in ("Receive", "Transfer"):
		doc["to_warehouse"] = target
	for row in lines:
		item = {"item_code": row["item_code"], "qty": row["qty"]}
		if kind in ("Issue", "Transfer"):
			item["s_warehouse"] = source
		if kind in ("Receive", "Transfer"):
			item["t_warehouse"] = target
		rate = rates.get(row["item_code"])
		if kind == "Receive" and isinstance(rate, (int, float)) and rate > 0:
			item["basic_rate"] = rate  # only the item's own valuation rate; never a guess
		doc["items"].append(item)
	return doc


def reconciliation_payload(target, lines, company):
	"""Only what was scanned: an item that was not scanned is left alone, never set to zero."""
	return {"doctype": "Stock Reconciliation", "purpose": "Stock Reconciliation", "company": company,
		"items": [{"item_code": r["item_code"], "warehouse": target, "qty": r["qty"]} for r in lines]}
