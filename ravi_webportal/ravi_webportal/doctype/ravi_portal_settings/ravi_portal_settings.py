# Copyright (c) 2026, Vintrosys and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint


class RaviPortalSettings(Document):
	def validate(self):
		self.validate_company_links()
		if cint(self.products_per_group) < 1:
			self.products_per_group = 8

	def validate_company_links(self):
		for doctype, fieldname in (
			("Warehouse", "warehouse"),
			("Sales Taxes and Charges Template", "taxes_and_charges"),
		):
			value = self.get(fieldname)
			if value and frappe.db.get_value(doctype, value, "company") != self.company:
				frappe.throw(
					_("{0} {1} does not belong to company {2}.").format(_(doctype), value, self.company)
				)
		if (
			self.shipping_rule
			and frappe.db.get_value("Shipping Rule", self.shipping_rule, "shipping_rule_type") == "Buying"
		):
			frappe.throw(_("Please choose a selling Shipping Rule."))
		self.validate_shipping_account()

	def validate_shipping_account(self):
		"""ERPNext's Shipping Rule reuses the tax row that has its account, wiping that tax out."""
		if not (self.shipping_rule and self.taxes_and_charges):
			return
		account = frappe.db.get_value("Shipping Rule", self.shipping_rule, "account")
		tax_accounts = frappe.get_all(
			"Sales Taxes and Charges",
			filters={"parent": self.taxes_and_charges, "parenttype": "Sales Taxes and Charges Template"},
			pluck="account_head",
		)
		if account in tax_accounts:
			frappe.throw(
				_(
					"Shipping Rule {0} posts to {1}, which the tax template also uses. Use a separate freight account."
				).format(self.shipping_rule, account)
			)
