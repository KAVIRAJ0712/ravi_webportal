import frappe
from frappe import _
from frappe.utils import get_link_to_form


def get_customer(user: str) -> str | None:
	return frappe.db.get_value("Portal User", {"user": user, "parenttype": "Customer"}, "parent")


def validate_portal_users(doc, method=None):
	"""One login per distributor (Customer validate). The portal finds the distributor from the
	login, so a login on two Customers would show only one of them, and book its orders there."""
	users = {row.user for row in doc.get("portal_users") or [] if row.user}
	if not users:
		return
	portal_user = frappe.qb.DocType("Portal User")
	taken = (
		frappe.qb.from_(portal_user)
		.select(portal_user.user, portal_user.parent)
		.where(portal_user.parenttype == "Customer")
		.where(portal_user.user.isin(list(users)))
		.where(portal_user.parent != (doc.name or ""))
	).run(as_dict=True)
	if taken:
		frappe.throw(
			"<br>".join(
				_("{0} is already the portal login of {1}.").format(
					frappe.bold(row.user), get_link_to_form("Customer", row.parent)
				)
				for row in taken
			)
			+ "<br><br>"
			+ _(
				"One login belongs to one distributor. Remove it from that Customer's Portal Users first, "
				"or give this distributor its own login."
			),
			title=_("Login already linked to a distributor"),
		)


def require_customer(user: str) -> str:
	"""The distributor's Customer. The team links each login to its Customer (Customer → Portal
	Users); the portal never creates Customers itself."""
	customer = get_customer(user)
	if not customer:
		frappe.throw(
			_("Your login is not linked to a distributor account yet. Please contact us."),
			frappe.PermissionError,
		)
	return customer


def require_distributor(user: str):
	"""The distributor behind this login, ready to order: linked to a Customer that has a price list."""
	from ravi_webportal.shop.pricing import get_distributor

	require_customer(user)
	distributor = get_distributor(user)
	if not distributor.price_list:
		frappe.throw(
			_("No price list is assigned to your account yet, so orders can't be placed. Please contact us."),
			frappe.PermissionError,
		)
	return distributor


def full_name(first_name: str | None, last_name: str | None) -> str:
	return " ".join(part for part in (first_name, last_name) if part)


def profile(user: str) -> dict:
	first_name, last_name, mobile = frappe.db.get_value(
		"User", user, ["first_name", "last_name", "mobile_no"]
	)
	return {"full_name": full_name(first_name, last_name), "email": user, "mobile": mobile or ""}


def find_contact(user: str) -> str | None:
	return frappe.db.get_value("Contact", {"user": user}, "name") or frappe.db.get_value(
		"Contact Email", {"email_id": user, "parenttype": "Contact"}, "parent"
	)


def ensure_contact(user: str, customer: str, mobile: str | None = None) -> str:
	"""The user's Contact, linked to the customer and holding the mobile number; saved only when
	something changed, since this runs on every order."""
	name = find_contact(user)
	contact = frappe.get_doc("Contact", name) if name else new_contact(user)
	changed = contact.is_new()
	if not any(link.link_doctype == "Customer" and link.link_name == customer for link in contact.links):
		contact.append("links", {"link_doctype": "Customer", "link_name": customer})
		changed = True
	if mobile and not any(row.phone == mobile for row in contact.phone_nos):
		for row in contact.phone_nos:
			row.is_primary_mobile_no = 0
		contact.append("phone_nos", {"phone": mobile, "is_primary_mobile_no": 1})
		changed = True
	if changed:
		contact.flags.ignore_permissions = True
		contact.save()
	return contact.name


def new_contact(user: str):
	first_name, last_name = frappe.db.get_value("User", user, ["first_name", "last_name"])
	contact = frappe.new_doc("Contact")
	contact.update({"first_name": first_name or user, "last_name": last_name, "user": user})
	contact.append("email_ids", {"email_id": user, "is_primary": 1})
	return contact


def update_profile(user: str, first_name: str, last_name: str, mobile: str) -> None:
	doc = frappe.get_doc("User", user)
	doc.update({"first_name": first_name, "last_name": last_name, "mobile_no": mobile})
	doc.flags.ignore_permissions = True
	doc.save()
	customer = get_customer(user)
	if not customer:
		return
	if frappe.db.get_value("Customer", customer, "customer_type") == "Individual":
		frappe.db.set_value("Customer", customer, "customer_name", full_name(first_name, last_name))
	ensure_contact(user, customer, mobile)
