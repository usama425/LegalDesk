# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document

from legal_desk.utils import documents


class LegalDocument(Document):
	def validate(self):
		documents.validate_document(self)

	@frappe.whitelist()
	def upload_new_version(self, file_url: str, note: str | None = None):
		return documents.new_version(self.name, file_url, note).version

	@frappe.whitelist()
	def check_out(self):
		documents.check_out(self.name)

	@frappe.whitelist()
	def check_in(self, file_url: str | None = None, note: str | None = None):
		documents.check_in(self.name, file_url, note)
