import frappe

MODULE = "Scanner"
ROLES = ("Scanner User",)
# the documents a scan may open until the owner changes the list in Scanner Settings
DEFAULT_DOCUMENTS = ("Stock Entry", "Delivery Note", "Purchase Receipt", "Stock Reconciliation", "Pick List", "Sales Invoice", "Purchase Invoice")


def check_app_permission():
	if frappe.session.user == "Administrator":
		return True
	return bool(set(frappe.get_roles()) & (set(ROLES) | {"System Manager", "Stock User", "Stock Manager"}))


def ensure_modules():
	if not frappe.db.exists("Module Def", MODULE):
		frappe.get_doc({"doctype": "Module Def", "module_name": MODULE, "app_name": "ledgerx_scanner"}).insert(ignore_permissions=True)


def ensure_roles():
	for role in ROLES:
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(ignore_permissions=True)


def ensure_default_documents():
	"""Fills the list once, never again: after that it is the owner's list, even when they empty it on purpose."""
	if frappe.db.get_single_value("Scanner Settings", "documents_seeded"):
		return
	doc = frappe.get_single("Scanner Settings")
	if not doc.openable_documents:
		for name in DEFAULT_DOCUMENTS:
			if frappe.db.exists("DocType", name):
				doc.append("openable_documents", {"document_type": name})
	doc.documents_seeded = 1
	doc.flags.ignore_permissions = True
	doc.save()


def _run(fn):
	"""One failing step must never abort install/migrate: log it and continue."""
	try:
		fn()
		frappe.db.commit()
	except Exception:
		frappe.db.rollback()
		frappe.log_error(title=f"ledgerx_scanner install step failed: {getattr(fn, '__name__', fn)}")


STEPS = [ensure_modules, ensure_roles, ensure_default_documents]


def after_install():
	for s in STEPS:
		_run(s)


def after_migrate():
	for s in STEPS:
		_run(s)
