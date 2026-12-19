import frappe
from frappe import _

from ravi_webportal.shop.catalog import Catalog


def item_codes(user: str) -> list[str]:
	"""Saved item codes, most recent first."""
	if not user or user == "Guest":
		return []
	return frappe.get_all(
		"Ravi Wishlist Item", filters={"user": user}, pluck="item_code", order_by="creation desc"
	)


def products(user: str, catalog: Catalog | None = None) -> list[dict]:
	"""Saved products that can still be ordered, most recent first (each card on the home page is
	one orderable Item, so a product with sizes is saved size by size)."""
	codes = item_codes(user)
	return (catalog or Catalog()).products_for_codes(codes) if codes else []


def toggle(user: str, item_code: str) -> dict:
	existing = frappe.db.get_value("Ravi Wishlist Item", {"user": user, "item_code": item_code})
	if existing:
		frappe.delete_doc("Ravi Wishlist Item", existing, ignore_permissions=True)
	else:
		if not Catalog().cart_line_item(item_code):
			frappe.throw(_("This product is not available."))
		frappe.get_doc({"doctype": "Ravi Wishlist Item", "user": user, "item_code": item_code}).insert(
			ignore_permissions=True
		)
	return {"in_wishlist": not existing, "count": frappe.db.count("Ravi Wishlist Item", {"user": user})}
