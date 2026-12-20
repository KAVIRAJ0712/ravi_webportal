import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.model.utils.rename_field import rename_field

CUSTOM_FIELDS = {
	"Item": [
		{
			"fieldname": "ravi_webportal_tab",
			"fieldtype": "Tab Break",
			"label": "Webportal",
			"insert_after": "prices_html",
		},
		{
			"fieldname": "ravi_show_on_webportal",
			"fieldtype": "Check",
			"label": "Show on Webportal",
			"insert_after": "ravi_webportal_tab",
			"in_standard_filter": 1,
			"description": "Shows this Item on the distributor portal home page, in the section for its Item Group.",
		},
		{
			"fieldname": "ravi_display_order",
			"fieldtype": "Int",
			"label": "Webportal Display Order",
			"insert_after": "ravi_show_on_webportal",
			"description": "Lower numbers appear first. 0 = after ordered items.",
		},
		{
			"fieldname": "ravi_pack_size",
			"fieldtype": "Data",
			"label": "Net Weight / Size",
			"insert_after": "ravi_display_order",
			"description": "Shown after the name on the product card, e.g. 100 g. For variants, set it on each variant.",
		},
	],
	"Item Group": [
		{
			"fieldname": "ravi_webportal_section",
			"fieldtype": "Section Break",
			"label": "Webportal",
			"insert_after": "image",
		},
		{
			"fieldname": "ravi_slug",
			"fieldtype": "Data",
			"label": "Webportal Slug",
			"insert_after": "ravi_webportal_section",
			"description": "For a category (a child of the Webportal Item Groups Root): its portal home page "
			"section, /dealer#group-&lt;slug&gt;, shown when an Item in it or under it has Show on Webportal "
			"ticked. Made from the name when empty.",
		},
		{
			"fieldname": "ravi_display_order",
			"fieldtype": "Int",
			"label": "Webportal Display Order",
			"insert_after": "ravi_slug",
			"description": "Order of this category's section on the portal home page, or of this sub-group's "
			"products within its section. Lower numbers come first.",
		},
	],
	"Sales Order": [
		{
			"fieldname": "ravi_webportal_section",
			"fieldtype": "Section Break",
			"label": "Webportal Order",
			"insert_after": "order_type",
			"collapsible": 1,
			"depends_on": "eval:doc.order_type=='Shopping Cart'",
		},
		{
			"fieldname": "ravi_cart",
			"fieldtype": "Link",
			"label": "Webportal Cart",
			"options": "Ravi Cart",
			"insert_after": "ravi_webportal_section",
			"read_only": 1,
			"no_copy": 1,
		},
		{
			"fieldname": "ravi_customer_notes",
			"fieldtype": "Small Text",
			"label": "Customer Notes",
			"insert_after": "ravi_cart",
			"read_only": 1,
			"no_copy": 1,
		},
	],
}

# The fields' names before they said webportal (old name -> new name). The Ravi Products website, which
# can run on the same site, once used ravi_show_on_website for its own catalogue.
RENAMED_FIELDS = {
	"Item": {"ravi_website_tab": "ravi_webportal_tab", "ravi_show_on_website": "ravi_show_on_webportal"},
	"Item Group": {"ravi_website_section": "ravi_webportal_section"},
	"Sales Order": {"ravi_website_section": "ravi_webportal_section"},
}


def rename_old_fields() -> None:
	"""Move a site's fields from their old names to the new ones. Each new field takes its old field's
	values and its place in reports, saved filters and form customisations, then the old field goes;
	Frappe keeps the old database column, unused."""
	create_custom_fields(CUSTOM_FIELDS, update=True)
	for doctype, names in RENAMED_FIELDS.items():
		for old, new in names.items():
			if name := frappe.db.get_value("Custom Field", {"dt": doctype, "fieldname": old}):
				# validate=False: tab and section breaks have no column, but their customisations still move
				rename_field(doctype, old, new, validate=False)
				frappe.delete_doc("Custom Field", name, ignore_permissions=True, force=True)
