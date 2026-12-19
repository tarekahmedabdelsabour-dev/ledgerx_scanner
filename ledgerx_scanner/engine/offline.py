"""The compact item index a device keeps for offline scanning (pure: no frappe)."""

MAX_INDEX = 20000


def build_index(items, barcodes, limit=MAX_INDEX):
	"""items rows -> [code, name, unit, flags] (flags: 1 serial, 2 batch); barcodes -> {barcode: position in items}.
	The first owner of a barcode wins; a barcode of an item that did not fit is dropped."""
	kept = items[:limit]
	where = {row["name"]: i for i, row in enumerate(kept)}
	rows = [[r["name"], r.get("item_name") or r["name"], r.get("stock_uom") or "", (1 if r.get("has_serial_no") else 0) | (2 if r.get("has_batch_no") else 0)] for r in kept]
	table = {}
	for b in barcodes:
		code = b.get("barcode")
		if code and b.get("parent") in where and code not in table:
			table[code] = where[b["parent"]]
	return {"items": rows, "barcodes": table, "truncated": len(items) > limit}
