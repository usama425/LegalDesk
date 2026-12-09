# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from legal_desk.utils import emails
from legal_desk.utils.matters import update_matter_totals


class LegalMatterUpdate(Document):
	def validate(self):
		if not self.author and frappe.session.user != "Guest":
			self.author = frappe.session.user
		if self.visibility != "Client":
			self.notify_client = 0

	def after_insert(self):
		if (
			self.visibility == "Client"
			and cint(self.notify_client)
			and not self.emailed
			and emails.send_matter_update(self)
		):
			self.db_set("emailed", 1, update_modified=False)
		update_matter_totals(self.matter)

	def on_update(self):
		if (
			not self.flags.in_insert
			and self.visibility == "Client"
			and cint(self.notify_client)
			and not self.emailed
		) and emails.send_matter_update(self):
			self.db_set("emailed", 1, update_modified=False)
