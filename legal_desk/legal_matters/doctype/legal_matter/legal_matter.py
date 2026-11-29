# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

from frappe.model.document import Document

from legal_desk.utils import matters


class LegalMatter(Document):
	def validate(self):
		matters.validate_matter(self)

	def on_update(self):
		matters.update_client_summary(self.client)
		before = self.get_doc_before_save()
		if before and before.client != self.client:
			matters.update_client_summary(before.client)
