import frappe


def execute():
	"""The portal home page now has a section for every Item Group holding an Item with Show on
	Website ticked, so Item Groups no longer have a checkbox of their own."""
	frappe.delete_doc("Custom Field", "Item Group-ravi_show_on_website", ignore_missing=True, force=True)
	frappe.clear_cache(doctype="Item Group")
