import json

import frappe
from frappe import _

from ledgerx_scanner import __version__
from ledgerx_scanner.api import ALLOWED_ROLES
from ledgerx_scanner.ui_text import ui_strings

no_cache = 1
sitemap = 0

RTL = ("ar", "he", "fa", "ur")


def _json_for_html(data):
	"""JSON that is safe inside a <script type="application/json"> block."""
	return json.dumps(data, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=/scanner"
		raise frappe.Redirect
	allowed = bool(set(frappe.get_roles()) & ALLOWED_ROLES)
	settings = {"camera": 1, "sound": 1, "labels": 0}
	if allowed:
		settings = {
			"camera": int(frappe.db.get_single_value("Scanner Settings", "camera_enabled") or 0),
			"sound": int(frappe.db.get_single_value("Scanner Settings", "sound_enabled") or 0),
			"labels": int("ledgerx" in frappe.get_installed_apps()),   # the label page belongs to the core app
		}
	lang = (frappe.local.lang or "en")[:2]
	context.allowed = allowed
	context.direction = "rtl" if lang in RTL else "ltr"
	context.version = __version__
	context.boot_json = _json_for_html({
		"user": frappe.session.user, "t": ui_strings(), "settings": settings, "dir": context.direction,
	})
	context.title = _("Barcode Scanner")
	context.no_header = 1
	context.no_breadcrumbs = 1
	context.show_sidebar = 0
