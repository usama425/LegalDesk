# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe

from legal_desk.tests.base import LegalDeskTestCase
from legal_desk.tests.factories import expense, invoice, new_matter, time_entry
from legal_desk.utils import billing


class TestTimeAndBilling(LegalDeskTestCase):
	def test_time_is_rounded_up_and_priced_from_the_matter_rate(self):
		matter = new_matter(self.firm, rate_overrides=[{"timekeeper": self.firm.lawyer.name, "rate": 300}])
		entry = time_entry(matter.name, self.firm.lawyer, hours=1.23)
		self.assertEqual((entry.billable_hours, entry.rate, entry.amount), (1.3, 300, 390))
		standard = time_entry(matter.name, self.firm.partner, hours=0.5)  # no override: standard rate
		self.assertEqual((standard.rate, standard.amount), (400, 200))

	def test_daily_hour_limit(self):
		matter = new_matter(self.firm)
		time_entry(matter.name, self.firm.other, hours=10, days_ago=3)
		with self.assertRaises(frappe.ValidationError):
			time_entry(matter.name, self.firm.other, hours=7, days_ago=3)

	def test_invoice_bills_the_work_and_cancelling_puts_it_back(self):
		matter = new_matter(self.firm)
		entry = time_entry(matter.name, self.firm.lawyer, hours=2)
		cost = expense(matter.name, 35)
		self.assertEqual(frappe.db.get_value("Legal Matter", matter.name, "unbilled_amount"), 535)
		bill = invoice(matter.name)
		self.assertEqual((bill.fees_total, bill.expenses_total, bill.grand_total), (500, 35, 535))
		self.assertEqual((bill.status, bill.outstanding_amount), ("Unpaid", 535))
		self.assertEqual(
			frappe.db.get_value("Legal Time Entry", entry.name, ["status", "invoice"]), ("Billed", bill.name)
		)
		self.assertEqual(frappe.db.get_value("Legal Expense", cost.name, "status"), "Billed")
		self.assertEqual(frappe.db.get_value("Legal Matter", matter.name, "unbilled_amount"), 0)
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc("Legal Time Entry", entry.name).delete()  # billed work cannot be deleted
		bill.cancel()
		self.assertEqual(frappe.db.get_value("Legal Time Entry", entry.name, "status"), "Unbilled")
		self.assertEqual(frappe.db.get_value("Legal Invoice", bill.name, "status"), "Cancelled")
		self.assertEqual(frappe.db.get_value("Legal Matter", matter.name, "unbilled_amount"), 535)

	def test_fee_cap_holds_the_matter_to_its_cap(self):
		matter = new_matter(self.firm, billing_type="Capped Fee", fee_cap=1000)
		time_entry(matter.name, self.firm.lawyer, hours=3, days_ago=2)
		time_entry(matter.name, self.firm.lawyer, hours=2, days_ago=1)
		first = invoice(matter.name)
		adjustments = [row for row in first.lines if row.line_type == "Adjustment"]
		self.assertEqual([row.amount for row in adjustments], [-250])
		self.assertEqual(first.fees_total, 1000)
		time_entry(matter.name, self.firm.lawyer, hours=1)
		second = invoice(matter.name, submit=False)  # the cap is used up
		self.assertEqual(second.fees_total, 0)

	def test_fixed_fee_is_billed_once(self):
		matter = new_matter(self.firm, billing_type="Fixed Fee", fixed_fee=5000)
		time_entry(matter.name, self.firm.lawyer, hours=4, days_ago=2)
		first = invoice(matter.name)
		self.assertEqual([row.line_type for row in first.lines], ["Fixed Fee", "Fee"])
		self.assertEqual((first.fees_total, first.lines[1].amount), (5000, 0))
		time_entry(matter.name, self.firm.lawyer, hours=1)
		second = invoice(matter.name, submit=False)
		self.assertNotIn("Fixed Fee", [row.line_type for row in second.lines])
		self.assertEqual(second.fees_total, 0)

	def test_contingency_work_is_never_billed_by_the_hour(self):
		matter = new_matter(
			self.firm, billing_type="Contingency", contingency_percent=30, practice_area="Personal Injury"
		)
		entry = time_entry(matter.name, self.firm.lawyer, hours=3)
		self.assertEqual((entry.billable, entry.amount), (0, 0))
		with self.assertRaises(frappe.ValidationError):
			billing.make_invoice(matter.name)  # nothing to bill

	def test_payments_settle_the_invoice_and_cannot_overpay(self):
		matter = new_matter(self.firm)
		time_entry(matter.name, self.firm.lawyer, hours=2)
		bill = invoice(matter.name)
		billing.record_payment(bill.name, 200, "Cash")
		self.assertEqual(
			frappe.db.get_value("Legal Invoice", bill.name, ["status", "outstanding_amount"]),
			("Partly Paid", 300),
		)
		with self.assertRaises(frappe.ValidationError):
			billing.record_payment(bill.name, 400, "Cash")
		billing.record_payment(bill.name, 300, "Cash")
		self.assertEqual(
			frappe.db.get_value("Legal Invoice", bill.name, ["status", "outstanding_amount"]), ("Paid", 0)
		)
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc("Legal Invoice", bill.name).cancel()  # cancel the payments first

	def test_write_off_takes_work_out_of_unbilled(self):
		matter = new_matter(self.firm)
		entry = time_entry(matter.name, self.firm.lawyer, hours=1)
		self.assertEqual(frappe.db.get_value("Legal Matter", matter.name, "unbilled_amount"), 250)
		billing.write_off_work("Legal Time Entry", [entry.name], "Goodwill: first meeting")
		self.assertEqual(frappe.db.get_value("Legal Time Entry", entry.name, "status"), "Written Off")
		self.assertEqual(frappe.db.get_value("Legal Matter", matter.name, "unbilled_amount"), 0)

	def test_ledes_1998b_export(self):
		matter = new_matter(self.firm, client_reference="ACME-77")
		time_entry(matter.name, self.firm.lawyer, hours=1.5, activity="Legal Research")
		expense(matter.name, 40)
		bill = invoice(matter.name)
		file_name, text = billing.ledes_file(bill.name)
		self.assertEqual(file_name, f"{bill.name}-LEDES1998B.txt")
		lines = text.splitlines()
		self.assertEqual(lines[0], "LEDES1998B[]")
		self.assertTrue(all(line.endswith("[]") for line in lines))
		rows = [line[:-2].split("|") for line in lines[2:]]
		self.assertEqual([len(row) for row in rows], [24, 24])
		self.assertEqual(sorted(row[9] for row in rows), ["E", "F"])  # EXP/FEE/INV_ADJ_TYPE
		self.assertIn("ACME-77", lines[2])
		self.assertIn("A102", lines[2] + lines[3])  # UTBMS activity code of Legal Research
