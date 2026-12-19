"""Field specs for every Scanner DocType. See gen.py."""


def F(fieldname, ftype, label, **o):
	return ("F", fieldname, ftype, label, o)


def S(label="", **o):
	return ("S", label, o)


def C(**o):
	return ("C", o)


DOCTYPES = []
EXTRA_STRINGS = []

KINDS = "Receive\nIssue\nTransfer\nCount"
SESSION_STATUS = "Open\nDone\nCancelled"

DOCTYPES.append(dict(
	name="LedgerX Scan Line", istable=True,
	fields=[
		F("item_code", "Link", "Item", options="Item", reqd=1, in_list_view=1),
		F("item_name", "Data", "Item Name", read_only=1, fetch_from="item_code.item_name", in_list_view=1),
		F("uom", "Link", "Unit", options="UOM", read_only=1, in_list_view=1),
		F("qty", "Float", "Quantity", reqd=1, in_list_view=1),
	],
))

DOCTYPES.append(dict(
	name="LedgerX Scan Session", autoname="format:SCN-{YYYY}-{#####}", icon="fa fa-barcode",
	search_fields="kind,status", perms="session",
	fields=[
		F("kind", "Select", "Operation", reqd=1, set_only_once=1, in_list_view=1, in_standard_filter=1, options=KINDS),
		F("status", "Select", "Status", read_only=1, default="Open", in_list_view=1, in_standard_filter=1, options=SESSION_STATUS, no_copy=1),
		C(),
		F("source_warehouse", "Link", "From Warehouse", options="Warehouse"),
		F("target_warehouse", "Link", "To Warehouse", options="Warehouse", description="For a count: the warehouse being counted."),
		S("Lines", name="lines_section"),
		F("lines", "Table", "Counted Items", options="LedgerX Scan Line"),
		S("Result", name="result_section", collapsible=1),
		F("created_doctype", "Data", "Created Document Type", read_only=1, no_copy=1),
		F("created_name", "Dynamic Link", "Created Document", options="created_doctype", read_only=1, no_copy=1),
		F("finished_on", "Datetime", "Finished On", read_only=1, no_copy=1),
		F("rev", "Int", "Revision", read_only=1, no_copy=1, description="Goes up on every save from a device. An older save never replaces a newer one."),
	],
))

DOCTYPES.append(dict(
	name="Scanner Openable Document", istable=True,
	fields=[F("document_type", "Link", "Document Type", options="DocType", reqd=1, in_list_view=1)],
))

DOCTYPES.append(dict(
	name="Scanner Settings", single=True, perms="settings", icon="fa fa-cog",
	fields=[
		F("camera_enabled", "Check", "Show the Camera Button", default="1", description="The camera only opens on a secure connection (https) or on localhost."),
		F("sound_enabled", "Check", "Beep After a Scan", default="1"),
		S("Documents", name="documents_section"),
		F("openable_documents", "Table", "Documents a Scan Can Open", options="Scanner Openable Document", description="A scanned document name that belongs to one of these types shows its status and a link."),
		F("documents_seeded", "Check", "Documents List Was Filled", hidden=1, read_only=1),
	],
))

EXTRA_STRINGS += [
	"Receive", "Issue", "Transfer", "Count", "Open", "Done", "Cancelled",
]
