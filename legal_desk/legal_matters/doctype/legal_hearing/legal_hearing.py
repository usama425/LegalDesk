# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from legal_desk.utils import diary


class LegalHearing(Document):
	def validate(self):
		diary.validate_hearing(self)

	def after_insert(self):
		diary.after_hearing_insert(self)

	def on_update(self):
		if not self.flags.in_insert:
			diary.after_hearing_update(self)

	def on_trash(self):
		if self.status != "Scheduled":
			frappe.throw(
				_("A hearing with an outcome stays on the record. Cancel it instead of deleting it.")
			)

	def after_delete(self):
		from legal_desk.utils.matters import refresh_next_dates

		refresh_next_dates(self.matter)
