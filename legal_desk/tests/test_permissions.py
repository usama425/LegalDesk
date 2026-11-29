# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe

from legal_desk.portal_api import case_detail
from legal_desk.tests.base import LegalDeskTestCase
from legal_desk.tests.factories import invoice, new_matter, time_entry
from legal_desk.utils import matters
from legal_desk.utils.permissions import can_access_matter, invoice_website_permission, portal_matters


class TestMatterAccess(LegalDeskTestCase):
	def test_matters_are_need_to_know(self):
		firm = self.firm
		matter = new_matter(firm, team=[firm.clerk])
		self.assertTrue(can_access_matter(matter.name, user=firm.lawyer.user))  # responsible lawyer
		self.assertTrue(can_access_matter(matter.name, user=firm.clerk.user))  # on the team
		self.assertFalse(can_access_matter(matter.name, user=firm.other.user))  # another lawyer
		self.assertTrue(can_access_matter(matter.name, user=firm.partner.user))  # managing partner
		self.assertFalse(can_access_matter(matter.name, user=firm.accounts))
		self.assertTrue(can_access_matter(matter.name, user=firm.accounts, billing=True))
		frappe.db.set_value("Legal Matter", matter.name, "confidential", 1)
		self.assertFalse(can_access_matter(matter.name, user=firm.partner.user))
		self.assertTrue(can_access_matter(matter.name, user=firm.clerk.user))

	def test_ethical_wall(self):
		firm = self.firm
		matter = new_matter(
			firm, walled_users=[{"user": firm.accounts, "reason": "Acted for the other side"}]
		)
		self.assertFalse(can_access_matter(matter.name, user=firm.accounts, billing=True))
		doc = frappe.get_doc("Legal Matter", matter.name)
		doc.append("walled_users", {"user": firm.lawyer.user, "reason": "Mistake"})
		with self.assertRaises(frappe.ValidationError):
			doc.save()  # the responsible lawyer cannot be screened from their own matter

	def test_lists_and_documents_follow_the_matter(self):
		firm = self.firm
		matter = new_matter(firm)
		entry = time_entry(matter.name, firm.lawyer)
		frappe.set_user(firm.other.user)
		self.assertEqual(frappe.get_list("Legal Matter", filters={"name": matter.name}, pluck="name"), [])
		self.assertEqual(frappe.get_list("Legal Time Entry", filters={"name": entry.name}, pluck="name"), [])
		self.assertFalse(frappe.has_permission("Legal Matter", "read", doc=matter.name))
		frappe.set_user(firm.lawyer.user)
		self.assertEqual(
			frappe.get_list("Legal Matter", filters={"name": matter.name}, pluck="name"), [matter.name]
		)
		self.assertTrue(frappe.has_permission("Legal Matter", "read", doc=matter.name))

	def test_only_lawyers_open_matters(self):
		matter = new_matter(self.firm, open_it=False, team=[self.firm.clerk])
		frappe.set_user(self.firm.clerk.user)
		with self.assertRaises(frappe.PermissionError):
			matters.open_matter(matter.name)


class TestClientPortal(LegalDeskTestCase):
	def test_clients_see_only_what_is_shared(self):
		firm = self.firm
		shared = new_matter(firm, show_on_portal=1)
		hidden = frappe.get_doc(
			{
				"doctype": "Legal Matter",
				"matter_title": "Internal review",
				"client": shared.client,
				"practice_area": "Corporate and Commercial",
				"billing_type": "Hourly",
				"responsible_lawyer": firm.lawyer.name,
				"conflict_check": shared.conflict_check,
				"show_on_portal": 0,
			}
		).insert()
		matters.open_matter(hidden.name)
		other_client = new_matter(firm, show_on_portal=1)
		time_entry(shared.name, firm.lawyer, hours=1)
		own_invoice = invoice(shared.name)
		time_entry(other_client.name, firm.lawyer, hours=1)
		foreign_invoice = invoice(other_client.name)
		user = frappe.get_doc("Legal Client", shared.client).give_portal_access(
			"maria@ldtest.example", "Maria Tester"
		)
		self.assertEqual(portal_matters(user), [shared.name])
		self.assertTrue(invoice_website_permission(own_invoice, "print", user))
		self.assertFalse(invoice_website_permission(foreign_invoice, "print", user))
		frappe.set_user(user)
		detail = case_detail(shared.name)
		self.assertEqual(detail["matter"].name, shared.name)
		self.assertEqual([row.name for row in detail["invoices"]], [own_invoice.name])
		with self.assertRaises(frappe.PermissionError):
			case_detail(hidden.name)
