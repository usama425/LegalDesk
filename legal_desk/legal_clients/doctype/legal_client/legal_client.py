# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, validate_email_address

from legal_desk.utils.calculations import name_tokens
from legal_desk.utils.permissions import CLIENT_ROLE


class LegalClient(Document):
	def validate(self):
		self.client_name = (self.client_name or "").strip()
		for field in ("email", "billing_email", "contact_email"):
			if self.get(field):
				self.set(field, self.get(field).strip().lower())
				validate_email_address(self.get(field), throw=True)
		if not self.client_code:
			self.client_code = self.make_code()
		self.client_code = re.sub(r"[^A-Za-z0-9-]", "", self.client_code).upper()[:20]
		if cint(self.payment_terms_days) < 0:
			frappe.throw(_("Payment terms cannot be negative."))
		users = set()
		for row in self.portal_users:
			if row.user in users:
				frappe.throw(_("Portal user row {0}: listed twice.").format(row.idx))
			users.add(row.user)
			if row.user in ("Administrator", "Guest"):
				frappe.throw(_("Portal user row {0}: choose a personal login.").format(row.idx))

	def make_code(self) -> str:
		words = name_tokens(self.client_name) or ["CLIENT"]
		base = ("".join(w[0] for w in words) if len(words) > 1 else words[0][:6]).upper()[:8]
		code, n = base, 1
		while frappe.db.exists("Legal Client", {"client_code": code, "name": ("!=", self.name or "")}):
			n += 1
			code = f"{base}{n}"
		return code

	def on_update(self):
		for row in self.portal_users:
			user = frappe.get_doc("User", row.user)
			if CLIENT_ROLE not in {r.role for r in user.roles}:
				user.flags.ignore_permissions = True
				user.add_roles(CLIENT_ROLE)

	@frappe.whitelist()
	def give_portal_access(self, email: str, full_name: str | None = None):
		"""Create (or reuse) a website login for an email and add it to the client's portal users."""
		frappe.has_permission(self.doctype, "write", self, throw=True)
		email = (email or "").strip().lower()
		validate_email_address(email, throw=True)
		user = frappe.db.get_value("User", {"name": email}) or frappe.db.get_value("User", {"email": email})
		if not user:
			first, _sep, last = (full_name or self.contact_person or email.split("@")[0]).partition(" ")
			new_user = frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": first,
					"last_name": last,
					"user_type": "Website User",
					"send_welcome_email": 0 if frappe.flags.in_legal_demo or frappe.flags.in_test else 1,
					"roles": [{"role": CLIENT_ROLE}],
				}
			)
			new_user.flags.ignore_permissions = True
			new_user.insert()
			user = new_user.name
		if user not in [row.user for row in self.portal_users]:
			self.append("portal_users", {"user": user, "receives_updates": 1, "can_upload": 1})
			self.save()
		return user
