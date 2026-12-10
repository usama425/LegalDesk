"""Pure-logic tests: no database needed."""

from datetime import date, time, timedelta

try:
	from frappe.tests import UnitTestCase
except ImportError:  # Frappe 14 and 15
	from frappe.tests.utils import FrappeTestCase as UnitTestCase

from legal_desk.utils.calculations import (
	add_court_days,
	add_minutes,
	add_sent,
	aging_bucket,
	budget_used,
	cap_adjustment,
	check_outcome,
	classify_hit,
	collection_rate,
	deadline_due,
	entry_value,
	expense_amount,
	find_hits,
	fixed_fee_remaining,
	invoice_status,
	invoice_totals,
	is_court_day,
	ledes_1998b,
	money,
	name_tokens,
	normalize_name,
	parse_day_list,
	realization,
	reminder_due,
	resolve_rate,
	roll_to_court_day,
	round_hours,
	short_time,
	similarity,
	target_hours,
	to_time,
	trust_effect,
	trust_problem,
	utilization,
)

FRI = date(2026, 3, 13)  # a Friday
HOLIDAYS = [date(2026, 3, 16)]  # the Monday after


class TestBasics(UnitTestCase):
	def test_money_and_time(self):
		self.assertEqual(money(2.675), 2.68)
		self.assertEqual(to_time(timedelta(hours=9, minutes=30)), time(9, 30))
		self.assertEqual(parse_day_list("1, 7,7"), [7, 1])


class TestConflicts(UnitTestCase):
	def test_normalize(self):
		self.assertEqual(normalize_name("The Acme Widgets, Ltd."), "acme widgets")
		self.assertEqual(normalize_name("Société Générale S.A."), "societe generale")
		self.assertEqual(normalize_name("Smith & Jones LLP"), "smith jones")

	def test_similarity(self):
		self.assertEqual(similarity("Acme Widgets Limited", "ACME WIDGETS LTD"), 100)
		self.assertEqual(similarity("John Smith", "Smith, John"), 100)
		self.assertGreaterEqual(similarity("Acme", "Acme Holdings Group"), 85)
		self.assertGreaterEqual(similarity("Jon Smyth", "John Smith"), 80)
		self.assertEqual(similarity("IBM", "International Business Machines"), 85)
		self.assertLess(similarity("Acme Widgets", "Zenith Motors"), 50)
		self.assertEqual(similarity("Ltd", "Acme"), 0)

	def test_classification(self):
		self.assertEqual(classify_hit("Adverse Party", "Client", "Active"), "Direct Conflict")
		self.assertEqual(classify_hit("Adverse Party", "Client", "Former Client"), "Former Client")
		self.assertEqual(classify_hit("Client", "Client", "Active"), "Existing Client")
		self.assertEqual(classify_hit("Adverse Party", "Client Related Party"), "Related Party")
		self.assertEqual(
			classify_hit("Client", "Matter Party", adverse=True, matter_open=True), "Direct Conflict"
		)
		self.assertEqual(
			classify_hit("Client", "Matter Party", adverse=True, matter_open=False), "Possible Match"
		)
		self.assertEqual(
			classify_hit("Adverse Party", "Matter Party", adverse=True, matter_open=True), "Possible Match"
		)

	def test_find_hits_orders_by_seriousness(self):
		index = [
			{"name": "Northwind Traders Ltd", "source": "Client", "reference_doctype": "Legal Client", "reference_name": "CL-1", "client_status": "Active"},
			{"name": "Contoso Bank", "source": "Matter Party", "reference_doctype": "Legal Party", "reference_name": "PTY-1",
			 "matter": "MAT-1", "matter_status": "Open", "adverse": 1},
			{"name": "Fabrikam Inc", "source": "Client", "reference_doctype": "Legal Client", "reference_name": "CL-2", "client_status": "Former Client"},
		]  # fmt: skip
		hits = find_hits(
			[
				("Contoso Bank PLC", "Client"),
				("Northwind Traders", "Adverse Party"),
				("Fabrikam", "Adverse Party"),
			],
			index,
			80,
		)
		self.assertEqual(
			[h["conflict_type"] for h in hits], ["Direct Conflict", "Direct Conflict", "Former Client"]
		)
		self.assertEqual(check_outcome(hits), "Possible Conflict")
		self.assertEqual(
			check_outcome(find_hits([("Zenith Motors", "Adverse Party")], index, 80)), "No Conflict Found"
		)


