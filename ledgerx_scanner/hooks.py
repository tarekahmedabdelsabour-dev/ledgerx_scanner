from ledgerx_scanner import __version__ as app_version  # noqa: F401

app_name = "ledgerx_scanner"
app_title = "LedgerX Scanner"
app_publisher = "LedgerX"
app_description = "A mobile scanner page for the whole LedgerX suite: item lookup, receive, issue and transfer drafts, inventory count, handlers for other modules and an offline queue"
app_email = "hello@ledgerx.local"
app_license = "mit"

required_apps = ["erpnext"]

add_to_apps_screen = [
	{
		"name": "ledgerx_scanner",
		"logo": "/assets/ledgerx/images/apps/scanner.svg",
		"title": "Scanner",
		"route": "/desk/scanner",
		"has_permission": "ledgerx_scanner.install.check_app_permission",
	}
]

after_install = "ledgerx_scanner.install.after_install"
after_migrate = "ledgerx_scanner.install.after_migrate"

app_include_icons = ["/assets/ledgerx_scanner/icons/module-icons.svg"]

# Other apps add a recogniser the same way:   ledgerx_scan_handlers = ["their_app.scan.handle"]
# and the function takes the scanned text and returns None or {kind, title, lines, open}.
