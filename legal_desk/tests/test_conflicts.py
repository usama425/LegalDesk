# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe

from legal_desk.tests.base import LegalDeskTestCase
from legal_desk.tests.factories import client, conflict_check, new_matter
from legal_desk.utils import conflicts, documents, matters


class TestConflictChecks(LegalDeskTestCase):
	def test_acting_against_a_live_client_is_a_direct_conflict(self):
		new_matter(self.firm, client_name="Brightwater Shipping Ltd", adverse=["Kestrel Freight Ltd"])
		# the other side of that live case now wants to instruct the firm against our client
		check = conflict_check("Kestrel Freight Limited", [("Brightwater Shipping", "Adverse Party")])
		conflicts.run_check(check)
		self.assertEqual(check.status, "Possible Conflict")
		found = {(hit.matched_name, hit.conflict_type) for hit in check.results}
		self.assertIn(
			("Kestrel Freight Ltd", "Direct Conflict"), found
		)  # new client is adverse on a live matter
		self.assertIn(
			("Brightwater Shipping Ltd", "Direct Conflict"), found
		)  # acting against an active client
		self.assertGreaterEqual(check.hit_count, 2)

	def test_unrelated_names_find_nothing(self):
		check = conflict_check("Zephyrine Analytics", [("Quillworth Partners", "Adverse Party")])
		conflicts.run_check(check)
		self.assertEqual((check.status, check.hit_count), ("No Conflict Found", 0))

	def test_clearing_needs_reasons_and_waiving_needs_consent(self):
		new_matter(self.firm, client_name="Brightwater Shipping Ltd")
		check = conflict_check("Marlowe Retail", [("Brightwater Shipping", "Adverse Party")])
		conflicts.run_check(check)
		self.assertEqual(check.status, "Possible Conflict")
		with self.assertRaises(frappe.ValidationError):
			conflicts.decide(check, "Cleared")  # possible matches need a reason
		with self.assertRaises(frappe.ValidationError):
			conflicts.decide(check, "Waived", "Unrelated subject matter")  # no signed consent yet
		check.consent_document = documents._save_file("consent.txt", b"Brightwater consents in writing.")
		conflicts.decide(check, "Waived", "Unrelated subject matter; informed written consent on file.")
		self.assertEqual(frappe.db.get_value("Legal Conflict Check", check.name, "status"), "Waived")

	def test_names_of_a_decided_check_are_locked(self):
		check = conflict_check("Hawthorne Optics")
		conflicts.run_check(check)
		conflicts.decide(check, "Cleared", "Nothing found.")
		check.reload()
		check.prospective_client = "Someone Else Entirely"
		with self.assertRaises(frappe.ValidationError):
			check.save()

	def test_a_matter_opens_only_after_its_check_is_cleared(self):
		check = conflict_check("Juniper Dental Care")
		matter = frappe.get_doc(
			{
				"doctype": "Legal Matter",
				"matter_title": "Juniper Dental Care: surgery lease",
				"client": client("Juniper Dental Care"),
				"practice_area": "Real Estate",
				"billing_type": "Hourly",
				"responsible_lawyer": self.firm.lawyer.name,
				"conflict_check": check.name,
			}
		).insert()
		self.assertEqual(matter.status, "Intake")
		with self.assertRaises(frappe.ValidationError):
			matters.open_matter(matter.name)
		conflicts.run_check(check)
		conflicts.decide(check, "Cleared", "Only the client itself matched.")
		matters.open_matter(matter.name)
		self.assertEqual(frappe.db.get_value("Legal Matter", matter.name, "status"), "Open")
		self.assertEqual(frappe.db.get_value("Legal Client", matter.client, "status"), "Active")

	def test_matter_from_check_brings_the_client_and_the_other_side(self):
		check = conflict_check(
			"Orchard Bakeries Ltd", [("Hollis Mills", "Adverse Party")], practice_area="Litigation"
		)
		conflicts.run_check(check)
		conflicts.decide(check, "Cleared", "Reviewed: no conflict.")
		matter = conflicts.matter_from_check(check, self.firm.lawyer.name, "Litigation", "Orchard v Hollis")
		self.assertEqual(matter.status, "Intake")
		self.assertEqual(
			frappe.db.get_value("Legal Client", matter.client, "client_name"), "Orchard Bakeries Ltd"
		)
		self.assertEqual([(p.party_name, p.adverse) for p in matter.parties], [("Hollis Mills", 1)])
		self.assertEqual(frappe.db.get_value("Legal Conflict Check", check.name, "matter"), matter.name)
		with self.assertRaises(frappe.ValidationError):
			conflicts.matter_from_check(check, self.firm.lawyer.name)  # only one matter per check
