import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import escape_html

from ravi_webportal.shop import addresses, checkout, invoices, orders
from ravi_webportal.shop.customer import get_customer, profile, require_customer
from ravi_webportal.shop.customer import update_profile as save_profile
from ravi_webportal.shop.settings import get_settings
from ravi_webportal.shop.utils import (
	PAGE_LENGTH,
	clean_phone,
	clean_text,
	page_bounds,
	portal_url,
	require_login,
)


@frappe.whitelist(methods=["GET"])
def get_outstanding() -> dict:
	"""The signed-in distributor's outstanding balance, from ERPNext's ledger. Only their own."""
	customer = require_customer(require_login())
	return invoices.outstanding_balance(customer, get_settings().company)


@frappe.whitelist(methods=["GET"])
def get_profile() -> dict:
	return profile(require_login())


@frappe.whitelist(methods=["POST"])
def update_profile(full_name: str, mobile: str | None = None) -> dict:
	user = require_login()
	full_name = clean_text(full_name, _("Full name"))
	first_name, _space, last_name = full_name.partition(" ")
	save_profile(user, first_name, last_name, clean_phone(mobile))
	return get_profile()


@frappe.whitelist(methods=["GET"])
def get_addresses() -> list[dict]:
	return addresses.list_addresses(get_customer(require_login()))


@frappe.whitelist(methods=["POST"])
def save_address(address, name: str | None = None) -> list[dict]:
	customer = require_customer(require_login())
	addresses.save_address(customer, frappe.parse_json(address) if address else {}, name or None)
	return addresses.list_addresses(customer)


@frappe.whitelist(methods=["POST"])
def delete_address(name: str) -> list[dict]:
	customer = get_customer(require_login())
	if not customer:
		frappe.throw(_("Address not found."), frappe.PermissionError)
	addresses.remove_address(customer, name)
	return addresses.list_addresses(customer)


@frappe.whitelist(methods=["POST"])
def set_default_address(name: str) -> list[dict]:
	customer = get_customer(require_login())
	if not customer:
		frappe.throw(_("Address not found."), frappe.PermissionError)
	addresses.set_default_address(customer, name)
	return addresses.list_addresses(customer)


@frappe.whitelist(methods=["GET"])
def get_orders(start: int = 0, page_length: int = PAGE_LENGTH) -> list[dict]:
	customer = get_customer(require_login())
	return orders.list_orders(customer, *page_bounds(start, page_length)) if customer else []


@frappe.whitelist(methods=["GET"])
def get_invoices(start: int = 0, page_length: int = PAGE_LENGTH) -> list[dict]:
	customer = get_customer(require_login())
	return invoices.list_invoices(customer, *page_bounds(start, page_length)) if customer else []


@frappe.whitelist(methods=["GET"])
# printing a PDF is the heaviest thing a distributor can ask for
@rate_limit(limit=60, seconds=60 * 60, user_based=True, ip_based=False)
def download_invoice(name: str) -> None:
	"""The invoice PDF. The Invoices page links here, so the browser opens this URL as a page: a PDF
	that can't be made is reported on a page of its own, not as a bare server error."""
	customer = get_customer(require_login())
	try:
		pdf = invoices.invoice_pdf(name, customer)
	except frappe.DoesNotExistError:
		raise
	except Exception:
		# a GET request is not committed, so the log entry is queued instead of inserted
		frappe.log_error(
			f"Invoice PDF failed: {name}",
			reference_doctype="Sales Invoice",
			reference_name=name,
			defer_insert=True,
		)
		frappe.respond_as_web_page(
			_("Invoice PDF unavailable"),
			_("We couldn't create the PDF of invoice {0} just now. Please try again later or contact us.").format(
				escape_html(name)
			),
			http_status_code=503,
			primary_action=portal_url("account/invoices"),
			primary_label=_("Back to Invoices"),
		)
		return
	frappe.local.response.filename = invoices.pdf_filename(name)
	frappe.local.response.filecontent = pdf
	frappe.local.response.type = "pdf"


@frappe.whitelist(methods=["GET"])
def get_order(name: str) -> dict:
	return orders.order_detail(name, get_customer(require_login()))


@frappe.whitelist(methods=["POST"])
def edit_order(name: str, cart_items: str | None = None) -> dict:
	user = require_login()
	return checkout.start_editing(name, user, get_customer(user), cart_items)


@frappe.whitelist(methods=["POST"])
def cancel_order(name: str) -> dict:
	user = require_login()
	return orders.cancel_order(name, get_customer(user), user)
