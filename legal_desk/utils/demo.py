"""Sample data: a small law firm with three months of history.

It goes through the same code as real use: every matter starts with a conflict check (one prospective
client turns out to be the other side of a live case and is declined; another is waived with consent),
matters are opened by the engine (which creates the rule deadlines), hearing outcomes are recorded
(adjournments create the next hearing, a judgment starts the appeal clock), time and expenses are billed,
paid, or paid from trust, and documents are filed with versions.
"""

import random
from datetime import datetime, timedelta

import frappe
from frappe import _
from frappe.utils import add_days, getdate, nowdate

from legal_desk.utils import billing, conflicts, diary, documents, matters, trust
from legal_desk.utils.notify import notify

DOMAIN = "hartleymehta.example"
PEOPLE = [
	# first, last, classification, rate, cost, roles
	("Eleanor", "Hartley", "Partner", 450, 180, ["Legal Managing Partner", "Legal Lawyer"]),
	("Rajiv", "Mehta", "Partner", 400, 160, ["Legal Lawyer"]),
	("Sofia", "Alvarez", "Associate", 280, 95, ["Legal Lawyer"]),
	("Daniel", "Okoye", "Associate", 250, 85, ["Legal Lawyer"]),
	("Grace", "Lin", "Paralegal", 120, 45, ["Legal Staff"]),
]

COURTS = [
	("High Court, Commercial Division", "High Court", "Metro City", (10, 41)),
	("Central District Court", "District Court", "Metro City", (10, 41)),
	("Employment Tribunal", "Tribunal", "Metro City", ()),
]

NARRATIVES = {
	"Litigation": [
		"Review of defence and counterclaim; note to client on next steps",
		"Drafting witness statement of the managing director",
		"Call with client on settlement options",
		"Preparing the hearing bundle and index",
		"Research on contractual limitation clauses",
		"Correspondence with opposing counsel on disclosure",
		"Attendance at court for the hearing",
	],
	"Corporate and Commercial": [
		"Review of facility agreement and security documents",
		"Drafting disclosure letter",
		"Due diligence on target's material contracts",
		"Call with client's CFO on conditions precedent",
		"Revising share purchase agreement following comments",
		"Board minutes and completion checklist",
	],
	"Family": [
		"Meeting with client on financial disclosure",
		"Drafting Form E and schedule of assets",
		"Letter to the other side's solicitors on child arrangements",
		"Preparing for the first directions appointment",
	],
	"Intellectual Property": [
		"Claim chart comparing the patent claims with the infringing product",
		"Instructing the technical expert",
		"Review of the defendant's invalidity arguments",
		"Preparing for judgment hand-down",
	],
	"Employment": [
		"Review of the claimant's ET1 and grounds of claim",
		"Drafting the ET3 response",
		"Interview with the line manager",
		"Preparing the list of documents",
	],
	"Personal Injury": [
		"Obtaining medical records",
		"Drafting the letter of claim",
		"Call with the client on recovery and losses",
	],
	"Real Estate": [
		"Review of lease and title documents",
		"Negotiating lease terms",
		"Completion formalities",
	],
}


def create_sample_firm():
	if frappe.db.count("Legal Matter") or frappe.db.count("Legal Client"):
		frappe.throw(
			_("Sample data can only be loaded into a firm without clients or matters."), title=_("Not Empty")
		)
	frappe.enqueue(
		"legal_desk.utils.demo.build",
		queue="long",
		timeout=1800,
		enqueue_after_commit=True,
		now=bool(frappe.flags.in_test),
		notify_user=frappe.session.user,
	)
	return _(
		"The sample firm is being created in the background. You will get a notification when it is ready (about a minute)."
	)


def build(notify_user: str | None = None):
	frappe.flags.in_legal_demo = True
	try:
		summary = _build(random.Random(11), getdate(nowdate()))
		frappe.db.commit()
	except Exception:
		frappe.db.rollback()
		frappe.flags.in_legal_demo = False
		frappe.log_error(title="LegalDesk: sample data failed")
		if notify_user:
			notify([notify_user], _("Sample data could not be created. See the Error Log."))
		raise
	frappe.flags.in_legal_demo = False
	if notify_user:
		notify(
			[notify_user],
			_("Sample firm ready: {matters} matters, {hours} hours of time, {invoices} invoices.").format(
				**summary
			),
			doctype="Legal Matter",
		)
	return summary


