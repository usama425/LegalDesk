"""Test data for the integration tests: a small firm of its own (lawyers with logins, a court, clients), so
the tests never depend on real records. Everything goes through the same engine functions as the desk."""

import frappe
from frappe.utils import add_days, nowdate

from legal_desk.utils import billing, conflicts, matters

DOMAIN = "ldtest.example"
COURT = "LegalDesk Test Court"

SETTINGS = {
	"require_conflict_check": 1,
	"lawyers_can_clear": 0,
	"conflict_threshold": 80,
	"billing_increment": 0.1,
	"rounding": "Up",
	"max_hours_per_day": 16,
	"lock_time_after_days": 0,
	"allow_future_time": 0,
	"default_hourly_rate": 200,
	"payment_terms_days": 30,
	"tax_rate": 0,
	"tax_on_expenses": 0,
	"enable_client_portal": 1,
	"allow_client_uploads": 1,
	"show_invoices_on_portal": 1,
	"show_trust_on_portal": 1,
	"court_weekend_days": "Saturday\nSunday",
}


def reset_caches():
	frappe.clear_document_cache("LegalDesk Settings", "LegalDesk Settings")
	frappe.clear_document_cache("Legal Court", COURT)


def settings(**values):
	for key, value in {**SETTINGS, **values}.items():
		frappe.db.set_single_value("LegalDesk Settings", key, value)
	reset_caches()


def user(first: str, roles=(), website: bool = False) -> str:
	email = f"{first.lower()}@{DOMAIN}"
	if not frappe.db.exists("User", email):
		doc = frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": first,
				"last_name": "Tester",
				"send_welcome_email": 0,
				"user_type": "Website User" if website else "System User",
				"roles": [{"role": role} for role in roles],
			}
		)
		doc.flags.ignore_permissions = True
		doc.insert()
	return email


def timekeeper(first: str, classification="Associate", rate=250, roles=("Legal Lawyer",)):
	email = user(first, roles)
	name = frappe.db.get_value("Legal Timekeeper", {"user": email}, "name")
	if not name:
		doc = frappe.get_doc(
			{
				"doctype": "Legal Timekeeper",
				"full_name": f"{first} Tester",
				"initials": f"X{first[:4].upper()}",
				"user": email,
				"classification": classification,
				"standard_rate": rate,
				"cost_rate": round(rate / 3, 2),
				"annual_target_hours": 1600,
			}
		)
		doc.insert(ignore_permissions=True)
		name = doc.name
	return frappe._dict(name=name, user=email)


def sample_firm():
	"""Roles, masters and settings from the installer, a court open on weekdays, and five people."""
	from legal_desk.install import create_masters, create_roles, setup_settings

	create_roles()
	create_masters()
	setup_settings()
	settings()
	if not frappe.db.exists("Legal Court", COURT):
		frappe.get_doc(
			{
				"doctype": "Legal Court",
				"court_name": COURT,
				"court_type": "High Court",
				"courtrooms": "Court 1",
			}
		).insert(ignore_permissions=True)
	reset_caches()
	return frappe._dict(
		partner=timekeeper("Mara", "Partner", 400, ("Legal Managing Partner", "Legal Lawyer")),
		lawyer=timekeeper("Leo", "Associate", 250),
		other=timekeeper("Owen", "Associate", 250),
		clerk=timekeeper("Pia", "Paralegal", 100, ("Legal Staff",)),
		accounts=user("Ava", ("Legal Accounts",)),
	)


def client(name: str | None = None, **values) -> str:
	doc = frappe.get_doc(
		{
			"doctype": "Legal Client",
			"client_name": name or f"Testclient {frappe.generate_hash(length=8)}",
			"client_type": "Company",
			**values,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def party(name: str) -> str:
	existing = frappe.db.get_value("Legal Party", {"party_name": name}, "name")
	if existing:
		return existing
	doc = frappe.get_doc({"doctype": "Legal Party", "party_name": name, "party_type": "Company"})
	doc.insert(ignore_permissions=True)
	return doc.name


def conflict_check(prospective_client: str, terms=(), client_name: str | None = None, **values):
	doc = frappe.get_doc(
		{
			"doctype": "Legal Conflict Check",
			"prospective_client": prospective_client,
			"client": client_name,
			"practice_area": values.pop("practice_area", "Corporate and Commercial"),
			"search_terms": [{"party_name": name, "role": role} for name, role in terms],
			**values,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc


def new_matter(
	firm,
	client_name: str | None = None,
	adverse=(),
	practice_area: str = "Corporate and Commercial",
	lawyer=None,
	team=(),
	open_it: bool = True,
	**values,
):
	"""A matter whose conflict check has been run and cleared, opened unless ``open_it`` is False."""
	name = client_name or f"Testclient {frappe.generate_hash(length=8)}"
	client_id = client(name)
	check = conflict_check(
		name, [(p, "Adverse Party") for p in adverse], client_name=client_id, practice_area=practice_area
	)
	conflicts.run_check(check)
	conflicts.decide(check, "Cleared", "Reviewed in the test: no conflict.")
	lawyer = lawyer or firm.lawyer
	doc = frappe.get_doc(
		{
			"doctype": "Legal Matter",
			"matter_title": f"{name}: test matter",
			"client": client_id,
			"practice_area": practice_area,
			"billing_type": values.pop("billing_type", "Hourly"),
			"responsible_lawyer": lawyer.name,
			"conflict_check": check.name,
			"court": COURT,
			"team": [{"timekeeper": t.name, "team_role": "Associate"} for t in team],
			"parties": [{"party": party(p), "role": "Opposing Party", "adverse": 1} for p in adverse],
			**values,
		}
	)
	doc.insert(ignore_permissions=True)
	if open_it:
		matters.open_matter(doc.name)
	return frappe.get_doc("Legal Matter", doc.name)


def time_entry(matter: str, keeper, hours=1.0, days_ago: int = 1, **values):
	doc = frappe.get_doc(
		{
			"doctype": "Legal Time Entry",
			"matter": matter,
			"timekeeper": keeper.name,
			"entry_date": add_days(nowdate(), -days_ago),
			"hours": hours,
			"description": values.pop("description", "Drafting and reviewing"),
			**values,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc


def expense(matter: str, amount=35.0, days_ago: int = 1, **values):
	doc = frappe.get_doc(
		{
			"doctype": "Legal Expense",
			"matter": matter,
			"expense_type": values.pop("expense_type", "Courier"),
			"expense_date": add_days(nowdate(), -days_ago),
			"quantity": 1,
			"unit_cost": amount,
			"description": "Courier to the court",
			**values,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc


def invoice(matter: str, submit: bool = True, **values):
	doc = billing.make_invoice(matter, **values)
	if submit:
		doc.submit()
	return frappe.get_doc("Legal Invoice", doc.name)


def hearing(matter: str, days_ahead: int = 0, hearing_type: str = "Motion", **values):
	doc = frappe.get_doc(
		{
			"doctype": "Legal Hearing",
			"matter": matter,
			"hearing_date": add_days(nowdate(), days_ahead),
			"start_time": values.pop("start_time", "10:00:00"),
			"duration": 60,
			"hearing_type": hearing_type,
			**values,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc
