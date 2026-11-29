# Copyright (c) 2026, Usama Abdullah and contributors
# For license information, please see license.txt

import frappe
from frappe.utils import add_days, cint, getdate, nowdate

from legal_desk.tests.base import LegalDeskTestCase
from legal_desk.tests.factories import COURT, hearing, new_matter
from legal_desk.utils import calculations as calc
from legal_desk.utils import diary
from legal_desk.utils.settings import court_calendar


def expected_due(rule_name: str, trigger_date):
	rule = frappe.get_doc("Legal Deadline Rule", rule_name)
	weekend, holidays = court_calendar(COURT)
	return calc.deadline_due(
		trigger_date, rule.days, rule.count, rule.direction, weekend, holidays, cint(rule.roll_to_court_day)
	)


def rule_deadlines(**filters):
	return {
		row.rule: row
		for row in frappe.get_all(
			"Legal Deadline",
			filters={"source": "Rule", **filters},
			fields=["name", "rule", "due_date", "status", "assigned_to"],
		)
	}


class TestDiary(LegalDeskTestCase):
	def test_opening_a_matter_creates_its_rule_deadlines(self):
		matter = new_matter(self.firm, practice_area="Litigation")
		rows = rule_deadlines(matter=matter.name)
		self.assertTrue({"Engagement Letter", "Limitation Check"} <= set(rows))
		self.assertEqual(
			getdate(rows["Engagement Letter"].due_date), expected_due("Engagement Letter", matter.open_date)
		)
		self.assertEqual(rows["Limitation Check"].assigned_to, self.firm.lawyer.user)
		corporate = new_matter(self.firm, practice_area="Corporate and Commercial")
		self.assertNotIn("Limitation Check", rule_deadlines(matter=corporate.name))  # litigation only

	def test_hearing_deadlines_move_with_the_hearing(self):
		matter = new_matter(self.firm, practice_area="Litigation")
		doc = hearing(matter.name, days_ahead=21)
		rows = rule_deadlines(hearing=doc.name)
		self.assertTrue(
			{"Written Submissions Before Hearing", "Brief the Client Before Hearing"} <= set(rows)
		)
		self.assertEqual(
			getdate(rows["Written Submissions Before Hearing"].due_date),
			expected_due("Written Submissions Before Hearing", doc.hearing_date),
		)
		doc.reload()
		doc.hearing_date = add_days(doc.hearing_date, 7)
		doc.save()
		moved = rule_deadlines(hearing=doc.name)
		self.assertEqual(
			getdate(moved["Written Submissions Before Hearing"].due_date),
			expected_due("Written Submissions Before Hearing", doc.hearing_date),
		)

	def test_adjournment_schedules_the_next_hearing(self):
		matter = new_matter(self.firm, practice_area="Litigation")
		today = hearing(matter.name)
		old_rules = list(rule_deadlines(hearing=today.name).values())
		result = diary.record_outcome(
			today.name, "Adjourned", "Adjourned at the defendant's request", next_date=add_days(nowdate(), 14)
		)
		self.assertEqual(frappe.db.get_value("Legal Hearing", today.name, "status"), "Adjourned")
		following = frappe.get_doc("Legal Hearing", result["next_hearing"])
		self.assertEqual((following.previous_hearing, following.status), (today.name, "Scheduled"))
		self.assertEqual(frappe.db.get_value("Legal Hearing", today.name, "next_hearing"), following.name)
		for row in old_rules:
			self.assertEqual(frappe.db.get_value("Legal Deadline", row.name, "status"), "Cancelled")
		self.assertTrue(rule_deadlines(hearing=following.name))  # the next hearing has its own
		self.assertTrue(
			frappe.db.exists("Legal Matter Update", {"matter": matter.name, "visibility": "Client"})
		)
		self.assertEqual(
			getdate(frappe.db.get_value("Legal Matter", matter.name, "next_hearing")),
			getdate(following.hearing_date),
		)

	def test_judgment_starts_the_appeal_clock(self):
		matter = new_matter(self.firm, practice_area="Litigation")
		doc = hearing(matter.name, hearing_type="Judgment")
		diary.record_outcome(doc.name, "Judgment Delivered", "Judgment for our client with costs")
		appeal = rule_deadlines(matter=matter.name)["Appeal After Judgment"]
		self.assertEqual(getdate(appeal.due_date), expected_due("Appeal After Judgment", doc.hearing_date))
		self.assertEqual(frappe.db.get_value("Legal Matter", matter.name, "stage"), "Judgment")

	def test_outcomes_wait_for_the_hearing_and_hearings_need_an_open_matter(self):
		matter = new_matter(self.firm)
		future = hearing(matter.name, days_ahead=5)
		with self.assertRaises(frappe.ValidationError):
			diary.record_outcome(future.name, "Order Made")
		with self.assertRaises(frappe.ValidationError):
			diary.record_outcome(hearing(matter.name, days_ahead=0, start_time="15:00:00").name, "Adjourned")
		intake = new_matter(self.firm, open_it=False)
		with self.assertRaises(frappe.ValidationError):
			hearing(intake.name, days_ahead=5)

	def test_deadlines_are_completed_with_the_button_only(self):
		matter = new_matter(self.firm, practice_area="Litigation")
		row = rule_deadlines(matter=matter.name)["Engagement Letter"]
		doc = frappe.get_doc("Legal Deadline", row.name)
		doc.status = "Done"
		with self.assertRaises(frappe.ValidationError):
			doc.save()
		diary.complete_deadline(row.name, "Letter signed and returned")
		values = frappe.db.get_value("Legal Deadline", row.name, ["status", "completed_by"], as_dict=True)
		self.assertEqual((values.status, values.completed_by), ("Done", "Administrator"))
