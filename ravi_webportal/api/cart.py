import frappe
from frappe.rate_limiter import rate_limit

from ravi_webportal.shop import cart


@frappe.whitelist(allow_guest=True, methods=["GET"])
def get_cart() -> dict:
	return cart.CartView(cart.get_cart()).as_dict()


@frappe.whitelist(allow_guest=True, methods=["GET"])
def get_quantities() -> dict:
	return cart.cart_quantities()


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=600, seconds=60 * 60, user_based=True, ip_based=False)
def set_quantities(quantities) -> dict:
	return cart.set_quantities(quantities)


@frappe.whitelist(methods=["POST"])
def clear_cart() -> dict:
	return cart.clear()
