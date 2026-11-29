# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document

from legal_desk.utils import billing, emails
from legal_desk.utils.matters import update_matter_totals


class LegalInvoice(Document):
	def validate(self):
		billing.validate_invoice(self)

	def on_update(self):
		update_matter_totals(self.matter)

	def on_submit(self):
		billing.on_invoice_submit(self)

	def before_cancel(self):
		billing.before_invoice_cancel(self)

	def on_cancel(self):
		billing.on_invoice_cancel(self)

	@frappe.whitelist()
	def get_unbilled_work(self):
		frappe.has_permission(self.doctype, "write", self, throw=True)
		return billing.unbilled_work(self.matter, self.period_to)

	@frappe.whitelist()
	def email_to_client(self):
		frappe.has_permission(self.doctype, "email", self, throw=True)
		return emails.send_invoice(self)