def _build(rng: random.Random, today) -> dict:
	settings = frappe.get_single("LegalDesk Settings")
	settings.update(
		{
			"firm_name": "Hartley & Mehta LLP",
			"firm_id": "HM-2026-001",
			"phone": "+1 555 0142",
			"email": f"office@{DOMAIN}",
		}
	)
	settings.flags.ignore_permissions = True
	settings.save()
	keepers = _people()
	_courts(today)
	clients = _clients()
	parties = _parties()
	cases = _matters(rng, today, keepers, clients, parties)
	_conflict_examples(clients)
	hours = _time_and_expenses(rng, today, cases, keepers)
	invoices = _billing(today, cases)
	_hearings(today, cases)
	_documents(cases)
	_updates(today, cases)
	for case in cases.values():
		matters.update_matter_totals(case["name"])
		matters.refresh_next_dates(case["name"])
	_close_finished(cases)
	return {"matters": len(cases), "hours": round(hours), "invoices": invoices}


# ---------------------------------------------------------------------------------------------- people and places
def _people() -> dict:
	keepers = {}
	for first, last, classification, rate, cost, roles in PEOPLE:
		email = f"{first.lower()}.{last.lower()}@{DOMAIN}"
		if not frappe.db.exists("User", email):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": first,
					"last_name": last,
					"send_welcome_email": 0,
					"roles": [{"role": r} for r in roles],
				}
			).insert(ignore_permissions=True)
		name = frappe.db.get_value("Legal Timekeeper", {"user": email}, "name")
		if not name:
			doc = frappe.get_doc(
				{
					"doctype": "Legal Timekeeper",
					"full_name": f"{first} {last}",
					"initials": f"{first[0]}{last[0]}",
					"user": email,
					"classification": classification,
					"standard_rate": rate,
					"cost_rate": cost,
					"annual_target_hours": 1400 if classification == "Partner" else 1600,
					"bar_number": f"BAR-{rate}{len(last)}" if classification != "Paralegal" else None,
				}
			)
			doc.insert(ignore_permissions=True)
			name = doc.name
		keepers[first] = frappe._dict(name=name, user=email)
	accounts = f"tom.becker@{DOMAIN}"
	if not frappe.db.exists("User", accounts):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": accounts,
				"first_name": "Tom",
				"last_name": "Becker",
				"send_welcome_email": 0,
				"roles": [{"role": "Legal Accounts"}],
			}
		).insert(ignore_permissions=True)
	return keepers


def _weekday(day, offset):
	day = add_days(day, offset)
	while getdate(day).weekday() >= 5:
		day = add_days(day, 1)
	return getdate(day)


def _courts(today):
	for name, kind, city, holiday_offsets in COURTS:
		if not frappe.db.exists("Legal Court", name):
			frappe.get_doc(
				{
					"doctype": "Legal Court",
					"court_name": name,
					"court_type": kind,
					"jurisdiction": city,
					"courtrooms": "Court 1\nCourt 2\nCourt 3",
					"holidays": [
						{"holiday_date": _weekday(today, o), "description": "Court holiday"}
						for o in holiday_offsets
					],
				}
			).insert(ignore_permissions=True)


def _clients() -> dict:
	rows = [
		(
			"Northwind Traders Ltd",
			"Company",
			"Northwind Trading",
			[("Northwind Holdings plc", "Parent Company"), ("James Whitfield", "Director")],
			0,
		),
		("Contoso Bank plc", "Company", "", [("Contoso Insurance Ltd", "Affiliate")], 5),
		("Fabrikam Industries", "Company", "", [], 0),
		("Adventure Works Cycles", "Company", "AdventureWorks", [], 0),
		("Helena Novak", "Individual", "Helena Kowalski", [], 0),
		("Litware Software", "Company", "", [], 10),
		("Proseware Health", "Company", "", [], 0),
		("Marcus Reid", "Individual", "", [], 0),
	]
	clients = {}
	for name, kind, aliases, related, discount in rows:
		doc = frappe.get_doc(
			{
				"doctype": "Legal Client",
				"client_name": name,
				"client_type": kind,
				"aliases": aliases,
				"email": f"legal@{name.split()[0].lower()}.example",
				"billing_email": f"accounts@{name.split()[0].lower()}.example",
				"contact_person": "Maria Lopez" if name.startswith("Northwind") else None,
				"discount_percent": discount,
				"ledes_billing": 1 if name.startswith("Contoso") else 0,
				"related_parties": [{"party_name": p, "relationship": r} for p, r in related],
			}
		)
		doc.insert(ignore_permissions=True)
		clients[name.split()[0]] = doc.name
	frappe.get_doc("Legal Client", clients["Northwind"]).give_portal_access(
		"maria.lopez@northwind.example", "Maria Lopez"
	)
	return clients


