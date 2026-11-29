# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class LegalActivity(Document):
	def validate(self):
		self.activity_code = (self.activity_code or "").strip().upper() or None
		self.task_code = (self.task_code or "").strip().upper() or None
