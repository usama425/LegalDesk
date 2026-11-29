# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint


class LegalDeadlineRule(Document):
	def validate(self):
		if cint(self.days) < 0 or cint(self.days) > 3650:
			frappe.throw(_("Days must be between 0 and 3650."))
		if self.direction == "Before" and self.trigger != "Hearing Scheduled":
			frappe.throw(_("Only deadlines tied to a scheduled hearing can fall before their event."))
