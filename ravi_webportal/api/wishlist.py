import frappe

from ravi_webportal.shop import wishlist
from ravi_webportal.shop.utils import require_login


@frappe.whitelist(allow_guest=True, methods=["GET"])
def get_wishlist_codes() -> list[str]:
	return wishlist.item_codes(frappe.session.user)


@frappe.whitelist(methods=["POST"])
def toggle(item_code: str) -> dict:
	return wishlist.toggle(require_login(), item_code)
