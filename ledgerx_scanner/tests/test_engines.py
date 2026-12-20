import math

import pytest

from ledgerx_scanner.engine import offline, resolve, session


# ----------------------------------------------------------------------------- resolve
def test_clean_code_strips_the_terminator_a_wand_adds():
	assert resolve.clean_code("  4006381333931\r\n") == "4006381333931"


def test_clean_code_refuses_junk():
	assert resolve.clean_code(None) == ""
	assert resolve.clean_code(12345) == ""
	assert resolve.clean_code("a\x00b") == ""
	assert resolve.clean_code("x" * 141) == ""
	assert resolve.clean_code("x" * 140) == "x" * 140


def test_normalize_keeps_only_the_known_shape():
	out = resolve.normalize({"kind": "laundry_piece", "title": " LO-1 ", "evil": "<script>", "lines": [
		{"label": "Stage", "value": "Washing", "x": 1}, {"label": "Empty", "value": ""}, "junk"],
		"open": {"doctype": "Laundry Order", "name": "LO-1", "extra": 1}})
	assert out == {"kind": "laundry_piece", "title": "LO-1", "lines": [{"label": "Stage", "value": "Washing"}],
		"open": {"doctype": "Laundry Order", "name": "LO-1"}}


def test_normalize_needs_a_title_and_a_dict():
	assert resolve.normalize(None) is None
	assert resolve.normalize("text") is None
	assert resolve.normalize({"title": "  "}) is None


def test_normalize_limits_size_and_kind():
	out = resolve.normalize({"kind": "Bad Kind!", "title": "t" * 500,
		"lines": [{"label": "l", "value": str(i)} for i in range(50)]})
	assert out["kind"] == "info"
	assert len(out["title"]) == resolve.MAX_TEXT
	assert len(out["lines"]) == resolve.MAX_LINES
	assert out["open"] is None


def test_normalize_turns_numbers_into_text_and_drops_odd_values():
	out = resolve.normalize({"title": "x", "lines": [{"label": "n", "value": 3}, {"label": "o", "value": {"a": 1}}]})
	assert out["lines"] == [{"label": "n", "value": "3"}]


def test_first_match_returns_the_first_handler_that_answers():
	calls = []

	def a(code):
		calls.append("a")

	def b(code):
		calls.append("b")
		return {"title": "from b"}

	def c(code):
		calls.append("c")
		return {"title": "from c"}

	out = resolve.first_match("X", [("a", a), ("b", b), ("c", c)])
	assert out["title"] == "from b" and out["source"] == "b" and calls == ["a", "b"]


def test_a_broken_handler_never_breaks_the_scan():
	errors = []

	def bad(code):
		raise RuntimeError("boom")

	def good(code):
		return {"title": "ok"}

	out = resolve.first_match("X", [("bad", bad), ("good", good)], on_error=lambda n, e: errors.append((n, str(e))))
	assert out["title"] == "ok" and errors == [("bad", "boom")]


def test_a_handler_answering_junk_is_skipped():
	out = resolve.first_match("X", [("junk", lambda c: {"no": "title"}), ("good", lambda c: {"title": "ok"})])
	assert out["source"] == "good"


def test_first_match_without_an_answer_is_none():
	assert resolve.first_match("X", []) is None
	assert resolve.first_match("X", [("a", lambda c: None)]) is None


# ----------------------------------------------------------------------------- session: rules
def L(item, qty):
	return {"item_code": item, "qty": qty}


def test_kinds():
	assert session.KINDS == ("Receive", "Issue", "Transfer", "Count")


@pytest.mark.parametrize("kind,src,tgt,problems", [
	("Receive", None, "W1", []),
	("Receive", None, None, ["need_target"]),
	("Issue", "W1", None, []),
	("Issue", None, None, ["need_source"]),
	("Transfer", "W1", "W2", []),
	("Transfer", "W1", "W1", ["same_warehouse"]),
	("Transfer", None, "W2", ["need_source"]),
	("Count", None, "W1", []),
	("Count", None, None, ["need_target"]),
	("Nope", "W1", "W2", ["bad_kind"]),
])
def test_warehouse_rules(kind, src, tgt, problems):
	assert session.problems(kind, src, tgt, [L("A", 1)]) == problems


