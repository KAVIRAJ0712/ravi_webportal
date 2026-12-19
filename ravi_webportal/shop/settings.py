import frappe
from frappe.utils import cint

DEFAULT_PRODUCTS_PER_GROUP = 8


def get_settings():
	return frappe.get_cached_doc("Ravi Portal Settings")


def get_currency(settings=None) -> str:
	"""The portal's currency: the company's. Each distributor's price list must be in it."""
	settings = settings or get_settings()
	return frappe.get_cached_value("Company", settings.company, "default_currency")


def products_per_group(settings=None) -> int:
	"""Cards a home page section shows before its View All button."""
	return cint((settings or get_settings()).products_per_group) or DEFAULT_PRODUCTS_PER_GROUP
