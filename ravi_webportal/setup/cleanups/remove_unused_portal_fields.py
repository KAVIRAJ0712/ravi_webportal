"""Products have no pages of their own and the portal shows no flags, descriptions or galleries, so the
Item fields for them go: Website URL Slug, Featured / Best Seller / New Product, Short Description,
Ingredients and the Image Gallery (with its Ravi Product Image table). Ravi Portal Settings' Customer
Group and Territory, which nothing read since the portal stopped creating Customers, go too."""

import frappe

FIELDS = (
	"ravi_route",
	"ravi_column_flags",
	"ravi_featured",
	"ravi_best_seller",
	"ravi_new_arrival",
	"ravi_content_section",
	"ravi_short_description",
	"ravi_column_content",
	"ravi_ingredients",
	"ravi_gallery_section",
	"ravi_gallery",
)
SETTINGS = "Ravi Portal Settings"
SETTINGS_FIELDS = ("customer_group", "territory")


def execute():
	for fieldname in FIELDS:
		frappe.delete_doc("Custom Field", f"Item-{fieldname}", ignore_missing=True, force=True)
	frappe.delete_doc("DocType", "Ravi Product Image", ignore_missing=True, force=True)
	frappe.clear_cache(doctype="Item")
	frappe.db.delete("Singles", {"doctype": SETTINGS, "field": ("in", SETTINGS_FIELDS)})
	frappe.clear_document_cache(SETTINGS, SETTINGS)
