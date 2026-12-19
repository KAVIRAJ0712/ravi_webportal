"""The products pages (/shop and /shop/<product>) are gone: every product is on the home page, in
its Item Group's section, and hooks.website_redirects sends the old URLs there. Their exports left
builder_files with this change, so Builder will not import them again."""

import frappe

ROUTES = ("shop", "shop/:product")


def execute():
	for name in frappe.get_all(
		"Builder Page", filters={"route": ("in", ROUTES), "app": "ravi_webportal"}, pluck="name"
	):
		frappe.delete_doc("Builder Page", name, ignore_permissions=True, force=True)
