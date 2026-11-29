# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class LegalExpenseType(Document):
	def validate(self):
		self.expense_code = (self.expense_code or "").strip().upper() or None
		if flt(self.default_unit_cost) < 0 or flt(self.markup_percent) < 0:
			frappe.throw(_("Costs and markups cannot be negative."))
