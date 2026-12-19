import frappe
from frappe import _
from frappe.utils import cint

from ravi_webportal.shop.utils import clean_phone, clean_pincode, clean_text

ADDRESS_FIELDS = [
	"name",
	"address_title",
	"address_line1",
	"address_line2",
	"city",
	"state",
	"pincode",
	"country",
	"phone",
	"is_shipping_address",
]


def owned_address_names(customer: str) -> list[str]:
	return frappe.get_all(
		"Dynamic Link",
		filters={"link_doctype": "Customer", "link_name": customer, "parenttype": "Address"},
		pluck="parent",
	)


def list_addresses(customer: str | None) -> list[dict]:
	if not customer:
		return []
	names = owned_address_names(customer)
	if not names:
		return []
	rows = frappe.get_all(
		"Address",
		filters={"name": ("in", names), "disabled": 0},
		fields=ADDRESS_FIELDS,
		order_by="is_shipping_address desc, modified desc",
	)
	return [address_info(row) for row in rows]


def address_info(row) -> dict:
	lines = [
		row.address_line1,
		row.address_line2,
		f"{row.city} {row.pincode}".strip(),
		row.state,
		row.country,
	]
	return {
		"name": row.name,
		"full_name": row.address_title or "",
		"address_line1": row.address_line1 or "",
		"address_line2": row.address_line2 or "",
		"city": row.city or "",
		"state": row.state or "",
		"pincode": row.pincode or "",
		"country": row.country or "",
		"phone": row.phone or "",
		"is_default": cint(row.is_shipping_address),
		"display": ", ".join(part for part in lines if part),
	}


def clean_address(data: dict) -> dict:
	country = clean_text(data.get("country") or "India", _("Country"))
	if not frappe.db.exists("Country", country):
		frappe.throw(_("Please choose a valid country."))
	return {
		"address_title": clean_text(data.get("full_name"), _("Full name")),
		"address_line1": clean_text(data.get("address_line1"), _("Address"), 240),
		"address_line2": clean_text(data.get("address_line2"), _("Address line 2"), 240, required=False),
		"city": clean_text(data.get("city"), _("City")),
		"state": clean_text(data.get("state"), _("State")),
		"pincode": clean_pincode(data.get("pincode"), country),
		"country": country,
		"phone": clean_phone(data.get("phone"), _("Mobile number"), required=True),
	}


def assert_owned(customer: str, name: str) -> None:
	"""The address belongs to the customer and has not been deleted (deleting disables it)."""
	if not frappe.db.exists(
		"Dynamic Link",
		{"parenttype": "Address", "parent": name, "link_doctype": "Customer", "link_name": customer},
	) or cint(frappe.db.get_value("Address", name, "disabled")):
		frappe.throw(_("Address not found."), frappe.PermissionError)


def save_address(customer: str, data: dict, name: str | None = None) -> str:
	values = clean_address(data)
	if name:
		assert_owned(customer, name)
		doc = frappe.get_doc("Address", name)
		doc.update(values)
	else:
		doc = frappe.new_doc("Address")
		doc.update({**values, "address_type": "Shipping", "email_id": frappe.session.user})
		doc.append("links", {"link_doctype": "Customer", "link_name": customer})
	doc.flags.ignore_permissions = True
	doc.save()
	if cint(data.get("is_default")) or not has_default_address(customer):
		set_default_address(customer, doc.name)
	return doc.name


def has_default_address(customer: str) -> bool:
	names = owned_address_names(customer)
	return bool(names) and bool(
		frappe.db.exists("Address", {"name": ("in", names), "disabled": 0, "is_shipping_address": 1})
	)


def set_default_address(customer: str, name: str) -> None:
	assert_owned(customer, name)
	others = [other for other in owned_address_names(customer) if other != name]
	if others:
		frappe.db.set_value(
			"Address", {"name": ("in", others)}, {"is_shipping_address": 0, "is_primary_address": 0}
		)
	frappe.db.set_value("Address", name, {"is_shipping_address": 1, "is_primary_address": 1})


def remove_address(customer: str, name: str) -> None:
	assert_owned(customer, name)
	frappe.db.set_value("Address", name, {"disabled": 1, "is_shipping_address": 0, "is_primary_address": 0})
