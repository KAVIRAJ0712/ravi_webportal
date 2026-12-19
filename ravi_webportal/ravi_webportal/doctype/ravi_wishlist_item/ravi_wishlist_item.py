# Copyright (c) 2026, Vintrosys and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class RaviWishlistItem(Document):
	def validate(self):
		if frappe.db.exists(
			"Ravi Wishlist Item", {"user": self.user, "item_code": self.item_code, "name": ("!=", self.name)}
		):
			frappe.throw(_("{0} is already in this wishlist.").format(self.item_code))


def on_doctype_update():
	frappe.db.add_unique("Ravi Wishlist Item", ["user", "item_code"], constraint_name="unique_user_item")
