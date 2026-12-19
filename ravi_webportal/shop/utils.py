import re
from contextlib import contextmanager

import frappe
from frappe import _
from frappe.utils import cint, cstr, fmt_money

# the Orders and Invoices pages read their lists a page at a time; a page asks for one row more than
# it shows, to know whether to offer Load more
PAGE_LENGTH = 100
MAX_PAGE_LENGTH = 101
SLUG_PATTERN = re.compile(r"[^a-z0-9]+")
PHONE_PATTERN = re.compile(r"^\+?[0-9][0-9\s\-()]{6,19}$")
INDIA_PINCODE_PATTERN = re.compile(r"^[1-9][0-9]{5}$")
# the portal's pages live under /dealer, beside the Ravi Products website (hooks.py)
PORTAL_ROUTE = "dealer"


def portal_url(path: str = "") -> str:
	"""A portal page's address: portal_url("cart") is /dealer/cart, portal_url() the portal's home."""
	path = path.strip("/")
	return f"/{PORTAL_ROUTE}/{path}" if path else f"/{PORTAL_ROUTE}"


def slugify(text: str) -> str:
	return SLUG_PATTERN.sub("-", cstr(text).lower()).strip("-")[:120]


def money(amount, currency: str) -> str:
	return fmt_money(amount or 0, currency=currency)


@contextmanager
def elevated():
	"""Run ERPNext document code as Administrator after the caller has validated the request.

	ERPNext checks the session user's own permissions deep inside transactions (Item read in Sales
	Order validation, Payment Entry create), which website customers don't have. `frappe.set_user`
	also resets the session id, data and form_dict, so those are restored as they were.
	"""
	session = frappe.local.session
	user, sid, data, form_dict = session.user, session.sid, session.data, frappe.local.form_dict
	frappe.set_user("Administrator")
	try:
		yield
	finally:
		frappe.set_user(user)
		frappe.local.session.sid = sid
		frappe.local.session.data = data
		frappe.local.form_dict = form_dict


def require_login() -> str:
	if frappe.session.user == "Guest":
		frappe.throw(_("Please log in to continue."), frappe.AuthenticationError)
	return frappe.session.user


def clean_text(value, label: str, max_length: int = 140, required: bool = True) -> str:
	value = cstr(value).strip()
	if required and not value:
		frappe.throw(_("{0} is required.").format(label))
	if len(value) > max_length:
		frappe.throw(_("{0} must be at most {1} characters.").format(label, max_length))
	return value


def page_bounds(start, page_length) -> tuple[int, int]:
	"""(start, page_length) of a list request, kept to what a page may ask for."""
	return max(cint(start), 0), min(max(cint(page_length), 1), MAX_PAGE_LENGTH)


def clean_phone(value, label: str = "Mobile number", required: bool = False) -> str:
	value = cstr(value).strip()
	if not value and not required:
		return ""
	if not PHONE_PATTERN.match(value):
		frappe.throw(_("Please enter a valid {0}.").format(label.lower()))
	return value


def clean_pincode(value, country: str) -> str:
	value = cstr(value).strip().replace(" ", "")
	if not value:
		frappe.throw(_("Pincode is required."))
	if country == "India" and not INDIA_PINCODE_PATTERN.match(value):
		frappe.throw(_("Please enter a valid 6-digit pincode."))
	if len(value) > 12:
		frappe.throw(_("Please enter a valid postal code."))
	return value
