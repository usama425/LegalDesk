# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document

from legal_desk.utils import conflicts


class LegalConflictCheck(Document):
	def validate(self):
		conflicts.validate(self)

	@frappe.whitelist()
	def run_check(self):
		frappe.has_permission(self.doctype, "write", self, throw=True)
		conflicts.run_check(self)
		return self.status

	@frappe.whitelist()
	def decide(self, decision: str, notes: str | None = None):
		conflicts.decide(self, decision, notes)
		return self.status

	@frappe.whitelist()
	def reopen(self):
		conflicts.reopen(self)
		return self.status

	@frappe.whitelist()
	def create_matter(
		self, responsible_lawyer: str, practice_area: str | None = None, matter_title: str | None = None
	):
		frappe.has_permission("Legal Matter", "create", throw=True)
		return conflicts.matter_from_check(self, responsible_lawyer, practice_area, matter_title).name
