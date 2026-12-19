import re
import shutil
from urllib.parse import quote

import frappe
from frappe import _
from frappe.query_builder.functions import Sum
from frappe.utils import cint, flt, formatdate

from ravi_webportal.shop.utils import PAGE_LENGTH, elevated, money

INVOICE_FIELDS = [
	"name",
	"posting_date",
	"due_date",
	"grand_total",
	"rounded_total",
	"outstanding_amount",
	"currency",
	"status",
	"is_return",
]
OVERDUE_STATUSES = ("Overdue", "Overdue and Discounted")
RETURN_STATUSES = ("Return", "Credit Note Issued")


def list_invoices(customer: str, start: int = 0, page_length: int = PAGE_LENGTH) -> list[dict]:
	"""The customer's submitted Sales Invoices, newest first, a page at a time."""
	rows = frappe.get_all(
		"Sales Invoice",
		filters={"customer": customer, "docstatus": 1},
		fields=INVOICE_FIELDS,
		order_by="posting_date desc, creation desc, name desc",
		start=start,
		limit=page_length,
	)
	return [invoice_row(row) for row in rows]


def invoice_row(row) -> dict:
	total = flt(row.rounded_total) or flt(row.grand_total)
	return {
		"name": row.name,
		"date": formatdate(row.posting_date),
		"due_date": formatdate(row.due_date) if row.due_date else "",
		"total_label": money(total, row.currency),
		"outstanding_label": money(row.outstanding_amount, row.currency),
		"status": _(row.status),
		"state": invoice_state(row),
		"pdf_url": f"/api/method/ravi_webportal.api.account.download_invoice?name={quote(row.name)}",
	}


def invoice_state(row) -> str:
	if cint(row.is_return) or row.status in RETURN_STATUSES:
		return "return"
	if row.status == "Paid":
		return "paid"
	if row.status in OVERDUE_STATUSES:
		return "overdue"
	return "unpaid"


def invoice_pdf(name: str, customer: str | None) -> bytes:
	"""The invoice as a PDF in its default print format, for the customer it was issued to."""
	if (
		not customer
		or frappe.db.get_value("Sales Invoice", {"name": name, "docstatus": 1}, "customer") != customer
	):
		frappe.throw(_("Invoice not found."), frappe.DoesNotExistError)
	# Website users have no read access to Sales Invoice; ownership is checked above
	with elevated():
		try:
			return frappe.get_print("Sales Invoice", name, as_pdf=True)
		except OSError:
			# The print format uses wkhtmltopdf and this server has none (newer Linux releases, such
			# as Ubuntu 26.04, no longer package it): Frappe's Chrome generator prints it instead.
			if shutil.which("wkhtmltopdf"):
				raise
			return frappe.get_print("Sales Invoice", name, as_pdf=True, pdf_generator="chrome")


def pdf_filename(name: str) -> str:
	"""SI/2627/001901 -> SI-2627-001901.pdf: a slash is not allowed in a file name."""
	return re.sub(r"[^A-Za-z0-9._-]+", "-", name).strip("-") + ".pdf"


def outstanding_balance(customer: str, company: str) -> dict:
	"""What the customer owes the company, worked out as ERPNext's Customer dashboard does ("Total
	Unpaid", `erpnext.accounts.party.get_dashboard_info`): the balance of every ledger entry booked
	against the customer, so invoices, payments, allocations, credit notes and journal entries
	all count, and cancelled entries do not. A negative balance is an advance."""
	from erpnext.accounts.party import get_party_account_currency

	gle = frappe.qb.DocType("GL Entry")
	balance = (
		frappe.qb.from_(gle)
		.select(Sum(gle.debit_in_account_currency) - Sum(gle.credit_in_account_currency))
		.where(
			(gle.party_type == "Customer")
			& (gle.party == customer)
			& (gle.company == company)
			& (gle.is_cancelled == 0)
		)
	).run()[0][0]
	currency = get_party_account_currency("Customer", customer, company)
	amount = flt(balance, 2)
	return {
		"amount": amount,
		"currency": currency,
		"is_advance": amount < 0,
		"label": _("Advance") if amount < 0 else _("Outstanding"),
		"amount_label": money(abs(amount), currency),
	}
