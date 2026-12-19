import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.utils.nestedset import get_root_of

from ravi_webportal.setup import take_over
from ravi_webportal.setup.custom_fields import CUSTOM_FIELDS

HOME_ROUTE = "dealer"
# the portal's home before it moved to /dealer, beside the Ravi Products website
OLD_HOME_ROUTE = "home"


def before_install():
	# a site that had the portal under rp_vintrosys or ravi_products keeps its records and data
	frappe.flags.ravi_webportal_took_over = take_over.take_over()


def after_install():
	create_custom_fields(CUSTOM_FIELDS, update=True)
	set_default_settings()
	set_customer_home_page()
	if frappe.flags.ravi_webportal_took_over:
		take_over.finish()


def after_migrate():
	create_custom_fields(CUSTOM_FIELDS, update=True)


def set_default_settings():
	company = frappe.defaults.get_global_default("company") or frappe.db.get_value("Company", {}, "name")
	if not company:
		return
	settings = frappe.get_single("Ravi Portal Settings")
	defaults = {
		"company": company,
		"warehouse": preferred_warehouse(company),
		# staff narrow it to the group that holds the products, Finished Goods say
		"root_item_group": get_root_of("Item Group"),
	}
	for field, value in defaults.items():
		if value and not settings.get(field):
			settings.set(field, value)
	settings.flags.ignore_mandatory = True
	settings.save(ignore_permissions=True)


def single_value(doctype: str, fieldname: str):
	"""Single-doctype fields move between versions; a missing one is just no default."""
	if not frappe.get_meta(doctype).has_field(fieldname):
		return None
	return frappe.db.get_single_value(doctype, fieldname)


def preferred_warehouse(company: str) -> str | None:
	abbr = frappe.get_cached_value("Company", company, "abbr")
	for name in (
		single_value("Stock Settings", "default_warehouse"),
		f"Finished Goods - {abbr}",
		f"Stores - {abbr}",
	):
		if name and frappe.db.get_value("Warehouse", {"name": name, "company": company}):
			return name
	return frappe.db.get_value("Warehouse", {"company": company, "is_group": 0}, "name")


def set_customer_home_page():
	"""Logged-in distributors land on the portal, not on another portal's home page."""
	if not frappe.db.exists("Role", "Customer"):
		return
	if frappe.db.get_value("Role", "Customer", "home_page") in (None, "", OLD_HOME_ROUTE):
		frappe.db.set_value("Role", "Customer", "home_page", HOME_ROUTE)
