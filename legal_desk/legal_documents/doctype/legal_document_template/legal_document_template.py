# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils.jinja import validate_template


class LegalDocumentTemplate(Document):
	def validate(self):
		validate_template(self.body)
		validate_template(self.file_name or "")

	@frappe.whitelist()
	def preview(self, matter: str):
		from legal_desk.utils.documents import template_context
		from legal_desk.utils.permissions import require_matter_access

		require_matter_access(matter)
		return frappe.render_template(self.body, template_context(matter))