def _parties() -> dict:
	rows = [
		("Zenith Logistics Ltd", "Company", "Zenith Freight"),
		("Stark & Partners", "Law Firm", ""),
		("Vandelay Imports", "Company", ""),
		("Peter Novak", "Individual", ""),
		("Acme Patent Holdings", "Company", ""),
		("Wayne Clarke", "Individual", ""),
		("City Transport Authority", "Government", "CTA"),
		("Brightline Solicitors", "Law Firm", ""),
		("Globex Corporation", "Company", ""),
	]
	parties = {}
	for name, kind, aliases in rows:
		doc = frappe.get_doc(
			{"doctype": "Legal Party", "party_name": name, "party_type": kind, "aliases": aliases}
		)
		doc.insert(ignore_permissions=True)
		parties[name.split()[0]] = doc.name
	return parties


# ---------------------------------------------------------------------------------------------- matters
CASES = [
	# key, client, title, practice area, billing, extra, lead, team, days open, court, parties [(party key, role)]
	("NW", "Northwind", "Northwind v Zenith Logistics: unpaid freight claim", "Litigation", "Hourly", {"budget_amount": 60000, "case_number": "HC-COM-2026-0412"},
	 "Rajiv", ["Sofia", "Grace"], 92, "High Court, Commercial Division", [("Zenith", "Defendant"), ("Stark", "Opposing Counsel")]),
	("CB", "Contoso", "Contoso Bank: syndicated loan facility", "Corporate and Commercial", "Capped Fee", {"fee_cap": 15000, "client_reference": "CB-LEGAL-7781"},
	 "Eleanor", ["Daniel"], 55, None, []),
	("FB", "Fabrikam", "Fabrikam: acquisition of Vandelay Imports", "Corporate and Commercial", "Fixed Fee", {"fixed_fee": 25000, "confidential": 1},
	 "Eleanor", ["Sofia"], 42, None, [("Vandelay", "Opposing Party")]),
	("HN", "Helena", "Novak v Novak: divorce and financial remedies", "Family", "Hourly", {"case_number": "CDC-FAM-2026-0099"},
	 "Sofia", ["Grace"], 70, "Central District Court", [("Peter", "Respondent")]),
	("LW", "Litware", "Litware v Acme Patent Holdings: patent infringement", "Intellectual Property", "Hourly", {"case_number": "HC-IP-2025-1187"},
	 "Rajiv", ["Daniel"], 88, "High Court, Commercial Division", [("Acme", "Defendant"), ("Brightline", "Opposing Counsel")]),
	("PH", "Proseware", "Clarke v Proseware Health: unfair dismissal", "Employment", "Hourly", {"case_number": "ET-2026-3341"},
	 "Daniel", ["Grace"], 35, "Employment Tribunal", [("Wayne", "Applicant")]),
	("MR", "Marcus", "Reid v City Transport Authority: road traffic injury", "Personal Injury", "Contingency", {"contingency_percent": 30, "case_number": "CDC-CIV-2026-0207"},
	 "Sofia", [], 60, "Central District Court", [("City", "Defendant")]),
	("AW", "Adventure", "Adventure Works: warehouse lease", "Real Estate", "Fixed Fee", {"fixed_fee": 6000},
	 "Eleanor", ["Grace"], 80, None, [("Globex", "Opposing Party")]),
]  # fmt: skip


