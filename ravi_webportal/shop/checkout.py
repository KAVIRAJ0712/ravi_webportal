import re

import frappe
from frappe import _
from frappe.model import no_value_fields
from frappe.utils import cint, cstr, escape_html, flt, getdate

from ravi_webportal.shop.cart import CartView, get_cart, lock_cart, not_editing
from ravi_webportal.shop.catalog import Catalog
from ravi_webportal.shop.customer import ensure_contact, require_customer, require_distributor
from ravi_webportal.shop.orders import (
	can_edit,
	edit_problem,
	make_sales_order,
	order_detail,
	order_row,
	summarize_totals,
)
from ravi_webportal.shop.settings import get_settings
from ravi_webportal.shop.utils import elevated, portal_url, require_login

# the browser makes one id per Submit Order and sends it again on a retry
REQUEST_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")
SAVE_ATTEMPTS = 3

# what the cart decides about an order. The rest of the draft (PO number, notes) is kept, and so are its
# addresses: the cart was priced for them (`orders.order_addresses`)
PRICED_FIELDS = (
	"customer_address",
	"shipping_address_name",
	"tax_category",
	"place_of_supply",
	"transaction_date",
	"selling_price_list",
	"currency",
	"price_list_currency",
	"conversion_rate",
	"plc_conversion_rate",
	"ignore_pricing_rule",
	"taxes_and_charges",
	"shipping_rule",
	"apply_discount_on",
	"additional_discount_percentage",
	"discount_amount",
)
PRICED_TABLES = ("items", "taxes")
# worked out again by ERPNext as the order is saved
DERIVED_TABLES = ("pricing_rules", "item_wise_tax_details", "packed_items", "payment_schedule")


class PricesChangedError(frappe.ValidationError):
	pass


