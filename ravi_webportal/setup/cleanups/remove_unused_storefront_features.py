"""Remove what the distributor portal no longer uses: online payment, the old checkout page, guest
carts and self-registration. Their database records are removed here because deleting the code
does not remove them from sites where the app was already installed."""

import frappe

SALES_ORDER_FIELDS = (
	"ravi_payment_method",
	"ravi_payment_status",
	"ravi_column_website",
	"ravi_razorpay_order_id",
	"ravi_razorpay_payment_id",
)
SETTINGS_FIELDS = (
	"submit_orders",
	"enable_cod",
	"cod_mode_of_payment",
	"enable_online_payment",
	"razorpay_key_id",
	"razorpay_key_secret",
	"razorpay_mode_of_payment",
	"razorpay_webhook_secret",
	"allow_registration",
)
CHECKOUT_ROUTE = "checkout"
CHECKOUT_SCRIPT = "Ravi Checkout JS"


def execute():
	for fieldname in SALES_ORDER_FIELDS:
		frappe.delete_doc("Custom Field", f"Sales Order-{fieldname}", ignore_missing=True, force=True)
	frappe.db.delete("Singles", {"doctype": "Ravi Portal Settings", "field": ("in", SETTINGS_FIELDS)})
	frappe.db.delete("__Auth", {"doctype": "Ravi Portal Settings", "fieldname": ("in", SETTINGS_FIELDS)})
	delete_carts_without_owner()
	for page in frappe.get_all("Builder Page", filters={"route": CHECKOUT_ROUTE}, pluck="name"):
		frappe.delete_doc("Builder Page", page, ignore_missing=True, force=True)
	frappe.delete_doc("Builder Client Script", CHECKOUT_SCRIPT, ignore_missing=True, force=True)
	turn_on_safety_stock_rule()
	frappe.clear_cache(doctype="Ravi Portal Settings")


def turn_on_safety_stock_rule():
	"""A new field of a settings page has no stored value until the page is saved, and an unstored
	tick reads as off. The portal's Safety Stock rule starts on, as its default says."""
	stored = frappe.db.sql(
		"select 1 from `tabSingles` where doctype = 'Ravi Portal Settings' and field = 'require_safety_stock'"
	)
	if not stored:
		frappe.db.set_single_value("Ravi Portal Settings", "require_safety_stock", 1)


def delete_carts_without_owner():
	"""Guest carts, and guest carts already merged into an account, can no longer be reached."""
	names = frappe.get_all(
		"Ravi Cart",
		or_filters={"user": ("is", "not set"), "status": ("not in", ("Open", "Ordered"))},
		pluck="name",
	)
	if names:
		frappe.db.delete("Ravi Cart Item", {"parenttype": "Ravi Cart", "parent": ("in", names)})
		frappe.db.delete("Ravi Cart", {"name": ("in", names)})
