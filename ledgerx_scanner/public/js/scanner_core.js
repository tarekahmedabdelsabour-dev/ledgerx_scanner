/* Scanner core: the logic with no page in it, so it can be tested with node.
 * State of one operation or count on a device:
 *   { kind, source, target, lines: [{item_code, item_name, uom, qty}], rev, synced_rev, base }
 * `rev` counts the edits made here, `synced_rev` how many of them the server has, and `base` is the server's
 * own revision this copy was built from. The server accepts a push only when `base` is exactly what it holds
 * (compare-and-swap), so a stale device can never overwrite newer work. The lines are a quantity per item,
 * not a list of scans, so sending the same snapshot twice changes nothing. */
(function (root, factory) {
	if (typeof module === "object" && module.exports) module.exports = factory();
	else root.ScannerCore = factory();
})(typeof self !== "undefined" ? self : this, function () {
	"use strict";

	var MAX_CODE = 140;
	var MAX_QTY = 1e9;

	function cleanCode(code) {
		if (typeof code !== "string") return "";
		code = code.trim();
		if (!code || code.length > MAX_CODE) return "";
		for (var i = 0; i < code.length; i++) {
			var c = code.charCodeAt(i);
			if (c < 32 || c === 127) return "";
		}
		return code;
	}

	/* the index built by engine/offline.py: items [code, name, unit, flags], barcodes {barcode: position} */
	function lookupLocal(index, code) {
		code = cleanCode(code);
		if (!index || !code) return null;
		var pos = -1, lower = code.toLowerCase();
		for (var i = 0; i < index.items.length; i++) {
			if (index.items[i][0].toLowerCase() === lower) { pos = i; break; }
		}
		if (pos < 0 && index.barcodes && Object.prototype.hasOwnProperty.call(index.barcodes, code)) pos = index.barcodes[code];
		if (pos < 0) return null;
		var row = index.items[pos];
		return { item_code: row[0], item_name: row[1], uom: row[2], serial: !!(row[3] & 1), batch: !!(row[3] & 2), offline: true };
	}

	function newState(kind) {
		return { kind: kind, source: "", target: "", lines: [], rev: 0, synced_rev: 0, base: 0 };
	}

	function touch(state) { state.rev += 1; return state; }

	function addScan(state, item, qty) {
		if (item.serial || item.batch) throw new Error("blocked");
		qty = qty === undefined ? 1 : qty;
		var line = null;
		for (var i = 0; i < state.lines.length; i++) if (state.lines[i].item_code === item.item_code) line = state.lines[i];
		if (line) line.qty += qty;
		else state.lines.push({ item_code: item.item_code, item_name: item.item_name || "", uom: item.uom || "", qty: qty });
		return touch(state);
	}

	function setQty(state, code, qty) {
		if (qty === "" || qty === null || qty === undefined) return state;
		qty = Number(qty);
		if (!isFinite(qty) || qty < 0) throw new Error("bad_qty");
		if (qty > MAX_QTY) qty = MAX_QTY;
		for (var i = 0; i < state.lines.length; i++) {
			if (state.lines[i].item_code !== code) continue;
			if (qty === 0 && state.kind !== "Count") state.lines.splice(i, 1);
			else state.lines[i].qty = qty;
			return touch(state);
		}
		return state;
	}

	function removeLine(state, code) {
		state.lines = state.lines.filter(function (l) { return l.item_code !== code; });
		return touch(state);
	}

	function setWarehouse(state, field, value) {
		if (field !== "source" && field !== "target") throw new Error("bad_field");
		state[field] = value || "";
		return touch(state);
	}

	function isDirty(state) { return state.rev > state.synced_rev; }

	function markSynced(state, rev, serverRev) {
		if (rev > state.synced_rev) state.synced_rev = rev;
		if (typeof serverRev === "number" && serverRev >= state.base) state.base = serverRev;
		return state;
	}

	function fromServer(server) {
		return {
			kind: server.kind, source: server.source || "", target: server.target || "",
			lines: (server.lines || []).map(function (l) {
				return { item_code: l.item_code, item_name: l.item_name || "", uom: l.uom || "", qty: l.qty };
			}),
			rev: 0, synced_rev: 0, base: server.rev || 0
		};
	}

	/* what to do when the server answers with its copy: keep ours, push ours, adopt theirs, drop ours, or ask the user */
	function reconcile(local, server) {
		if (!server) {
			if (local.base > 0) return { action: "gone" };   // the session we built on was finished or cancelled elsewhere
			return { action: local.rev > 0 ? "push" : "keep" };
		}
		if (server.rev === local.base && local.base > 0) return { action: isDirty(local) ? "push" : "keep" };
		return isDirty(local) ? { action: "conflict" } : { action: "adopt", state: fromServer(server) };
	}

	function resolveConflict(local, server, choice) {
		if (choice === "server") return fromServer(server);
		var mine = JSON.parse(JSON.stringify(local));
		mine.base = server.rev;              // built on theirs now, so the server takes it
		mine.synced_rev = 0;
		if (mine.rev < 1) mine.rev = 1;
		return mine;
	}

	function snapshot(state) {
		return { kind: state.kind, source_warehouse: state.source, target_warehouse: state.target, rev: state.rev, base: state.base,
			lines: state.lines.map(function (l) { return { item_code: l.item_code, qty: l.qty }; }) };
	}

	return { MAX_QTY: MAX_QTY, cleanCode: cleanCode, lookupLocal: lookupLocal, newState: newState, addScan: addScan, setQty: setQty,
		removeLine: removeLine, setWarehouse: setWarehouse, isDirty: isDirty, markSynced: markSynced,
		fromServer: fromServer, reconcile: reconcile, resolveConflict: resolveConflict, snapshot: snapshot };
});
