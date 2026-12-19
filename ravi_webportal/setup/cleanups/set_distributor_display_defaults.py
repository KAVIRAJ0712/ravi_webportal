"""Ravi Portal Settings gained "Hide Unpriced Products" (on by default) and "Products per Group" (8),
and lost "Price List" (each distributor's own price list prices the portal now). A Single that was
saved before keeps no value for a new field, so a Check reads as off: store the defaults where
nothing is stored yet, and drop the old price list value."""

import frappe

DOCTYPE = "Ravi Portal Settings"
DEFAULTS = {"hide_unpriced_products": 1, "products_per_group": 8}


def execute():
	singles = frappe.qb.DocType("Singles")
	stored = {field for (field,) in frappe.qb.from_(singles).select(singles.field).where(singles.doctype == DOCTYPE).run()}
	for field, value in DEFAULTS.items():
		if field not in stored:
			frappe.db.set_single_value(DOCTYPE, field, value)
	frappe.db.delete("Singles", {"doctype": DOCTYPE, "field": "price_list"})
	frappe.clear_document_cache(DOCTYPE, DOCTYPE)
