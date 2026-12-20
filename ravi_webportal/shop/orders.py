import re
from urllib.parse import quote

import frappe
from frappe import _
from frappe.utils import cint, escape_html, flt, formatdate, strip_html_tags

from ravi_webportal.shop import pricing
from ravi_webportal.shop.catalog import PLACEHOLDER_IMAGE
from ravi_webportal.shop.settings import get_settings
from ravi_webportal.shop.utils import PAGE_LENGTH, elevated, money, portal_url

TAX_ROW_FIELDS = (
	"charge_type",
	"account_head",
	"description",
	"rate",
	"tax_amount",
	"cost_center",
	"included_in_print_rate",
	"row_id",
	"is_tax_withholding_account",
)
ORDER_LIST_FIELDS = [
	"name",
	"transaction_date",
	"status",
	"docstatus",
	"grand_total",
	"rounded_total",
	"currency",
	"per_delivered",
	"per_billed",
	"customer_name",
	"total_qty",
]


def make_sales_order(lines: list[dict], distributor, address: str | None = None, contact: str | None = None):
	"""A Sales Order for the distributor's cart, priced by ERPNext as in Desk: the rows hold only
	the item and quantity, and ERPNext sets the UOM, the rate from the distributor's price list and
	the pricing rules. Rows without a price are listed in `so.flags.unpriced_rows`."""
	settings = get_settings()
	so = pricing.new_order(distributor)
	so.update({"customer_address": address, "shipping_address_name": address, "contact_person": contact})
	is_group_warehouse = frappe.get_cached_value("Warehouse", settings.warehouse, "is_group")
	warehouse = None if is_group_warehouse else settings.warehouse
	for line in lines:
		pricing.add_row(so, line["item_code"], line["qty"], warehouse)
	so.flags.unpriced_rows = pricing.price_order(so) if so.items else []
	apply_charges(so, settings)
	return so


def apply_charges(so, settings) -> None:
	if settings.taxes_and_charges:
		so.taxes_and_charges = settings.taxes_and_charges
		template = frappe.get_cached_doc("Sales Taxes and Charges Template", settings.taxes_and_charges)
		for row in template.taxes:
			so.append("taxes", {field: row.get(field) for field in TAX_ROW_FIELDS})
	if settings.shipping_rule:
		so.shipping_rule = settings.shipping_rule


def calculate(so) -> None:
	# a Net Total shipping rule reads base_net_total, so totals come first
	so.calculate_taxes_and_totals()
	if so.shipping_rule:
		so.apply_shipping_rule()


def summarize_totals(so) -> dict:
	currency = so.currency
	shipping_account = (
		frappe.get_cached_value("Shipping Rule", so.shipping_rule, "account") if so.shipping_rule else None
	)
	shipping = sum(
		flt(tax.tax_amount) for tax in so.taxes if shipping_account and tax.account_head == shipping_account
	)
	tax = flt(so.total_taxes_and_charges) - shipping
	grand_total = flt(so.rounded_total) or flt(so.grand_total)
	return {
		"currency": currency,
		"subtotal": flt(so.total),
		"subtotal_label": money(so.total, currency),
		"shipping": shipping,
		"shipping_label": money(shipping, currency) if shipping else _("Free"),
		"tax": tax,
		"tax_label": money(tax, currency),
		"grand_total": grand_total,
		"grand_total_label": money(grand_total, currency),
		"charges": [
			{"label": row.description or row.account_head, "amount_label": money(row.tax_amount, currency)}
			for row in so.taxes
		],
	}


def order_status(so) -> dict:
	"""The state drives the cancel rule; distributors see Draft until the team submits the order,
	then Confirmed (dispatch and delivery are not shown on the portal)."""
	if so.docstatus == 2 or so.status == "Cancelled":
		return {"label": _("Cancelled"), "state": "cancelled"}
	if so.status == "Closed":
		return {"label": _("Closed"), "state": "closed"}
	if so.status == "On Hold":
		return {"label": _("On Hold"), "state": "on-hold"}
	if so.status == "Completed":
		return {"label": _("Confirmed"), "state": "delivered"}
	if flt(so.per_delivered) > 0:
		return {"label": _("Confirmed"), "state": "dispatched"}
	if so.docstatus == 1:
		return {"label": _("Confirmed"), "state": "confirmed"}
	return {"label": _("Draft"), "state": "placed"}


def order_row(so) -> dict:
	status = order_status(so)
	currency = so.currency
	total = flt(so.rounded_total) or flt(so.grand_total)
	return {
		"name": so.name,
		# names hold slashes (SO/2627/1643): hooks.py routes /dealer/account/orders/<path:order> to the page
		"url": portal_url("account/orders/" + quote(so.name, safe="/")),
		"date": formatdate(so.transaction_date),
		"status": status["label"],
		"state": status["state"],
		"customer_name": so.customer_name or "",
		"total_label": money(total, currency),
		"items": cint(so.total_qty),
	}


def list_orders(customer: str, start: int = 0, page_length: int = PAGE_LENGTH) -> list[dict]:
	"""The customer's orders, newest first, a page at a time (distributors have hundreds)."""
	orders = frappe.get_all(
		"Sales Order",
		# cancelled orders stay listed with a Cancelled badge instead of vanishing
		filters={"customer": customer},
		fields=ORDER_LIST_FIELDS,
		order_by="creation desc, name desc",
		start=start,
		limit=page_length,
	)
	return [order_row(order) for order in orders]


