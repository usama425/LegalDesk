# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt

from legal_desk.utils import calculations as calc


class LegalDeskSettings(Document):
	def validate(self):
		if not 0 < flt(self.billing_increment) <= 1:
			frappe.throw(_("The billing increment must be more than 0 and at most 1 hour."))
		if not 50 <= flt(self.conflict_threshold) <= 100:
			frappe.throw(_("The conflict similarity must be between 50 and 100%."))
		if not 0 <= flt(self.tax_rate) <= 100:
			frappe.throw(_("The tax rate must be between 0 and 100%."))
		if not 1 <= flt(self.max_hours_per_day) <= 24:
			frappe.throw(_("The daily hours limit must be between 1 and 24."))
		for field in (
			"hearing_reminder_days",
			"client_hearing_reminder_days",
			"deadline_reminder_days",
			"invoice_reminder_days",
		):
			self.set(field, ",".join(str(d) for d in calc.parse_day_list(self.get(field))))
		for field in ("payment_terms_days", "lock_time_after_days", "max_upload_mb"):
			if cint(self.get(field)) < 0:
				frappe.throw(_("{0} cannot be negative.").format(_(self.meta.get_label(field))))