def _matters(rng, today, keepers, clients, parties) -> dict:
	cases = {}
	for (
		key,
		client_key,
		title,
		area,
		billing_type,
		extra,
		lead,
		team,
		days_open,
		court,
		case_parties,
	) in CASES:
		client = clients[client_key]
		client_name = frappe.db.get_value("Legal Client", client, "client_name")
		check = frappe.get_doc(
			{
				"doctype": "Legal Conflict Check",
				"prospective_client": client_name,
				"client": client,
				"practice_area": area,
				"matter_description": title,
				"search_terms": [
					{
						"party_name": frappe.db.get_value("Legal Party", parties[p], "party_name"),
						"role": "Opposing Counsel" if role == "Opposing Counsel" else "Adverse Party",
					}
					for p, role in case_parties
				],
			}
		)
		check.insert(ignore_permissions=True)
		conflicts.run_check(check)
		conflicts.decide(
			check, "Cleared", _("Matches reviewed: none are conflicts.") if check.hit_count else None
		)
		doc = frappe.get_doc(
			{
				"doctype": "Legal Matter",
				"matter_title": title,
				"client": client,
				"practice_area": area,
				"billing_type": billing_type,
				"responsible_lawyer": keepers[lead].name,
				"originating_lawyer": keepers["Eleanor"].name,
				"conflict_check": check.name,
				"court": court,
				"stage": "Pleadings" if court else "Transaction",
				"description": f"<p>{title}.</p>",
				"team": [
					{"timekeeper": keepers[t].name, "team_role": "Paralegal" if t == "Grace" else "Associate"}
					for t in team
				],
				"parties": [{"party": parties[p], "role": role, "adverse": 1} for p, role in case_parties],
				"walled_users": [
					{"user": keepers["Daniel"].user, "reason": "Advised Vandelay Imports in 2024"}
				]
				if key == "FB"
				else [],
				"client_status": "We are preparing the next steps and will update you after the next hearing."
				if court
				else "Work is under way.",
				**extra,
			}
		)
		doc.insert(ignore_permissions=True)
		frappe.db.set_value(
			"Legal Matter", doc.name, "open_date", add_days(today, -days_open), update_modified=False
		)
		frappe.db.set_value("Legal Conflict Check", check.name, "matter", doc.name, update_modified=False)
		matters.open_matter(doc.name)
		for name in frappe.get_all(
			"Legal Deadline",
			filters={"matter": doc.name, "status": "Open", "due_date": ("<", today)},
			pluck="name",
		):
			diary.set_deadline_status(name, "Done")
		cases[key] = {
			"name": doc.name,
			"area": area,
			"team": [lead, *team],
			"days_open": days_open,
			"billing": billing_type,
			"court": court,
		}
	return cases


def _conflict_examples(clients):
	# the defendant of a live case wants to instruct the firm: a direct conflict, declined
	check = frappe.get_doc(
		{
			"doctype": "Legal Conflict Check",
			"prospective_client": "Zenith Freight Limited",
			"practice_area": "Litigation",
			"matter_description": "Defend a claim for unpaid freight charges",
			"search_terms": [{"party_name": "Northwind Trading Ltd", "role": "Adverse Party"}],
		}
	)
	check.insert(ignore_permissions=True)
	conflicts.run_check(check)
	conflicts.decide(check, "Declined", "We act for Northwind against Zenith in a live claim.")
	# acting against a client's affiliate: waived with written consent
	consent = documents._save_file(
		"consent-contoso.txt", b"Contoso Bank plc consents to Hartley & Mehta acting for Initech LLC."
	)
	check = frappe.get_doc(
		{
			"doctype": "Legal Conflict Check",
			"prospective_client": "Initech LLC",
			"practice_area": "Corporate and Commercial",
			"matter_description": "Review of an insurance claim settlement",
			"search_terms": [{"party_name": "Contoso Insurance", "role": "Adverse Party"}],
		}
	)
	check.insert(ignore_permissions=True)
	conflicts.run_check(check)
	check.consent_document = consent
	conflicts.decide(check, "Waived", "Unrelated subject matter; Contoso Bank gave informed written consent.")
	# a new instruction waiting for the check to be run
	frappe.get_doc(
		{
			"doctype": "Legal Conflict Check",
			"prospective_client": "Northwind Traders Ltd",
			"client": clients["Northwind"],
			"practice_area": "Employment",
			"matter_description": "Review of the employee handbook and policies",
		}
	).insert(ignore_permissions=True)