def order_detail(name: str, customer: str) -> dict:
	if not customer or frappe.db.get_value("Sales Order", name, "customer") != customer:
		frappe.throw(_("Order not found."), frappe.DoesNotExistError)
	so = frappe.get_doc("Sales Order", name)
	data = order_row(so)
	images = line_images([row.item_code for row in so.items])
	data.update(
		{
			"lines": [order_line(row, so.currency, images.get(row.item_code)) for row in so.items],
			"totals": summarize_totals(so),
			"address": address_text(so.shipping_address or so.address_display),
			"notes": so.ravi_customer_notes or "",
			"cancel": cancel_option(so),
		}
	)
	return data


def cancel_option(so) -> str | None:
	"""How the customer can cancel the order: "self" from the order page, "contact" through the team
	(an advance was received or the team has started on it, so their paperwork is involved), or
	None once it is dispatched, delivered or already cancelled."""
	if order_status(so)["state"] not in ("placed", "confirmed"):
		return None
	if flt(so.advance_paid) or flt(so.per_billed):
		return "contact"
	if has_open_fulfilment(so.name):
		return "contact"
	return "self"


def has_open_fulfilment(sales_order: str) -> bool:
	"""A draft or submitted Delivery Note or Sales Invoice means the team is already packing or billing."""
	return any(
		frappe.db.exists(doctype, {"docstatus": ("<", 2), field: sales_order})
		for doctype, field in (
			("Delivery Note Item", "against_sales_order"),
			("Sales Invoice Item", "sales_order"),
		)
	)


def cancel_order(name: str, customer: str, user: str) -> dict:
	if not customer or frappe.db.get_value("Sales Order", name, "customer") != customer:
		frappe.throw(_("Order not found."), frappe.DoesNotExistError)
	# Row lock: a second cancel, or a team member submitting the order at the same moment, waits for
	# this one and then sees the order as it left it.
	frappe.db.get_value("Sales Order", name, "name", for_update=True)
	so = frappe.get_doc("Sales Order", name)
	option = cancel_option(so)
	if option == "contact":
		frappe.throw(
			_("This order has been paid or is already being prepared. Please contact us to cancel it.")
		)
	if option != "self":
		frappe.throw(_("This order can no longer be cancelled."))

	so.flags.ignore_permissions = True
	with elevated():
		if so.docstatus == 0:
			# a draft cannot be cancelled directly; submitting first keeps the order on record
			so.submit()
		so.cancel()
	so.add_comment("Comment", _("Cancelled by the customer ({0}) from the webportal.").format(user))
	order = order_detail(so.name, customer)
	notify_cancellation(so, user, order)
	return order


def notify_cancellation(so, user: str, order: dict) -> None:
	settings = get_settings()
	emails = []
	if cint(settings.send_order_confirmation):
		emails.append(
			{
				"recipients": [user],
				"subject": _("Your Ravi Products order {0} is cancelled").format(so.name),
				"template": "ravi_order_cancelled",
				"args": {"order": order, "customer_name": so.customer_name},
			}
		)
	team = settings.enquiry_notification_email
	if team:
		emails.append(
			{
				"recipients": [team],
				"subject": _("Webportal order {0} cancelled by the customer").format(so.name),
				"message": _(
					"{0} ({1}) cancelled order {2} ({3}) from the webportal. Please do not pack it."
				).format(
					escape_html(so.customer_name or so.customer),
					escape_html(user),
					so.name,
					order["total_label"],
				),
			}
		)
	for email in emails:
		try:
			frappe.sendmail(**email, reference_doctype="Sales Order", reference_name=so.name)
		except Exception:
			frappe.log_error(f"Cancellation email could not be queued for {so.name}")


def address_text(html: str | None) -> str:
	"""ERPNext renders addresses to HTML from fields the customer typed; send plain text instead."""
	text = strip_html_tags(re.sub(r"<br\s*/?>", "\n", html or "", flags=re.IGNORECASE))
	return "\n".join(line.strip() for line in text.splitlines() if line.strip())


def line_images(codes: list[str]) -> dict[str, str]:
	"""Item code -> its image, else its template's, for an order's lines in at most two queries."""
	if not codes:
		return {}
	rows = frappe.get_all(
		"Item", filters={"name": ("in", list(set(codes)))}, fields=["name", "image", "variant_of"]
	)
	templates = list({row.variant_of for row in rows if row.variant_of and not row.image})
	template_images = (
		dict(frappe.get_all("Item", filters={"name": ("in", templates)}, fields=["name", "image"], as_list=True))
		if templates
		else {}
	)
	return {row.name: row.image or template_images.get(row.variant_of) or "" for row in rows}


def order_line(row, currency: str, image: str | None) -> dict:
	return {
		"item_code": row.item_code,
		"item_name": row.item_name,
		"qty": flt(row.qty),
		"uom": row.uom or "",
		"rate_label": money(row.rate, currency),
		"amount_label": money(row.amount, currency),
		"image": image or PLACEHOLDER_IMAGE,
		# products have no pages of their own: every product is on the home page
		"url": "",
	}
