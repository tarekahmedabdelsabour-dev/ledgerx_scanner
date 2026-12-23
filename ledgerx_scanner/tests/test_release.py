import ast
import csv
import os
import re

PKG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _src(*p):
	return open(os.path.join(PKG, *p), encoding="utf-8").read()


def _fns():
	tree = ast.parse(_src("api.py"))
	return [n for n in tree.body if isinstance(n, ast.FunctionDef)]


def _decorated(fn):
	return [ast.unparse(d) for d in fn.decorator_list]


def test_every_endpoint_checks_the_role():
	for fn in _fns():
		if any("whitelist" in d for d in _decorated(fn)):
			assert "_need()" in ast.unparse(fn), fn.name


def test_every_write_endpoint_is_post():
	for fn in _fns():
		if fn.name in ("save_session", "finish_session", "cancel_session"):
			assert any("POST" in d for d in _decorated(fn)), fn.name


def test_read_endpoints_are_not_post():
	for fn in _fns():
		if fn.name in ("scan", "warehouses", "offline_index", "get_session", "ping"):
			assert not any("POST" in d for d in _decorated(fn)), fn.name


def test_drafts_only_and_no_permission_bypass():
	src = _src("api.py")
	assert "ignore_permissions" not in src
	assert ".submit(" not in src and "docstatus = 1" not in src


def test_the_page_never_uses_innerhtml_or_eval():
	js = re.sub(r"/\*.*?\*/|//[^\n]*", "", _src("public", "js", "scanner.js"), flags=re.S)
	assert "innerHTML" not in js and "eval(" not in js and "document.write" not in js


def test_ui_keys_used_exist():
	js = _src("public", "js", "scanner.js")
	used = set(re.findall(r"\bT\.([a-zA-Z_]+)", js))
	keys = set(re.findall(r'^\t"([a-zA-Z_]+)":', _src("ui_text.py"), re.M))
	assert used <= keys, sorted(used - keys)


def test_every_text_has_arabic():
	have = {r[0] for r in csv.reader(open(os.path.join(PKG, "translations", "ar.csv"), encoding="utf-8")) if r}
	src = _src("ui_text.py")
	texts = re.findall(r'^\t"[a-zA-Z_]+": "(.*)",$', src, re.M)
	assert texts
	missing = [t for t in texts if t.replace('\\"', '"') not in have]
	assert not missing, missing
	api = re.findall(r'_\("([^"]+)"\)', _src("api.py")) + list(ast.literal_eval(
		re.search(r"PROBLEM_TEXT = (\{.*?\n\})", _src("engine", "session.py"), re.S).group(1)).values())
	assert [t for t in api if t not in have] == []


def test_page_escapes_and_needs_login():
	html = _src("www", "scanner.html")
	assert "boot_json | safe" in html
	py = _src("www", "scanner.py")
	assert "/login" in py and "no_cache" in py and "<" in py


def test_sync_is_compare_and_swap_and_sessions_are_read_with_locks():
	src = _src("api.py")
	save = ast.unparse(next(f for f in _fns() if f.name == "save_session"))
	assert "session.accept(" in save and "base" in save and "'gone'" in save and "'stale'" in save
	assert "snap.get('rev')" not in save                      # the device's own edit counter never decides anything
	assert "for_update=True" in src and "for_update=for_update" in src
	for name in ("finish_session", "cancel_session"):
		assert "_locked_session(" in ast.unparse(next(f for f in _fns() if f.name == name))


def test_built_in_answers_come_before_module_handlers():
	handlers = ast.unparse(next(f for f in _fns() if f.name == "_handlers"))
	assert handlers.index("'item'") < handlers.index("ledgerx_scan_handlers")


def test_item_names_are_stored_spellings_and_stock_needs_bin_permission():
	src = _src("api.py")
	assert "_item_flags" not in src and "_lookup(" in src
	assert 'has_permission("Bin", "read")' in src


def test_label_button_only_when_the_core_app_is_installed():
	assert '"labels"' in _src("www", "scanner.py") and "get_installed_apps" in _src("www", "scanner.py")
	assert "boot.settings.labels" in _src("public", "js", "scanner.js")


def test_pushes_are_serialized_and_gone_sessions_are_dropped():
	js = _src("public", "js", "scanner.js")
	assert "inflight[kind]" in js and 'res.status === "gone"' in js and 'api("ping")' in js


def test_every_role_the_page_lets_in_can_save_its_own_session():
	import json
	doc = json.load(open(os.path.join(PKG, "scanner", "doctype", "ledgerx_scan_session", "ledgerx_scan_session.json"), encoding="utf-8"))
	by_role = {p["role"]: p for p in doc["permissions"]}
	for role in ("Scanner User", "Stock User", "Stock Manager"):
		p = by_role[role]
		assert p.get("create") and p.get("write") and p.get("read") and p.get("if_owner"), role


def test_every_module_folder_is_a_real_package():
	"""Frappe imports `<app>.<module_folder>` and reads its __file__ while syncing; a folder
	without __init__.py is a namespace package whose __file__ is None, and install-app dies
	with `expected str, bytes or os.PathLike object, not NoneType`."""
	modules = [m.strip() for m in _src("modules.txt").splitlines() if m.strip()]
	assert modules
	for m in modules:
		folder = m.lower().replace(" ", "_")
		assert os.path.isfile(os.path.join(PKG, folder, "__init__.py")), folder
