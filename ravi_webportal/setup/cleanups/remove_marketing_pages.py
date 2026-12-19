"""The marketing pages (Blog, Story, About Us, Contact Us) and the content behind them are gone: the
portal is for distributors' orders, and hooks.website_redirects sends the old URLs home. Their
exports left builder_files with this change, so Builder will not import them again."""

import frappe

ROUTES = ("blog", "blog/:post", "about", "contact")
CLIENT_SCRIPTS = ("Ravi Contact JS",)
DOCTYPES = (
	"Ravi Post",
	"Ravi Post Category",
	"Ravi Testimonial",
	"Ravi Trusted Brand",
	"Ravi Instagram Post",
	"Ravi Contact Enquiry",
)
SETTINGS = "Ravi Portal Settings"
SETTINGS_FIELDS = ("contact_email", "contact_phone", "contact_address", "google_maps_embed_url")


def execute():
	pages = frappe.get_all(
		"Builder Page", filters={"route": ("in", ROUTES), "app": "ravi_webportal"}, pluck="name"
	)
	for name in pages:
		frappe.delete_doc("Builder Page", name, ignore_permissions=True, force=True)
	for name in CLIENT_SCRIPTS:
		frappe.delete_doc(
			"Builder Client Script", name, ignore_permissions=True, force=True, ignore_missing=True
		)
	for doctype in DOCTYPES:
		frappe.delete_doc("DocType", doctype, ignore_permissions=True, force=True, ignore_missing=True)
	keep_cancellation_recipient()
	frappe.db.delete("Singles", {"doctype": SETTINGS, "field": ("in", SETTINGS_FIELDS)})
	frappe.clear_document_cache(SETTINGS, SETTINGS)


def keep_cancellation_recipient():
	"""Cancellation emails went to the Contact Email when no notification email was set."""
	if frappe.db.get_single_value(SETTINGS, "enquiry_notification_email"):
		return
	values = frappe.db.sql(
		"select value from `tabSingles` where doctype=%s and field='contact_email'", SETTINGS
	)
	if values and values[0][0]:
		frappe.db.set_single_value(SETTINGS, "enquiry_notification_email", values[0][0])
