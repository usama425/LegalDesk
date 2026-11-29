# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from frappe.model.document import Document

from legal_desk.utils import billing


class LegalTimeEntry(Document):
	def validate(self):
		billing.validate_time_entry(self)

	def on_update(self):
		billing.work_changed(self)

	def on_trash(self):
		billing.before_work_trash(self)

	def after_delete(self):
		billing.work_changed(self)
