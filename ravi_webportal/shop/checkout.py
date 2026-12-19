import re

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt

from ravi_webportal.shop.addresses import list_addresses
from ravi_webportal.shop.cart import CartView, get_cart, lock_cart
from ravi_webportal.shop.catalog import Catalog
from ravi_webportal.shop.customer import ensure_contact, require_customer, require_distributor
from ravi_webportal.shop.orders import make_sales_order, order_detail, order_row, summarize_totals
from ravi_webportal.shop.settings import get_settings
from ravi_webportal.shop.utils import elevated, require_login

# the browser makes one id per Submit Order and sends it again on a retry
REQUEST_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")
SAVE_ATTEMPTS = 3


class PricesChangedError(frappe.ValidationError):
	pass


def submit_draft_order(request_id: str, expected_total=None) -> dict:
	"""Turn the distributor's cart into a draft Sales Order (docstatus 0) for the team to confirm.

	Only the request id and the total the distributor saw come from the browser. The customer,
	items, prices, taxes and totals are all worked out here again. The same request id sent again
	(a retry after a network failure, a double click) returns the order it already created.
	"""
	user = require_login()
	request_id = clean_request_id(request_id)
	for attempt in range(SAVE_ATTEMPTS):
		try:
			return create_draft_order(user, request_id, expected_total)
		except frappe.TimestampMismatchError, frappe.QueryDeadlockError:
			# a quantity change from another tab landed first: start again from the saved cart
			if attempt == SAVE_ATTEMPTS - 1:
				raise
			frappe.db.rollback()


def clean_request_id(request_id) -> str:
	request_id = cstr(request_id).strip()
	if not REQUEST_ID.match(request_id):
		frappe.throw(_("Please reload the page and submit the order again."))
	return request_id


def create_draft_order(user: str, request_id: str, expected_total) -> dict:
	lock_cart(user)
	customer = require_customer(user)
	existing = frappe.db.get_value(
		"Ravi Cart", {"user": user, "submission_id": request_id}, "sales_order", for_update=True
	)
	if existing:
		return submitted(existing)
	check_customer(customer)
	distributor = require_distributor(user)
	cart = get_cart(for_update=True)
	view = CartView(cart, Catalog(distributor))
	if not view.lines:
		frappe.throw(_("Your cart is empty."))
	if not view.can_checkout:
		frappe.throw(_("Some items in your cart need attention before you can submit the order."))
	reviewed = view.totals()["grand_total"]
	check_total(reviewed, expected_total)

	so = make_sales_order(
		view.order_lines(), distributor, default_address(customer), ensure_contact(user, customer)
	)
	if so.flags.unpriced_rows:
		raise_prices_changed()
	so.ravi_cart = cart.name
	so.flags.ignore_permissions = True
	with elevated():
		# saved as a draft only: the team reviews and submits it in Desk. Saving runs ERPNext's
		# pricing once more (price list, pricing rules, taxes), which must agree with the cart.
		so.insert()
	check_total(summarize_totals(so)["grand_total"], reviewed)
	cart.update({"status": "Ordered", "sales_order": so.name, "submission_id": request_id})
	cart.save(ignore_permissions=True)
	send_confirmation(so, user, get_settings())
	return submitted(so.name)


def check_customer(customer: str) -> None:
	disabled, frozen = frappe.db.get_value("Customer", customer, ["disabled", "is_frozen"])
	if cint(disabled) or cint(frozen):
		frappe.throw(
			_("Your distributor account is on hold, so orders can't be submitted. Please contact us."),
			frappe.PermissionError,
		)


def default_address(customer: str) -> str | None:
	addresses = list_addresses(customer)
	return addresses[0]["name"] if addresses else None


def check_total(total, expected_total) -> None:
	"""Stop when the cart no longer adds up to the total the distributor reviewed, for example
	because a price changed after the cart page was opened."""
	if expected_total in (None, ""):
		return
	if flt(expected_total, 2) != flt(total, 2):
		raise_prices_changed()


def raise_prices_changed():
	frappe.throw(
		_("Prices or quantities changed since you opened your cart. Please review the new total and submit again."),
		PricesChangedError,
	)


def submitted(name: str) -> dict:
	return order_row(frappe.get_doc("Sales Order", name))


def send_confirmation(so, user: str, settings) -> None:
	if not cint(settings.send_order_confirmation):
		return
	try:
		frappe.sendmail(
			recipients=[user],
			subject=_("Your Ravi Products order {0}").format(so.name),
			template="ravi_order_confirmation",
			args={"order": order_detail(so.name, so.customer), "customer_name": so.customer_name},
			reference_doctype="Sales Order",
			reference_name=so.name,
		)
	except Exception:
		frappe.log_error(f"Order confirmation email could not be queued for {so.name}")
