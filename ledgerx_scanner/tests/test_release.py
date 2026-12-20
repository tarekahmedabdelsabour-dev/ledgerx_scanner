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
		if fn.name in ("scan", "warehouses", "offline_index", "get_session"):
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