def test_quantity_rules():
	assert session.problems("Receive", None, "W", []) == ["no_lines"]
	for bad in (0, -1, "x", None, math.nan, math.inf, 2e9):
		assert session.problems("Receive", None, "W", [L("A", bad)]) == ["bad_qty"], bad
	assert session.problems("Count", None, "W", [L("A", 0)]) == []  # zero found is a real count
	assert session.problems("Count", None, "W", [L("A", -1)]) == ["bad_qty"]


def test_too_many_lines():
	rows = [L(f"I{i}", 1) for i in range(session.MAX_LINES + 1)]
	assert "too_many" in session.problems("Receive", None, "W", rows)


def test_every_problem_has_a_text():
	for code in ("bad_kind", "need_source", "need_target", "same_warehouse", "no_lines", "bad_qty", "too_many", "blocked", "unknown_item"):
		assert code in session.PROBLEM_TEXT


def test_merge_lines_adds_duplicates_and_keeps_order():
	out = session.merge_lines([L("B", 1), L("A", 2), L("B", 3), {"item_code": "", "qty": 5}, "junk"])
	assert out == [L("B", 4), L("A", 2)]


def test_accept_is_compare_and_swap():
	assert session.accept(False, 0, 0, False) == "apply"       # first save of a new session
	assert session.accept(False, 0, 4, False) == "gone"        # the device's session was finished or cancelled elsewhere
	assert session.accept(True, 3, 3, False) == "apply"        # based on exactly what the server has
	assert session.accept(True, 3, 2, False) == "stale"        # someone saved in between
	assert session.accept(True, 3, 5, False) == "stale"        # a higher number proves nothing
	assert session.accept(True, 3, 0, False) == "stale"        # a device that never saw the open session must not overwrite it
	assert session.accept(True, 4, 3, True) == "same"          # a retry whose first try already landed
	for bad in (None, "x", -1, True, 1.5):
		assert session.accept(True, 3, bad, False) == "bad"
		assert session.accept(False, 0, bad, False) == "bad"


def test_fingerprint_ignores_order_and_empty_spellings():
	a = session.fingerprint("W1", "", [L("A", 1), L("B", 2)])
	assert a == session.fingerprint("W1", None, [L("B", 2), L("A", 1.0)])
	assert a != session.fingerprint("W1", "", [L("A", 1), L("B", 3)])
	assert a != session.fingerprint("W2", "", [L("A", 1), L("B", 2)])
	assert a != session.fingerprint("W1", "", [L("A", 1)])


def test_quantities_must_be_real_numbers_in_range():
	ok = session.quantities_ok
	assert ok([{"item_code": "A", "qty": 0}, {"item_code": "B", "qty": 2.5}])
	assert ok([])
	for bad in (float("nan"), float("inf"), -1, 1e12, "5", None, True):
		assert not ok([{"item_code": "A", "qty": bad}])


def test_blocked_items_are_serial_batch_switched_off_or_unknown():
	flags = {"A": {"serial": False, "batch": False}, "S": {"serial": True, "batch": False}, "B": {"serial": False, "batch": True},
		"D": {"serial": False, "batch": False, "disabled": True}}
	assert session.blocked([L("A", 1), L("S", 1), L("B", 1), L("D", 1), L("Z", 1)], flags) == {"serial_batch": ["S", "B"], "disabled": ["D"], "unknown": ["Z"]}


