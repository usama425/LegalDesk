# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from frappe.model.document import Document

from legal_desk.utils import accounting, trust


class LegalTrustEntry(Document):
	def validate(self):
		trust.validate_trust_entry(self)

	def before_submit(self):
		trust.before_trust_submit(self)

	def on_submit(self):
		trust.after_trust_change(self)
		accounting.trust_journal_entry(self)

	def before_cancel(self):
		trust.before_trust_cancel(self)
		accounting.before_cancel(self)

	def on_cancel(self):
		trust.after_trust_change(self)
