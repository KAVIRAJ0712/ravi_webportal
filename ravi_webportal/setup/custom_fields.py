CUSTOM_FIELDS = {
	"Item": [
		{
			"fieldname": "ravi_website_tab",
			"fieldtype": "Tab Break",
			"label": "Website",
			"insert_after": "prices_html",
		},
		{
			"fieldname": "ravi_show_on_website",
			"fieldtype": "Check",
			"label": "Show on Website",
			"insert_after": "ravi_website_tab",
			"in_standard_filter": 1,
			"description": "Shows this Item on the distributor portal home page, in the section for its Item Group.",
		},
		{
			"fieldname": "ravi_display_order",
			"fieldtype": "Int",
			"label": "Website Display Order",
			"insert_after": "ravi_show_on_website",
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
			"fieldname": "ravi_website_section",
			"fieldtype": "Section Break",
			"label": "Website",
			"insert_after": "image",
		},
		{
			"fieldname": "ravi_slug",
			"fieldtype": "Data",
			"label": "Website Slug",
			"insert_after": "ravi_website_section",
			"description": "For a category (a child of the Website Item Groups Root): its portal home page "
			"section, /#group-&lt;slug&gt;, shown when an Item in it or under it has Show on Website ticked. "
			"Made from the name when empty.",
		},
		{
			"fieldname": "ravi_display_order",
			"fieldtype": "Int",
			"label": "Website Display Order",
			"insert_after": "ravi_slug",
			"description": "Order of this category's section on the portal home page, or of this sub-group's "
			"products within its section. Lower numbers come first.",
		},
	],
	"Sales Order": [
		{
			"fieldname": "ravi_website_section",
			"fieldtype": "Section Break",
			"label": "Website Order",
			"insert_after": "order_type",
			"collapsible": 1,
			"depends_on": "eval:doc.order_type=='Shopping Cart'",
		},
		{
			"fieldname": "ravi_cart",
			"fieldtype": "Link",
			"label": "Website Cart",
			"options": "Ravi Cart",
			"insert_after": "ravi_website_section",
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
