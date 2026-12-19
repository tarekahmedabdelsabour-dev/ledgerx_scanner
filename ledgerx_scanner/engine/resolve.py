"""What a scan returns (pure: no frappe).

Every installed app may answer a scanned code; a broken or untidy answer must never break the scan or
smuggle anything else onto the page. Whatever comes back is reduced to one fixed shape."""
import re

MAX_CODE = 140
MAX_TEXT = 200
MAX_LINES = 12

_KIND = re.compile(r"^[a-z][a-z0-9_]{0,19}$")


def clean_code(code):
	"""The scanned text without the line end a wand adds; "" when it is not usable."""
	if not isinstance(code, str):
		return ""
	code = code.strip()
	if not code or len(code) > MAX_CODE:
		return ""
	if any(ord(ch) < 32 or ord(ch) == 127 for ch in code):
		return ""
	return code


def _text(value):
	if isinstance(value, bool) or not isinstance(value, (str, int, float)):
		return ""
	return str(value).strip()[:MAX_TEXT]


def normalize(result):
	"""{kind, title, lines: [{label, value}], open: {doctype, name} | None}, or None when it is not an answer."""
	if not isinstance(result, dict):
		return None
	title = _text(result.get("title"))
	if not title:
		return None
	kind = result.get("kind")
	kind = kind if isinstance(kind, str) and _KIND.match(kind) else "info"
	lines = []
	for row in result.get("lines") or []:
		if not isinstance(row, dict):
			continue
		value = _text(row.get("value"))
		if value:
			lines.append({"label": _text(row.get("label")), "value": value})
		if len(lines) >= MAX_LINES:
			break
	target = result.get("open")
	opened = None
	if isinstance(target, dict):
		doctype, name = _text(target.get("doctype")), _text(target.get("name"))
		if doctype and name:
			opened = {"doctype": doctype, "name": name}
	return {"kind": kind, "title": title, "lines": lines, "open": opened}


def first_match(code, handlers, on_error=None):
	"""Runs (name, function) pairs in order and returns the first usable answer, tagged with who gave it."""
	for name, fn in handlers:
		try:
			answer = normalize(fn(code))
		except Exception as exc:  # a handler of another app must not take the scanner down
			if on_error:
				on_error(name, exc)
			continue
		if answer:
			answer["source"] = name
			return answer
	return None