def submit_draft_order(request_id: str, expected_total=None) -> dict:
	"""Turn the distributor's cart into a draft Sales Order (docstatus 0) for the team to confirm, or
	save it on the draft it is editing.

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
	draft = draft_in_cart(cart, customer)
	view = CartView(cart, Catalog(distributor))
	if not view.lines:
		frappe.throw(_("Your cart is empty."))
	if not view.can_checkout:
		frappe.throw(_("Some items in your cart need attention before you can submit the order."))
	reviewed = view.totals()["grand_total"]
	check_total(reviewed, expected_total)

	so = make_sales_order(
		view.order_lines(), distributor, ensure_contact(user, customer), cart.editing_order
	)
	if so.flags.unpriced_rows:
		raise_prices_changed()
	# saved as a draft only: the team reviews and submits it in Desk. Saving runs ERPNext's pricing
	# once more (price list, pricing rules, taxes), which must agree with the cart.
	if draft:
		changes = update_draft(draft, so, cart.name)
		so = draft
	else:
		so.ravi_cart = cart.name
		so.flags.ignore_permissions = True
		with elevated():
			so.insert()
	check_total(summarize_totals(so)["grand_total"], reviewed)
	cart.update({"status": "Ordered", "sales_order": so.name, "submission_id": request_id, **not_editing()})
	cart.save(ignore_permissions=True)
	if draft:
		note_change(so, user, changes)
	send_confirmation(so, user, get_settings(), updated=bool(draft))
	return submitted(so.name)


def check_customer(customer: str) -> None:
	disabled, frozen = frappe.db.get_value("Customer", customer, ["disabled", "is_frozen"])
	if cint(disabled) or cint(frozen):
		frappe.throw(
			_("Your distributor account is on hold, so orders can't be submitted. Please contact us."),
			frappe.PermissionError,
		)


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


def send_confirmation(so, user: str, settings, updated: bool = False) -> None:
	if not cint(settings.send_order_confirmation):
		return
	try:
		frappe.sendmail(
			recipients=[user],
			subject=(
				_("Your Ravi Products order {0} is updated") if updated else _("Your Ravi Products order {0}")
			).format(so.name),
			template="ravi_order_confirmation",
			args={
				"order": order_detail(so.name, so.customer),
				"customer_name": so.customer_name,
				"updated": updated,
			},
			reference_doctype="Sales Order",
			reference_name=so.name,
		)
	except Exception:
		frappe.log_error(f"Order confirmation email could not be queued for {so.name}")


# Editing a draft order from the portal: its items go back into the cart, and submitting the cart
# updates that order instead of placing a new one. The open cart names the order it is editing. The
# order itself changes only when the cart is submitted, so an edit left halfway loses nothing.


def start_editing(name: str, user: str, customer: str | None, cart_items: str | None = None) -> dict:
	"""Fill the cart with this draft's items. When the cart already holds something, the reply asks
	what to do with it, and `cart_items` brings the distributor's answer: "replace" drops those items,
	"add" puts them on this order too. A cart that is editing another order can only be replaced: its
	items belong to that order."""
	lock_cart(user)
	so = locked_order(name, customer)
	if not can_edit(so):
		frappe.throw(edit_problem(so))
	lines = cart_lines(so)
	cart = get_cart(create=True, for_update=True)
	if cart.items and cart_items != "replace":
		if cart.editing_order == so.name and not edit_problem(so, cart.editing_version):
			# already editing this order (or "add" sent twice): carry on with the cart as it is
			return {"confirm": False, "url": portal_url("cart")}
		if cart.editing_order or cart_items != "add":
			return {"confirm": True, "editing": cart.editing_order}
		# an item in both becomes one line with the two quantities added up (RaviCart.validate)
		lines += [{"item_code": row.item_code, "qty": row.qty} for row in cart.items]
	cart.set("items", lines)
	cart.update({"editing_order": so.name, "editing_version": cstr(so.modified)})
	cart.save(ignore_permissions=True)
	return {"confirm": False, "url": portal_url("cart")}


def locked_order(name: str, customer: str | None):
	"""The customer's order as it is now. Its row stays locked, so the team can't submit it meanwhile."""
	if not customer or frappe.db.get_value("Sales Order", name, "customer") != customer:
		frappe.throw(_("Order not found."), frappe.DoesNotExistError)
	return frappe.get_doc("Sales Order", name, for_update=True)


def cart_lines(so) -> list[dict]:
	"""The order's items as cart lines. The team may have put something on the draft that a cart can't
	hold (an item not sold here, another unit, half a kilo): editing would lose it, so they are asked."""
	items = Catalog().cart_line_items([row.item_code for row in so.items])
	lines = []
	for row in so.items:
		if row.is_free_item:
			# ERPNext adds it again with the rule that gave it
			continue
		item = items.get(row.item_code)
		if not item or row.uom != (item.sales_uom or item.stock_uom) or flt(row.qty) != cint(row.qty):
			frappe.throw(
				_("Order {0} has items that only our team can change. Please contact us.").format(so.name)
			)
		lines.append({"item_code": row.item_code, "qty": cint(row.qty)})
	return lines


def draft_in_cart(cart, customer: str):
	"""The draft this cart is editing, locked, or None when the cart is a new order."""
	if not (cart and cart.editing_order):
		return None
	so = locked_order(cart.editing_order, customer)
	if problem := edit_problem(so, cart.editing_version):
		frappe.throw(problem)
	return so


def update_draft(draft, priced, cart_name: str) -> str:
	"""Save the cart's items and prices (`priced`, an unsaved order) on the draft. Returns what
	changed, for the team."""
	before = item_quantities(draft)
	draft.update({field: priced.get(field) for field in PRICED_FIELDS})
	# a later date the team agreed on is kept
	draft.delivery_date = max(getdate(draft.delivery_date), getdate(priced.delivery_date))
	for table in PRICED_TABLES:
		draft.set(table, [row_values(row) for row in priced.get(table)])
	for table in DERIVED_TABLES:
		draft.set(table, [])
	for row in draft.items:
		row.delivery_date = draft.delivery_date
	draft.ravi_cart = cart_name
	draft.flags.ignore_permissions = True
	with elevated():
		draft.save()
	after = item_quantities(draft)
	return ", ".join(
		f"{escape_html(code)}: {before.get(code, 0):g} → {after.get(code, 0):g}"
		for code in dict.fromkeys([*before, *after])
		if before.get(code, 0) != after.get(code, 0)
	)


def row_values(row) -> dict:
	return {
		field.fieldname: row.get(field.fieldname)
		for field in row.meta.fields
		if field.fieldtype not in no_value_fields
	}


def item_quantities(so) -> dict[str, float]:
	quantities = {}
	for row in so.items:
		quantities[row.item_code] = quantities.get(row.item_code, 0) + flt(row.qty)
	return quantities


def note_change(so, user: str, changes: str) -> None:
	"""Tell the team, on the order itself, that the customer changed it."""
	text = _("Changed by the customer ({0}) from the webportal.").format(escape_html(user))
	so.add_comment("Comment", f"{text} {changes}".strip())
