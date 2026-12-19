# Copyright (c) 2026, Vintrosys and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from frappe.utils import cint


class RaviCart(Document):
	def validate(self):
		merged = {}
		for row in self.items:
			row.qty = max(cint(row.qty), 1)
			if row.item_code in merged:
				merged[row.item_code].qty += row.qty
			else:
				merged[row.item_code] = row
		self.set("items", list(merged.values()))


def on_doctype_update():
	frappe.db.add_index("Ravi Cart", ["user", "status"])
	# Submit Order looks up a retried submission by these two
	frappe.db.add_index("Ravi Cart", ["user", "submission_id"])