class TestCourtDays(UnitTestCase):
	def test_court_days(self):
		self.assertFalse(is_court_day(date(2026, 3, 14)))
		self.assertFalse(is_court_day(date(2026, 3, 16), holidays=HOLIDAYS))
		self.assertEqual(roll_to_court_day(date(2026, 3, 14), holidays=HOLIDAYS), date(2026, 3, 17))
		self.assertEqual(roll_to_court_day(date(2026, 3, 14), step=-1), FRI)
		self.assertEqual(add_court_days(FRI, 2, holidays=HOLIDAYS), date(2026, 3, 18))
		self.assertEqual(add_court_days(date(2026, 3, 18), -2, holidays=HOLIDAYS), FRI)

	def test_deadline_rules(self):
		# 30 calendar days after a judgment on 13 Feb lands on Sunday 15 March: moved to Tuesday (Monday is a holiday)
		self.assertEqual(deadline_due(date(2026, 2, 13), 30, holidays=HOLIDAYS), date(2026, 3, 17))
		self.assertEqual(
			deadline_due(date(2026, 2, 13), 30, holidays=HOLIDAYS, roll=False), date(2026, 3, 15)
		)
		# 7 court days before a hearing on Wednesday 18 March
		self.assertEqual(
			deadline_due(date(2026, 3, 18), 7, "Court Days", "Before", holidays=HOLIDAYS), date(2026, 3, 6)
		)
		# a "before" deadline on a Sunday moves earlier, not later
		self.assertEqual(deadline_due(date(2026, 3, 22), 7, direction="Before"), FRI)

	def test_reminders(self):
		self.assertEqual(reminder_due(5, "7,1", ""), 7)
		self.assertIsNone(reminder_due(4, "7,1", "7"))
		self.assertEqual(reminder_due(1, "7,1", "7"), 1)
		self.assertIsNone(reminder_due(0, "7,1", "7,1"))
		self.assertIsNone(reminder_due(6, "7,1", "1"))
		self.assertEqual(add_sent("7", 1), "7,1")


class TestBilling(UnitTestCase):
	def test_rounding(self):
		self.assertEqual(round_hours(0.33), 0.4)
		self.assertEqual(round_hours(0.3), 0.3)
		self.assertEqual(round_hours(0.02), 0.1)
		self.assertEqual(round_hours(1.12, 0.25, "Nearest"), 1.0)
		self.assertEqual(round_hours(1.13, 0.25, "Nearest"), 1.25)
		self.assertEqual(round_hours(0, 0.1), 0.0)

	def test_rates(self):
		overrides = {"TK-001": 450}
		self.assertEqual(resolve_rate("TK-001", 300, 250, overrides)[0], 450)
		self.assertEqual(resolve_rate("TK-002", 300, 250, overrides)[0], 250)
		self.assertEqual(resolve_rate("TK-002", 300, None, overrides)[0], 300)
		self.assertEqual(resolve_rate("TK-003", 0, None, {}, 200), (200.0, "Firm default"))

	def test_entry_and_expense_values(self):
		self.assertEqual(entry_value(1.33, True, 300), (1.4, 420.0))
		self.assertEqual(entry_value(2, False, 300), (0.0, 0.0))
		self.assertEqual(expense_amount(120, 0.15, 10), (18.0, 19.8))

	def test_invoice_totals(self):
		lines = [
			{"line_type": "Fee", "hours": 2, "amount": 600},
			{"line_type": "Fee", "hours": 1.5, "amount": 300},
			{"line_type": "Adjustment", "amount": -100},
			{"line_type": "Expense", "amount": 50},
		]
		totals = invoice_totals(lines, discount_percent=10, tax_rate=15)
		self.assertEqual(
			(totals["fees_total"], totals["discount_amount"], totals["total_hours"]), (800.0, 80.0, 3.5)
		)
		self.assertEqual(totals["tax_amount"], 108.0)  # 15% of 720 (fees after discount, expenses untaxed)
		self.assertEqual(totals["grand_total"], 878.0)
		self.assertEqual(invoice_totals(lines, 10, 15, tax_on_expenses=True)["tax_amount"], 115.5)

	def test_fee_arrangements(self):
		self.assertEqual(cap_adjustment(10000, 8000, 3000), -1000.0)
		self.assertEqual(cap_adjustment(10000, 2000, 3000), 0.0)
		self.assertEqual(cap_adjustment(10000, 12000, 500), -500.0)
		self.assertEqual(fixed_fee_remaining(5000, 2000), 3000.0)
		self.assertEqual(fixed_fee_remaining(5000, 6000), 0.0)

	def test_invoice_status_and_aging(self):
		due = date(2026, 3, 31)
		self.assertEqual(invoice_status(1, 1000, 0, 0, due, date(2026, 3, 1)), "Unpaid")
		self.assertEqual(invoice_status(1, 1000, 400, 0, due, date(2026, 3, 1)), "Partly Paid")
		self.assertEqual(invoice_status(1, 1000, 400, 0, due, date(2026, 4, 2)), "Overdue")
		self.assertEqual(invoice_status(1, 1000, 1000, 0, due, date(2026, 4, 2)), "Paid")
		self.assertEqual(invoice_status(1, 1000, 600, 400, due, date(2026, 4, 2)), "Written Off")
		self.assertEqual(invoice_status(0, 1000, 0, 0, due, date(2026, 4, 2)), "Draft")
		self.assertEqual(
			[aging_bucket(d) for d in (0, 10, 45, 75, 120)],
			["Not Due", "1-30 Days", "31-60 Days", "61-90 Days", "Over 90 Days"],
		)


