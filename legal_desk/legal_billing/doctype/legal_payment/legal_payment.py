# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from frappe.model.document import Document

from legal_desk.utils import accounting, billing


class LegalPayment(Document):
	def validate(self):
		billing.validate_payment(self)

	def before_submit(self):
		billing.before_payment_submit(self)

	def on_submit(self):
		billing.refresh_invoice(self.invoice)
		accounting.payment_journal_entry(self)

	def before_cancel(self):
		accounting.before_cancel(self)

	def on_cancel(self):
		billing.refresh_invoice(self.invoice)