# ---------------------------------------------------------------------------------------------- work
def _time_and_expenses(rng, today, cases, keepers) -> float:
	total = 0.0
	used = {}
	activities = frappe.get_all("Legal Activity", filters={"billable_by_default": 1}, pluck="name")
	for case in cases.values():
		narratives = NARRATIVES.get(case["area"], NARRATIVES["Litigation"])
		for offset in range(case["days_open"] - 1, 0, -1):
			day = add_days(today, -offset)
			if getdate(day).weekday() >= 5:
				continue
			for person in case["team"]:
				if rng.random() > 0.33:
					continue
				hours = round(rng.choice([0.3, 0.5, 0.8, 1.0, 1.2, 1.5, 2.0, 2.5, 3.0, 4.0]), 2)
				key = (person, str(day))
				if used.get(key, 0) + hours > 9:
					continue
				used[key] = used.get(key, 0) + hours
				doc = frappe.get_doc(
					{
						"doctype": "Legal Time Entry",
						"matter": case["name"],
						"timekeeper": keepers[person].name,
						"entry_date": day,
						"hours": hours,
						"activity": rng.choice(activities),
						"description": rng.choice(narratives),
						"billable": 0 if rng.random() < 0.08 else 1,
					}
				)
				doc.insert(ignore_permissions=True)
				total += hours
		for _i in range(rng.randint(2, 4)):
			kind = (
				rng.choice(["Photocopying", "Courier", "Court Fees", "Online Research"])
				if case["court"]
				else rng.choice(["Courier", "Online Research", "Photocopying"])
			)
			quantity, cost = {
				"Photocopying": (rng.randint(80, 600), 0.15),
				"Courier": (1, 35),
				"Court Fees": (1, rng.choice([250, 480, 900])),
				"Online Research": (1, 60),
			}[kind]
			frappe.get_doc(
				{
					"doctype": "Legal Expense",
					"matter": case["name"],
					"expense_date": add_days(today, -rng.randint(5, max(case["days_open"] - 2, 6))),
					"expense_type": kind,
					"quantity": quantity,
					"unit_cost": cost,
					"description": {
						"Photocopying": "Copies of the bundle",
						"Courier": "Courier to the court / the other side",
						"Court Fees": "Court fee on filing",
						"Online Research": "Law database search",
					}[kind],
				}
			).insert(ignore_permissions=True)
	return total


def _invoice(matter: str, up_to, invoice_date=None):
	invoice = billing.make_invoice(matter, up_to=up_to, invoice_date=invoice_date or up_to)
	invoice.submit()
	return invoice


def _billing(today, cases) -> int:
	count = 0
	nw = cases["NW"]["name"]
	trust.deposit(nw, 10000, "Bank Transfer", "RET-NW-01", add_days(today, -90), "Retainer")
	first = _invoice(nw, add_days(today, -45))
	trust.apply_trust(first.name)
	if frappe.db.get_value("Legal Invoice", first.name, "outstanding_amount") > 0:
		billing.record_payment(
			first.name,
			frappe.db.get_value("Legal Invoice", first.name, "outstanding_amount"),
			"Bank Transfer",
			"NW-PAY-1",
			add_days(today, -30),
		)
	second = _invoice(nw, add_days(today, -14))
	billing.record_payment(
		second.name, round(second.grand_total / 2, 2), "Bank Transfer", "NW-PAY-2", add_days(today, -5)
	)
	count += 2
	count += 1 if _invoice(cases["CB"]["name"], add_days(today, -7)) else 0
	fb = cases["FB"]["name"]
	trust.deposit(fb, 30000, "Bank Transfer", "RET-FB-01", add_days(today, -40), "Fixed fee paid in advance")
	fixed = _invoice(fb, add_days(today, -10))
	trust.apply_trust(fixed.name)
	count += 1
	_invoice(cases["HN"]["name"], add_days(today, -40))
	count += 1
	lw = _invoice(cases["LW"]["name"], add_days(today, -20))
	billing.record_payment(lw.name, lw.grand_total, "Cheque", "CHQ-55102", add_days(today, -6))
	count += 1
	aw = cases["AW"]["name"]
	lease = _invoice(aw, today)
	billing.record_payment(lease.name, lease.grand_total, "Bank Transfer", "AW-PAY-1", today)
	count += 1
	return count


