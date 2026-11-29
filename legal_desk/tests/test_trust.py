# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe

from legal_desk.tests.base import LegalDeskTestCase
from legal_desk.tests.factories import invoice, new_matter, time_entry
from legal_desk.utils import matters, trust


def trust_entry(matter, entry_type, amount, submit=True):
	doc = frappe.get_doc(
		{
			"doctype": "Legal Trust Entry",
			"client": matter.client,
			"matter": matter.name,
			"entry_type": entry_type,
			"amount": amount,
			"payment_mode": "Cash",
			"payee": "Court Fees Office" if entry_type == "Payment to Third Party" else None,
		}
	)
	doc.insert()
	if submit:
		doc.submit()
	return doc


class TestTrustMoney(LegalDeskTestCase):
	def test_retainer_pays_the_invoice(self):
		matter = new_matter(self.firm)
		trust.deposit(matter.name, 1000, "Cash")
		self.assertEqual(frappe.db.get_value("Legal Matter", matter.name, "trust_balance"), 1000)
		time_entry(matter.name, self.firm.lawyer, hours=2)
		bill = invoice(matter.name)
		transfer = trust.apply_trust(bill.name)
		self.assertEqual((transfer.amount, transfer.balance_after), (500, 500))
		self.assertEqual(
			frappe.db.get_value(
				"Legal Invoice", bill.name, ["trust_applied", "outstanding_amount", "status"]
			),
			(500, 0, "Paid"),
		)
		self.assertEqual(frappe.db.get_value("Legal Matter", matter.name, "trust_balance"), 500)
		self.assertEqual(frappe.db.get_value("Legal Client", matter.client, "trust_balance"), 500)

	def test_client_money_never_goes_below_zero(self):
		matter = new_matter(self.firm)
		trust.deposit(matter.name, 300, "Cash")
		with self.assertRaises(frappe.ValidationError):
			trust_entry(matter, "Refund to Client", 301)
		trust_entry(matter, "Payment to Third Party", 120)
		self.assertEqual(trust.matter_balance(matter.name), 180)

	def test_a_spent_deposit_cannot_be_cancelled(self):
		matter = new_matter(self.firm)
		deposit = trust.deposit(matter.name, 400, "Cash")
		trust_entry(matter, "Refund to Client", 250)
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc("Legal Trust Entry", deposit.name).cancel()

	def test_matter_closes_only_when_money_and_work_are_settled(self):
		matter = new_matter(self.firm)
		trust.deposit(matter.name, 200, "Cash")
		with self.assertRaises(frappe.ValidationError):
			matters.close_matter(matter.name, "Completed", force=True)  # client money still held
		trust_entry(matter, "Refund to Client", 200)
		time_entry(matter.name, self.firm.lawyer, hours=1)
		with self.assertRaises(frappe.ValidationError):
			matters.close_matter(matter.name, "Completed", force=True)  # unbilled work
		invoice(matter.name)
		with self.assertRaises(frappe.ValidationError):
			matters.close_matter(matter.name, "Completed")  # rule deadlines are still open
		matters.close_matter(matter.name, "Completed", force=True)
		self.assertEqual(frappe.db.get_value("Legal Matter", matter.name, "status"), "Closed")
		self.assertFalse(frappe.db.exists("Legal Deadline", {"matter": matter.name, "status": "Open"}))
		self.assertEqual(frappe.db.get_value("Legal Client", matter.client, "status"), "Former Client")
		with self.assertRaises(frappe.ValidationError):
			trust.deposit(matter.name, 50, "Cash")  # no new money on a closed matter