# ----------------------------------------------------------------------------- session: the drafts
def test_receipt_payload_has_a_rate_only_when_the_item_has_one():
	p = session.stock_entry_payload("Receive", None, "W2", [L("A", 2), L("B", 1)], rates={"A": 12.5, "B": 0})
	assert p["doctype"] == "Stock Entry" and p["stock_entry_type"] == "Material Receipt"
	assert p["to_warehouse"] == "W2" and "from_warehouse" not in p
	assert p["items"] == [{"item_code": "A", "qty": 2, "t_warehouse": "W2", "basic_rate": 12.5},
		{"item_code": "B", "qty": 1, "t_warehouse": "W2"}]


def test_issue_and_transfer_payloads():
	i = session.stock_entry_payload("Issue", "W1", None, [L("A", 3)])
	assert i["stock_entry_type"] == "Material Issue" and i["from_warehouse"] == "W1" and "to_warehouse" not in i
	assert i["items"] == [{"item_code": "A", "qty": 3, "s_warehouse": "W1"}]
	t = session.stock_entry_payload("Transfer", "W1", "W2", [L("A", 3)], rates={"A": 9})
	assert t["stock_entry_type"] == "Material Transfer"
	assert t["items"] == [{"item_code": "A", "qty": 3, "s_warehouse": "W1", "t_warehouse": "W2"}]  # no rate invented on a transfer


def test_a_count_lists_only_what_was_scanned():
	p = session.reconciliation_payload("W1", [L("A", 5), L("B", 0)], "Acme")
	assert p == {"doctype": "Stock Reconciliation", "purpose": "Stock Reconciliation", "company": "Acme",
		"items": [{"item_code": "A", "warehouse": "W1", "qty": 5}, {"item_code": "B", "warehouse": "W1", "qty": 0}]}


def test_payload_refuses_a_wrong_kind():
	with pytest.raises(ValueError):
		session.stock_entry_payload("Count", None, "W", [L("A", 1)])


# ----------------------------------------------------------------------------- offline index
def test_index_is_compact_and_maps_barcodes():
	items = [{"name": "A", "item_name": "Apple", "stock_uom": "Nos", "has_serial_no": 0, "has_batch_no": 0},
		{"name": "S", "item_name": "Serial", "stock_uom": "Nos", "has_serial_no": 1, "has_batch_no": 0},
		{"name": "B", "item_name": "Batch", "stock_uom": "Kg", "has_serial_no": 0, "has_batch_no": 1},
		{"name": "SB", "item_name": "Both", "stock_uom": "Kg", "has_serial_no": 1, "has_batch_no": 1}]
	bars = [{"parent": "A", "barcode": "111"}, {"parent": "S", "barcode": "222"}, {"parent": "Z", "barcode": "999"}, {"parent": "A", "barcode": "111"}]
	idx = offline.build_index(items, bars)
	assert idx["items"] == [["A", "Apple", "Nos", 0], ["S", "Serial", "Nos", 1], ["B", "Batch", "Kg", 2], ["SB", "Both", "Kg", 3]]
	assert idx["barcodes"] == {"111": 0, "222": 1}   # a barcode of an item that is not in the list is dropped
	assert idx["truncated"] is False


def test_index_stops_at_the_limit_and_says_so():
	items = [{"name": f"I{i}", "item_name": "n", "stock_uom": "Nos", "has_serial_no": 0, "has_batch_no": 0} for i in range(5)]
	idx = offline.build_index(items, [{"parent": "I4", "barcode": "x"}], limit=3)
	assert len(idx["items"]) == 3 and idx["truncated"] is True and idx["barcodes"] == {}


def test_first_barcode_owner_wins():
	items = [{"name": "A", "item_name": "a", "stock_uom": "Nos", "has_serial_no": 0, "has_batch_no": 0},
		{"name": "B", "item_name": "b", "stock_uom": "Nos", "has_serial_no": 0, "has_batch_no": 0}]
	idx = offline.build_index(items, [{"parent": "A", "barcode": "1"}, {"parent": "B", "barcode": "1"}])
	assert idx["barcodes"] == {"1": 0}