def _hearings(today, cases):
	def hearing(case, offset, kind, at="10:00:00", courtroom="Court 2"):
		doc = frappe.get_doc(
			{
				"doctype": "Legal Hearing",
				"matter": cases[case]["name"],
				"hearing_date": add_days(today, offset),
				"start_time": at,
				"duration": 90 if kind in ("Trial", "Evidence") else 45,
				"hearing_type": kind,
				"courtroom": courtroom,
				"notify_client": 1,
				"agenda": {
					"First Appearance": "Directions",
					"Motion": "Application for specific disclosure",
					"Judgment": "Hand-down of judgment",
				}.get(kind, kind),
			}
		)
		doc.insert(ignore_permissions=True)
		return doc

	def done_before(case, day):
		for name in frappe.get_all(
			"Legal Deadline",
			filters={"matter": cases[case]["name"], "status": "Open", "due_date": ("<", day)},
			pluck="name",
		):
			diary.set_deadline_status(name, "Done")

	first = hearing("NW", -70, "First Appearance")
	diary.record_outcome(
		first.name,
		"Order Made",
		"<p>Directions given: disclosure within 28 days, witness statements within 56 days.</p>",
		share=1,
	)
	motion = hearing("NW", -30, "Motion")
	diary.record_outcome(
		motion.name,
		"Adjourned",
		"<p>The judge adjourned the application for lack of time.</p>",
		next_date=_weekday(today, 6),
		next_time="11:00:00",
		share=1,
	)
	judgment = hearing("LW", -20, "Judgment", "14:00:00", "Court 5")
	diary.record_outcome(
		judgment.name,
		"Judgment Delivered",
		"<p>Judgment for Litware: the patent is valid and infringed. Damages to be assessed.</p>",
		share=1,
	)
	hearing("HN", 12, "Mention", "09:30:00", "Court 1")
	hearing("PH", 3, "Mention", "10:00:00", "Hearing Room 4")
	hearing("MR", 30, "Trial", "10:00:00", "Court 3")
	for case in ("NW", "LW", "HN", "PH", "MR"):
		done_before(case, getdate(today))
	frappe.get_doc(
		{
			"doctype": "Legal Deadline",
			"title": "Exchange witness statements",
			"matter": cases["PH"]["name"],
			"due_date": add_days(today, 8),
			"deadline_type": "Court Filing",
			"priority": "High",
		}
	).insert(ignore_permissions=True)


def _documents(cases):
	nw = cases["NW"]["name"]
	claim = documents.create_document(
		nw,
		"Particulars of Claim",
		"particulars-of-claim.txt",
		b"PARTICULARS OF CLAIM\n\nDraft 1.",
		category="Pleading",
		shared_with_client=1,
	)
	new_file = documents._save_file("particulars-of-claim-v2.txt", b"PARTICULARS OF CLAIM\n\nAs filed.")
	claim.file = new_file
	claim.flags.version_note = "As filed at court"
	claim.save(ignore_permissions=True)
	documents.create_document(
		nw,
		"Witness Statement of James Whitfield",
		"witness-statement-whitfield.txt",
		b"WITNESS STATEMENT\n\nDraft.",
		category="Evidence",
		confidentiality="Confidential",
	)
	documents.create_document(
		nw,
		"Counsel's Opinion on Merits",
		"counsel-opinion.txt",
		b"OPINION\n\nPrivileged and confidential.",
		category="Opinion",
		confidentiality="Privileged",
	)
	documents.create_document(
		cases["LW"]["name"],
		"Judgment",
		"judgment.txt",
		b"JUDGMENT\n\nThe claim succeeds.",
		category="Judgment",
		shared_with_client=1,
	)
	documents.create_document(
		cases["FB"]["name"],
		"Share Purchase Agreement (Draft)",
		"spa-draft.txt",
		b"SHARE PURCHASE AGREEMENT",
		category="Contract",
	)
	documents.generate_from_template(cases["HN"]["name"], "Engagement Letter")


def _updates(today, cases):
	for case, title, text in (
		(
			"NW",
			"Disclosure completed",
			"<p>Both sides have exchanged their documents. We are reviewing Zenith's disclosure.</p>",
		),
		(
			"HN",
			"Financial statements exchanged",
			"<p>Your Form E and Mr Novak's have been exchanged. We will review his figures with you.</p>",
		),
		(
			"LW",
			"Judgment in your favour",
			"<p>The court found the patent valid and infringed. We will discuss damages and the defendant's possible appeal.</p>",
		),
	):
		frappe.get_doc(
			{
				"doctype": "Legal Matter Update",
				"matter": cases[case]["name"],
				"title": title,
				"details": text,
				"visibility": "Client",
				"update_date": datetime.combine(getdate(add_days(today, -2)), datetime.min.time())
				+ timedelta(hours=11),
			}
		).insert(ignore_permissions=True)


def _close_finished(cases):
	aw = cases["AW"]["name"]
	matters.update_matter_totals(aw)
	if not frappe.db.get_value("Legal Matter", aw, "unbilled_amount") and not frappe.db.get_value(
		"Legal Matter", aw, "trust_balance"
	):
		matters.close_matter(aw, "Completed", force=True)