class TestTrust(UnitTestCase):
	def test_trust_rules(self):
		self.assertEqual(trust_effect("Deposit", 500), 500.0)
		self.assertEqual(trust_effect("Refund to Client", 200), -200.0)
		self.assertIsNone(trust_problem(0, "Deposit", 500))
		self.assertEqual(trust_problem(300, "Transfer to Invoice", 500)[0], "OVERDRAWN")
		self.assertEqual(
			trust_problem(900, "Transfer to Invoice", 500, invoice_outstanding=400)[0], "TOO_MUCH"
		)
		self.assertEqual(trust_problem(900, "Deposit", 0)[0], "AMOUNT")


class TestProductivity(UnitTestCase):
	def test_ratios(self):
		self.assertEqual(target_hours(1460, date(2026, 1, 1), date(2026, 1, 31)), 124.0)
		self.assertEqual(utilization(93, 124), 75.0)
		self.assertEqual(realization(9000, 10000), 90.0)
		self.assertEqual(collection_rate(4500, 9000), 50.0)
		self.assertEqual(budget_used(8500, 10000), 85.0)
		self.assertEqual(realization(100, 0), 0.0)


class TestLedes(UnitTestCase):
	def test_ledes_1998b(self):
		invoice = {
			"invoice_date": date(2026, 3, 31), "invoice_number": "INV-2026-00001", "client_id": "NWT",
			"matter_id": "MAT-2026-00001", "period_from": date(2026, 3, 1), "period_to": date(2026, 3, 31),
			"description": "Legal services | March", "law_firm_id": "12-3456789", "client_matter_id": "NW-77",
			"discount_amount": 30, "discount_percent": 10,
		}  # fmt: skip
		lines = [
			{"line_type": "Fee", "hours": 1.5, "rate": 200, "amount": 300, "entry_date": date(2026, 3, 2),
			 "task_code": "L110", "activity_code": "A101", "timekeeper_id": "JD", "timekeeper_name": "Doe, Jane",
			 "classification": "Partner", "description": "Review complaint"},
			{"line_type": "Expense", "amount": 25, "entry_date": date(2026, 3, 3), "expense_code": "E101", "description": "Copies"},
		]  # fmt: skip
		text = ledes_1998b(invoice, lines)
		rows = text.strip().split("\n")
		self.assertEqual(rows[0], "LEDES1998B[]")
		self.assertEqual(len(rows[1].rstrip("[]").split("|")), 24)
		first = rows[2].rstrip("[]").split("|")
		self.assertEqual(first[0], "20260331")
		self.assertEqual(first[4], "295.00")  # 300 + 25 - 30 discount
		self.assertEqual(first[7], "Legal services March")
		self.assertEqual(
			(first[9], first[10], first[12], first[20], first[22]), ("F", "1.5", "300.00", "200.00", "PT")
		)
		self.assertEqual(rows[3].split("|")[9], "E")
		discount = rows[4].rstrip("[]").split("|")
		self.assertEqual((discount[9], discount[12]), ("IF", "-30.00"))
		self.assertTrue(all(row.endswith("[]") for row in rows))


class TestNamesAndTimes(UnitTestCase):
	def test_name_tokens_drop_suffixes_titles_and_accents(self):
		self.assertEqual(name_tokens("Smith & Sons (Pvt.) Ltd."), ["smith", "sons"])
		self.assertEqual(name_tokens("Société Générale S.A."), ["societe", "generale"])
		self.assertEqual(name_tokens(None), [])

	def test_short_time_and_add_minutes(self):
		self.assertEqual(short_time(time(9, 5)), "09:05")
		self.assertEqual(short_time(timedelta(hours=14, minutes=30)), "14:30")
		self.assertEqual(add_minutes(time(23, 30), 45), time(0, 15))
		self.assertEqual(add_minutes(time(9, 0), None), time(9, 0))
