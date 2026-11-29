# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from legal_desk.utils.permissions import STAFF_ROLES

ROLE_FOR = {
	"Partner": "Legal Lawyer",
	"Associate": "Legal Lawyer",
	"Of Counsel": "Legal Lawyer",
	"Trainee": "Legal Lawyer",
}


class LegalTimekeeper(Document):
	def validate(self):
		self.initials = re.sub(r"[^A-Za-z0-9]", "", self.initials or "").upper()
		if not 1 <= len(self.initials) <= 10:
			frappe.throw(_("The timekeeper ID uses 1 to 10 letters or digits."))
		if flt(self.standard_rate) < 0 or flt(self.cost_rate) < 0:
			frappe.throw(_("Rates cannot be negative."))
		if self.user in ("Administrator", "Guest"):
			frappe.throw(_("Link the timekeeper to a personal login."))
		if not self.email:
			self.email = frappe.db.get_value("User", self.user, "email")

	def on_update(self):
		"""A new timekeeper's login gets a LegalDesk role when it has none yet."""
		user = frappe.get_doc("User", self.user)
		if not {r.role for r in user.roles} & STAFF_ROLES:
			user.flags.ignore_permissions = True
			user.add_roles(ROLE_FOR.get(self.classification, "Legal Staff"))
