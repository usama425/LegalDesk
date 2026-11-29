# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from frappe.model.document import Document

from legal_desk.utils import diary


class LegalDeadline(Document):
	def validate(self):
		diary.validate_deadline(self)

	def on_update(self):
		diary.after_deadline_change(self)

	def after_delete(self):
		diary.after_deadline_change(self)
