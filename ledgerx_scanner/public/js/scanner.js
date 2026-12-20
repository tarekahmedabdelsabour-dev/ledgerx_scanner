/* LedgerX Scanner page. Every piece of text from the server goes in with textContent, never innerHTML. */
(function () {
	"use strict";
	var C = window.ScannerCore;
	var boot = JSON.parse(document.getElementById("lxs-boot").textContent);
	var T = boot.t;
	var root = document.getElementById("lxs");
	var USER = boot.user;
	var KINDS = ["Receive", "Issue", "Transfer"];
	var SYNC_DELAY = 1500;

	var ui = { view: "home", kind: null, result: null, note: "", noteBad: false, online: navigator.onLine !== false, busy: false,
		keyboard: false, conflict: null, drafted: null, offlineMsg: "" };
	var work = {};            // kind -> state of the operation or count on this device
	var index = null;         // the offline item index: {index, warehouses, generated}
	var whs = [];             // warehouses to choose from
	var timers = {};

	function fmt(s) { var a = arguments; return String(s).replace(/\{(\d+)\}/g, function (_m, i) { return a[+i + 1]; }); }
	function kindLabel(k) { return T["k_" + k] || k; }

	/* ------------------------------------------------------------------ DOM helpers */
	function el(tag, attrs, kids) {
		var n = document.createElement(tag);
		Object.keys(attrs || {}).forEach(function (k) {
			var v = attrs[k];
			if (k === "class") n.className = v;
			else if (k === "text") n.textContent = v;
			else if (k.indexOf("on") === 0) n.addEventListener(k.slice(2), v);
			else if (v === true) n.setAttribute(k, "");
			else if (v !== false && v !== null && v !== undefined) n.setAttribute(k, v);
		});
		(kids || []).forEach(function (c) { if (c) n.appendChild(typeof c === "string" ? document.createTextNode(c) : c); });
		return n;
	}
	function btn(text, cls, onclick, extra) {
		return el("button", Object.assign({ type: "button", "class": "lxs-btn " + (cls || ""), text: text, onclick: onclick }, extra || {}));
	}

	/* ------------------------------------------------------------------ storage: IndexedDB, else localStorage */
	var store = (function () {
		var dbp = null;
		function db() {
			if (dbp) return dbp;
			dbp = new Promise(function (resolve, reject) {
				if (!window.indexedDB) return reject(new Error("no idb"));
				var r = indexedDB.open("ledgerx_scanner", 1);
				r.onupgradeneeded = function () { r.result.createObjectStore("kv"); };
				r.onsuccess = function () { resolve(r.result); };
				r.onerror = function () { reject(r.error); };
			});
			return dbp;
		}
		function key(k) { return k + ":" + USER; }
		function run(mode, fn) {
			return db().then(function (d) {
				return new Promise(function (resolve, reject) {
					var t = d.transaction("kv", mode), req = fn(t.objectStore("kv"));
					t.oncomplete = function () { resolve(req && req.result); };
					t.onerror = function () { reject(t.error); };
				});
			});
		}
		return {
			get: function (k) {
				return run("readonly", function (s) { return s.get(key(k)); }).catch(function () {
					try { return JSON.parse(localStorage.getItem("lxs:" + key(k))); } catch (e) { return null; }
				});
			},
			set: function (k, v) {
				return run("readwrite", function (s) { return s.put(v, key(k)); }).catch(function () {
					try { localStorage.setItem("lxs:" + key(k), JSON.stringify(v)); } catch (e) { /* storage full or blocked: work stays in memory */ }
				});
			},
			del: function (k) {
				return run("readwrite", function (s) { return s.delete(key(k)); }).catch(function () {
					try { localStorage.removeItem("lxs:" + key(k)); } catch (e) { /* nothing to do */ }
				});
			}
		};
	})();

	/* ------------------------------------------------------------------ server calls */
	function csrf() { return (window.frappe && window.frappe.csrf_token) || window.csrf_token || ""; }
	function messageOf(body) {
		try {
			var m = JSON.parse(body._server_messages || "[]");
			if (m.length) { var t = JSON.parse(m[0]).message || ""; return String(t).replace(/<[^>]*>/g, ""); }
		} catch (e) { /* fall through */ }
		return body.exception ? String(body.exception).split(":").slice(1).join(":").trim() : "";
	}
	function api(method, args, post) {
		var ctl = new AbortController(), timer = setTimeout(function () { ctl.abort(); }, 9000);
		var url = "/api/method/ledgerx_scanner.api." + method, opts = { credentials: "same-origin", signal: ctl.signal, headers: { "Accept": "application/json" } };
		if (post) {
			opts.method = "POST";
			opts.headers["Content-Type"] = "application/json";
			opts.headers["X-Frappe-CSRF-Token"] = csrf();
			opts.body = JSON.stringify(args || {});
		} else {
			var q = Object.keys(args || {}).map(function (k) { return encodeURIComponent(k) + "=" + encodeURIComponent(args[k]); }).join("&");
			if (q) url += "?" + q;
		}
		return fetch(url, opts).then(function (r) {
			clearTimeout(timer);
			setOnline(true);
			return r.json().catch(function () { return {}; }).then(function (body) {
				if (!r.ok) { var e = new Error(messageOf(body) || T.error_generic); e.server = true; throw e; }
				return body.message;
			});
		}, function (err) {
			clearTimeout(timer);
			// a slow answer (timeout) while the browser says it is online is not "offline": the next call may work
			var slow = err && err.name === "AbortError" && navigator.onLine !== false;
			if (!slow) setOnline(false);
			var e = new Error("offline"); e.offline = true; e.cause = err; throw e;
		});
	}
	function setOnline(v) { if (ui.online !== v) { ui.online = v; render(); if (v) syncAll(); } }
	setInterval(function () { if (!ui.online && navigator.onLine !== false) api("ping").catch(function () { /* still offline */ }); }, 8000);
	window.addEventListener("online", function () { setOnline(true); });
	window.addEventListener("offline", function () { setOnline(false); });

	/* ------------------------------------------------------------------ feedback */
	var audio = null;
	function beep() {
		if (!boot.settings.sound) return;
		try {
			audio = audio || new (window.AudioContext || window.webkitAudioContext)();
			var o = audio.createOscillator(), g = audio.createGain();
			o.frequency.value = 880; g.gain.value = 0.08; o.connect(g); g.connect(audio.destination); o.start(); o.stop(audio.currentTime + 0.08);
		} catch (e) { /* no sound: fine */ }
	}
	function buzz(ms) { try { if (navigator.vibrate) navigator.vibrate(ms || 40); } catch (e) { /* ignore */ } }
	function say(text, bad) { ui.note = text || ""; ui.noteBad = !!bad; paintNote(); }

	/* ------------------------------------------------------------------ work state on this device */
	function stateFor(kind) {
		if (!work[kind]) work[kind] = C.newState(kind);
		return work[kind];
	}
	function persist(kind) { return store.set("work:" + kind, work[kind]); }
	function unsyncedCount() { return KINDS.concat(["Count"]).filter(function (k) { return work[k] && C.isDirty(work[k]); }).length; }
	function changed(kind) {
		persist(kind);
		render();
		clearTimeout(timers[kind]);
		timers[kind] = setTimeout(function () { push(kind); }, SYNC_DELAY);
	}
	var inflight = {}, again = {};
	function conflictOpen(kind) { return ui.conflict && ui.conflict.kind === kind; }
	function push(kind) {
		if (inflight[kind]) { again[kind] = true; return inflight[kind]; }   // one push at a time per operation; the latest copy goes next
		var s = work[kind];
		if (!s || !C.isDirty(s) || !ui.online || conflictOpen(kind)) return Promise.resolve();
		var snap = C.snapshot(s);
		var p = api("save_session", { snapshot: snap }, true).then(function (res) {
			if (work[kind] !== s) return;                                      // discarded or replaced while we waited
			if (res.status === "stale") { ui.conflict = { kind: kind, server: res.server }; render(); return; }
			if (res.status === "gone") {                                       // finished or cancelled on another device
				work[kind] = C.newState(kind); store.del("work:" + kind); say(T.gone, true); render(); return;
			}
			C.markSynced(s, snap.rev, res.rev);
			persist(kind);
			render();
		}).catch(function (e) { if (!e.offline) say(e.message, true); }).then(function () {
			inflight[kind] = null;
			if (again[kind]) { again[kind] = false; return push(kind); }
		});
		inflight[kind] = p;
		return p;
	}
	function syncAll() { KINDS.concat(["Count"]).forEach(function (k) { if (work[k]) push(k); }); }

	function openWork(kind) {
		ui.kind = kind; ui.view = "work"; ui.drafted = null; ui.result = null; say("");
		return store.get("work:" + kind).then(function (saved) {
			work[kind] = saved && saved.kind === kind ? saved : C.newState(kind);
			render();
			if (!ui.online) return null;
			return api("get_session", { kind: kind }).then(function (server) {
				var r = C.reconcile(work[kind], server);
				if (r.action === "adopt") { work[kind] = r.state; persist(kind); if (r.state.lines.length) say(T.restored); }
				else if (r.action === "conflict") ui.conflict = { kind: kind, server: server };
				else if (r.action === "gone") { work[kind] = C.newState(kind); store.del("work:" + kind); say(T.gone, true); }
				else if (r.action === "push") push(kind);
				render();
			}).catch(function () { /* the device copy is still usable */ });
		});
	}

	/* ------------------------------------------------------------------ scanning */
	function localAnswer(code) {
		var hit = C.lookupLocal(index && index.index, code);
		if (!hit) return { found: false, code: code, offline: true };
		return { found: true, source: "item", kind: "item", title: hit.item_name,
			lines: [{ label: "", value: hit.item_code }, { label: "", value: hit.uom }, { label: "", value: T.offline_no_stock }],
			open: null, item: { item_code: hit.item_code, item_name: hit.item_name, uom: hit.uom, serial: hit.serial, batch: hit.batch, disabled: false }, offline: true };
	}
	function resolveCode(code) {
		if (!ui.online) return Promise.resolve(localAnswer(code));
		return api("scan", { code: code }).catch(function (e) {
			if (e.offline) return localAnswer(code);
			throw e;
		});
	}
	function handleCode(raw) {
		var code = C.cleanCode(raw);
		if (!code) { buzz(80); return; }
		ui.busy = true;
		resolveCode(code).then(function (ans) {
			ui.busy = false;
			if (!ans.found) { buzz(120); ui.result = null; say(ans.offline ? T.not_found_offline : T.not_found, true); render(); return; }
			beep(); buzz();
			if (ui.view === "work") return takeInWork(ans);
			ui.result = ans; say(""); render();
		}).catch(function (e) { ui.busy = false; say(e.message || T.error_generic, true); });
	}
	function takeInWork(ans) {
		var kind = ui.kind, s = stateFor(kind);
		if (ans.source === "warehouse" && ans.warehouse) {
			var field = kind === "Issue" ? "source" : kind === "Transfer" && !s.source ? "source" : "target";
			C.setWarehouse(s, field, ans.warehouse); changed(kind); say(fmt(T.wh_set, ans.warehouse)); return;
		}
		if (ans.source !== "item" || !ans.item) { ui.result = ans; render(); return; }   // anything else is shown, not added
		if (ans.item.disabled) { say(T.disabled_item, true); return; }
		if (ans.item.serial || ans.item.batch) { say(T.blocked_item, true); return; }
		C.addScan(s, ans.item, 1); changed(kind); say(fmt(T.added, ans.item.item_name));
	}

	/* ------------------------------------------------------------------ camera */
	function openCamera() {
		if (!window.isSecureContext || !window.BarcodeDetector || !navigator.mediaDevices) { say(T.camera_unavailable, true); return; }
		var video = el("video", { playsinline: true, muted: true, "class": "lxs-video" }), stop = false, stream = null;
		var layer = el("div", { "class": "lxs-layer" }, [video, btn(T.camera_close, "lxs-secondary", close)]);
		document.body.appendChild(layer);
		function close() { stop = true; if (stream) stream.getTracks().forEach(function (t) { t.stop(); }); layer.remove(); focusInput(); }
		var det = new window.BarcodeDetector();
		navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } }).then(function (s) {
			stream = s; video.srcObject = s; video.play();
			(function tick() {
				if (stop) return;
				det.detect(video).then(function (codes) {
					if (codes && codes.length) { close(); handleCode(codes[0].rawValue); } else setTimeout(tick, 250);
				}).catch(function () { setTimeout(tick, 400); });
			})();
		}).catch(function () { close(); say(T.camera_denied, true); });
	}

	/* ------------------------------------------------------------------ offline preparation */
	function prepareOffline() {
		if (!ui.online) { say(T.need_online, true); return; }
		ui.offlineMsg = T.offline_working; render();
		api("offline_index").then(function (res) {
			index = res; store.set("index", res);
			whs = res.warehouses || whs;
			ui.offlineMsg = fmt(T.offline_ready, res.index.items.length) + (res.index.truncated ? " — " + fmt(T.offline_truncated, res.index.items.length) : "");
			render();
		}).catch(function (e) { ui.offlineMsg = ""; say(e.message, true); render(); });
	}

	/* ------------------------------------------------------------------ actions */
	function finish() {
		var kind = ui.kind, s = work[kind];
		if (!ui.online) { say(T.need_online, true); return; }
		ui.busy = true; render();
		push(kind).then(function () {
			if (C.isDirty(s)) throw new Error(T.error_generic);
			return api("get_session", { kind: kind });
		}).then(function (server) {
			if (!server) throw new Error(T.gone);
			return api("finish_session", { name: server.name }, true);
		}).then(function (res) {
			ui.busy = false; ui.drafted = res; work[kind] = C.newState(kind); store.del("work:" + kind); beep(); render();
		}).catch(function (e) { ui.busy = false; say(e.message || T.error_generic, true); render(); });
	}
	function discard() {
		if (!window.confirm(T.discard_confirm)) return;
		var kind = ui.kind, go = function () { work[kind] = C.newState(kind); store.del("work:" + kind); ui.view = "home"; render(); };
		if (!ui.online) { go(); return; }
		api("get_session", { kind: kind }).then(function (server) { return server ? api("cancel_session", { name: server.name }, true) : null; })
			.then(go).catch(function (e) { say(e.message, true); });
	}
	function logout() {
		if (unsyncedCount() && !window.confirm(T.logout_unsynced)) return;
		var go = function () { window.location.href = "/login"; };
		try { store.del("index"); } catch (e) { /* nothing stored */ }
		fetch("/api/method/logout", { method: "POST", credentials: "same-origin", headers: { "X-Frappe-CSRF-Token": csrf() } }).then(go, go);
	}
	function resolveConflict(choice) {
		var c = ui.conflict; ui.conflict = null;
		work[c.kind] = C.resolveConflict(stateFor(c.kind), c.server, choice);
		persist(c.kind); render(); if (choice === "device") push(c.kind);
	}

	/* ------------------------------------------------------------------ views */
	function slug(doctype) { return String(doctype).toLowerCase().replace(/ /g, "-"); }
	function deskLink(doctype, name) { return "/desk/" + slug(doctype) + "/" + encodeURIComponent(name); }
	function focusInput() { var i = document.getElementById("lxs-code"); if (i) i.focus(); }

	function statusBar() {
		var n = unsyncedCount();
		return el("div", { "class": "lxs-status " + (ui.online ? "on" : "off"), role: "status" }, [
			el("span", { text: ui.online ? T.status_online : T.status_offline }),
			n ? el("b", { text: fmt(T.status_unsynced, n) }) : null
		]);
	}
	function scanBox() {
		var input = el("input", { id: "lxs-code", type: "text", autocomplete: "off", autocapitalize: "off", spellcheck: "false", "aria-label": T.scan_placeholder,
			placeholder: T.scan_placeholder, inputmode: ui.keyboard ? "text" : "none", "class": "lxs-input",
			onkeydown: function (e) { if (e.key === "Enter") { e.preventDefault(); var v = input.value; input.value = ""; handleCode(v); } } });
		var row = el("div", { "class": "lxs-scanrow" }, [input]);
		if (boot.settings.camera) row.appendChild(btn(T.camera, "lxs-secondary", openCamera));
		row.appendChild(btn(T.keyboard, "lxs-secondary", function () { ui.keyboard = !ui.keyboard; input.setAttribute("inputmode", ui.keyboard ? "text" : "none"); input.focus(); }));
		return row;
	}
	function noteEl() { return el("p", { id: "lxs-note", "class": "lxs-note" + (ui.noteBad ? " bad" : ""), role: "status", text: ui.note }); }
	function paintNote() { var n = document.getElementById("lxs-note"); if (n) { n.textContent = ui.note; n.className = "lxs-note" + (ui.noteBad ? " bad" : ""); } }

	function resultCard() {
		var r = ui.result;
		if (!r) return null;
		var rows = (r.lines || []).map(function (l) { return el("li", {}, [l.label ? el("span", { text: l.label }) : null, el("b", { text: l.value })]); });
		var acts = [];
		if (r.item && boot.settings.labels) acts.push(el("a", { "class": "lxs-btn lxs-secondary", target: "_blank", rel: "noopener",
			href: "/item-labels?items=" + encodeURIComponent(r.item.item_code) + "&copies=1&price=0", text: T.print_label }));
		if (r.open && ui.online) acts.push(el("a", { "class": "lxs-btn lxs-secondary", href: deskLink(r.open.doctype, r.open.name), target: "_blank", rel: "noopener", text: T.open_in_erp }));
		return el("section", { "class": "lxs-card" }, [el("h2", { text: r.title }), el("ul", { "class": "lxs-lines" }, rows), acts.length ? el("div", { "class": "lxs-actions" }, acts) : null]);
	}

	function homeView() {
		var art = el("div", { "class": "lxs-art", "aria-hidden": "true" }, [el("div", { "class": "lxs-bars" }), el("div", { "class": "lxs-laser" })]);
		return [
			el("header", { "class": "lxs-bar" }, [el("h1", { text: T.title }), btn(T.logout, "lxs-secondary lxs-small", logout)]),
			statusBar(), scanBox(), noteEl(),
			ui.result ? resultCard() : el("div", { "class": "lxs-hero" }, [art, el("p", { "class": "lxs-caption", text: T.scan_caption }),
				el("ul", { "class": "lxs-hints" }, [T.hint_item, T.hint_doc, T.hint_wh, T.hint_other].map(function (t) { return el("li", { text: t }); }))]),
			ui.offlineMsg ? el("p", { "class": "lxs-note", role: "status", text: ui.offlineMsg }) : null,
			el("footer", { "class": "lxs-foot" }, [
				btn(T.operations, "lxs-primary", function () { ui.view = "ops"; ui.result = null; say(""); render(); }),
				btn(T.inventory_count, "lxs-secondary", function () { ui.result = null; openWork("Count"); }),
				btn(T.prepare_offline, "lxs-link", prepareOffline)
			])
		];
	}
	function opsView() {
		return [
			el("header", { "class": "lxs-bar" }, [btn(T.back, "lxs-secondary lxs-small", function () { ui.view = "home"; render(); }), el("h1", { text: T.operations })]),
			statusBar(),
			el("div", { "class": "lxs-choices" }, KINDS.map(function (k) { return btn(kindLabel(k), "lxs-primary lxs-big", function () { openWork(k); }); }))
		];
	}
	function whSelect(kind, field, label) {
		var s = stateFor(kind), id = "lxs-wh-" + field;
		var sel = el("select", { id: id, "class": "lxs-select", onchange: function () { C.setWarehouse(stateFor(kind), field, sel.value); changed(kind); } },
			[el("option", { value: "", text: T.choose_wh })].concat(whs.map(function (w) { return el("option", { value: w.name, text: w.name, selected: w.name === s[field] }); })));
		if (s[field] && !whs.some(function (w) { return w.name === s[field]; })) sel.appendChild(el("option", { value: s[field], text: s[field], selected: true }));
		return el("div", { "class": "lxs-field" }, [el("label", { "for": id, text: label }), sel]);
	}
	function lineRow(kind, l) {
		var qty = el("input", { type: "number", inputmode: "decimal", min: "0", step: "any", value: String(l.qty), "class": "lxs-qty", "aria-label": T.qty,
			onchange: function () { try { C.setQty(stateFor(kind), l.item_code, qty.value); changed(kind); } catch (e) { qty.value = String(l.qty); } } });
		return el("li", { "class": "lxs-line" }, [
			el("div", { "class": "lxs-name" }, [el("b", { text: l.item_name || l.item_code }), el("span", { text: l.item_code + (l.uom ? " · " + l.uom : "") })]),
			el("div", { "class": "lxs-qtybox" }, [
				btn("−", "lxs-secondary lxs-round", function () { C.setQty(stateFor(kind), l.item_code, Math.max(0, Number(l.qty) - 1)); changed(kind); }, { "aria-label": T.minus }),
				qty,
				btn("+", "lxs-secondary lxs-round", function () { C.setQty(stateFor(kind), l.item_code, Number(l.qty) + 1); changed(kind); }, { "aria-label": T.plus }),
				btn("×", "lxs-secondary lxs-round", function () { C.removeLine(stateFor(kind), l.item_code); changed(kind); }, { "aria-label": T.remove })
			])
		]);
	}
	function workView() {
		var kind = ui.kind, s = stateFor(kind);
		var body = [el("header", { "class": "lxs-bar" }, [btn(T.back, "lxs-secondary lxs-small", function () { ui.view = kind === "Count" ? "home" : "ops"; render(); }), el("h1", { text: kindLabel(kind) })]), statusBar()];
		if (ui.drafted) {
			body.push(el("section", { "class": "lxs-card" }, [el("h2", { text: fmt(T.draft_created, ui.drafted.name) }),
				el("div", { "class": "lxs-actions" }, [el("a", { "class": "lxs-btn lxs-primary", href: deskLink(ui.drafted.doctype, ui.drafted.name), target: "_blank", rel: "noopener", text: T.open_draft }),
					btn(T.back, "lxs-secondary", function () { ui.view = "home"; ui.drafted = null; render(); })])]));
			return body;
		}
		if (kind === "Issue" || kind === "Transfer") body.push(whSelect(kind, "source", T.from_wh));
		if (kind === "Receive" || kind === "Transfer") body.push(whSelect(kind, "target", T.to_wh));
		if (kind === "Count") body.push(whSelect(kind, "target", T.wh));
		body.push(scanBox(), noteEl());
		if (ui.result) body.push(resultCard());
		body.push(el("p", { "class": "lxs-total", text: fmt(T.n_items, s.lines.length) + (C.isDirty(s) ? " · " + fmt(T.status_unsynced, 1) : "") }));
		body.push(s.lines.length ? el("ul", { "class": "lxs-linelist" }, s.lines.map(function (l) { return lineRow(kind, l); })) : el("p", { "class": "lxs-empty", text: T.nothing_yet }));
		body.push(el("footer", { "class": "lxs-foot" }, [
			btn(T.create_draft, "lxs-primary", finish, { disabled: !s.lines.length || ui.busy }),
			!ui.online ? el("p", { "class": "lxs-note", text: T.need_online }) : null,
			btn(T.discard, "lxs-link", discard)
		]));
		return body;
	}
	function conflictView() {
		return el("div", { "class": "lxs-layer", role: "alertdialog", "aria-label": T.conflict_title }, [el("section", { "class": "lxs-card" }, [
			el("h2", { text: T.conflict_title }),
			el("div", { "class": "lxs-actions" }, [btn(T.conflict_server, "lxs-primary", function () { resolveConflict("server"); }), btn(T.conflict_mine, "lxs-secondary", function () { resolveConflict("device"); })])])]);
	}

	function render() {
		var box = document.getElementById("lxs-code"), typed = box ? box.value : "";
		var active = document.activeElement && document.activeElement.id, keep = active === "lxs-code";
		var pieces = ui.view === "ops" ? opsView() : ui.view === "work" ? workView() : homeView();
		root.textContent = "";
		pieces.forEach(function (p) { if (p) root.appendChild(p); });
		if (ui.conflict) root.appendChild(conflictView());
		var again = document.getElementById("lxs-code");
		if (again && typed) again.value = typed;
		if (keep || ui.view === "home" || ui.view === "work") focusInput();
	}

	/* ------------------------------------------------------------------ start */
	function start() {
		render();
		store.get("index").then(function (saved) { if (saved) { index = saved; whs = saved.warehouses || whs; } });
		Promise.all(KINDS.concat(["Count"]).map(function (k) { return store.get("work:" + k).then(function (s) { if (s && s.kind === k) work[k] = s; }); })).then(function () {
			render(); if (ui.online) syncAll();
		});
		if (ui.online) api("warehouses").then(function (list) { whs = list; render(); }).catch(function () { /* the offline copy of the list is used */ });
	}
	start();
})();
