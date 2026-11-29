"""Matter engine: team and access fields, the Intake → Open → On Hold → Closed lifecycle, and the totals kept
on each matter and client."""

import frappe
from frappe import _
from frappe.utils import cint, flt, get_link_to_form, getdate, now_datetime, nowdate

from legal_desk.utils import calculations as calc
from legal_desk.utils.notify import notify
from legal_desk.utils.permissions import has_any, is_managing_partner, require_matter_access
from legal_desk.utils.settings import setting

MATTER = "Legal Matter"


def _user_of(timekeeper: str | None) -> str | None:
	return frappe.db.get_value("Legal Timekeeper", timekeeper, "user") if timekeeper else None


def validate_matter(doc):
	before = doc.get_doc_before_save()
	if before and before.status != doc.status and not doc.flags.status_change:
		frappe.throw(_("Use the buttons to open, hold or close the matter."))
	if not before and not doc.flags.status_change:
		doc.status = "Intake"
	doc.responsible_user = _user_of(doc.responsible_lawyer)
	doc.originating_user = _user_of(doc.originating_lawyer)
	if not doc.responsible_user:
		frappe.throw(_("The responsible lawyer needs a login (Legal Timekeeper → Login)."))
	seen = set()
	for row in doc.team:
		if row.timekeeper in seen:
			frappe.throw(
				_("Team row {0}: {1} is listed twice.").format(row.idx, row.full_name or row.timekeeper)
			)
		seen.add(row.timekeeper)
		row.user = _user_of(row.timekeeper)
	if doc.responsible_lawyer not in seen:
		doc.append(
			"team", {"timekeeper": doc.responsible_lawyer, "team_role": "Lead", "user": doc.responsible_user}
		)
	walled = {row.user for row in doc.walled_users}
	clash = walled & ({row.user for row in doc.team} | {doc.responsible_user, doc.originating_user})
	if clash:
		frappe.throw(
			_("{0} cannot be screened from a matter they work on.").format(
				", ".join(sorted(u for u in clash if u))
			),
			title=_("Ethical Wall"),
		)
	parties = set()
	for row in doc.parties:
		if row.party in parties:
			frappe.throw(
				_("Party row {0}: {1} is listed twice.").format(row.idx, row.party_name or row.party)
			)
		parties.add(row.party)
	rates = set()
	for row in doc.rate_overrides:
		if row.timekeeper in rates:
			frappe.throw(_("Rate row {0}: one rate per timekeeper.").format(row.idx))
		rates.add(row.timekeeper)
		if flt(row.rate) <= 0:
			frappe.throw(_("Rate row {0}: the rate must be more than zero.").format(row.idx))
	if doc.billing_type == "Fixed Fee" and flt(doc.fixed_fee) <= 0:
		frappe.throw(_("Enter the fixed fee."))
	if doc.billing_type == "Capped Fee" and flt(doc.fee_cap) <= 0:
		frappe.throw(_("Enter the fee cap."))
	for field in ("contingency_percent", "discount_percent"):
		if not 0 <= flt(doc.get(field)) <= 100:
			frappe.throw(_("{0} must be between 0 and 100.").format(_(doc.meta.get_label(field))))
	if doc.status == "Closed" and not doc.close_date:
		doc.close_date = nowdate()


def _set_status(doc, status: str, **values):
	doc.status = status
	doc.update(values)
	doc.flags.status_change = True
	doc.save()


def conflict_problem(doc) -> str | None:
	if not cint(setting("require_conflict_check", 1)):
		return None
	if not doc.conflict_check:
		return _("Run a conflict check and link it to the matter first.")
	check = frappe.db.get_value(
		"Legal Conflict Check", doc.conflict_check, ["status", "client", "prospective_client"], as_dict=True
	)
	if not check:
		return _("Conflict check {0} does not exist.").format(doc.conflict_check)
	if check.status not in ("Cleared", "Waived"):
		return _("Conflict check {0} is {1}: it must be cleared or waived.").format(
			get_link_to_form("Legal Conflict Check", doc.conflict_check), _(check.status)
		)
	client_name = frappe.db.get_value("Legal Client", doc.client, "client_name")
	if check.client != doc.client and calc.similarity(check.prospective_client, client_name) < cint(
		setting("conflict_threshold", 80)
	):
		return _("Conflict check {0} was for {1}, not {2}.").format(
			doc.conflict_check, check.prospective_client, client_name
		)
	return None


def open_matter(name: str):
	doc = frappe.get_doc(MATTER, name)
	require_matter_access(name)
	if not has_any("Legal Lawyer"):
		frappe.throw(_("Only lawyers can open matters."), frappe.PermissionError)
	if doc.status not in ("Intake", "On Hold"):
		frappe.throw(_("Only a matter in intake or on hold can be opened."))
	problem = conflict_problem(doc)
	if problem:
		frappe.throw(problem, title=_("Conflict Check Needed"))
	first_time = doc.status == "Intake"
	_set_status(doc, "Open", open_date=doc.open_date or nowdate())
	if first_time:
		from legal_desk.utils.diary import apply_rules

		apply_rules("Matter Opened", doc, doc.open_date)
		notify(
			[row.user for row in doc.team if row.user != frappe.session.user],
			_("You are on the team of the new matter {0}").format(doc.matter_title),
			doctype=MATTER,
			name=doc.name,
		)
	update_client_summary(doc.client)
	return doc


def hold_matter(name: str, reason: str | None = None):
	doc = frappe.get_doc(MATTER, name)
	require_matter_access(name)
	if doc.status != "Open":
		frappe.throw(_("Only an open matter can be put on hold."))
	_set_status(doc, "On Hold")
	if reason:
		doc.add_comment("Info", _("On hold: {0}").format(reason))
	return doc


def close_matter(name: str, outcome: str, force: bool = False):
	"""Close a matter. Client money held in trust must be returned or used first, and unbilled work billed
	or written off; open deadlines and hearings are cancelled when ``force`` is given."""
	doc = frappe.get_doc(MATTER, name)
	require_matter_access(name)
	if not has_any("Legal Lawyer"):
		frappe.throw(_("Only lawyers can close matters."), frappe.PermissionError)
	if doc.status == "Closed":
		frappe.throw(_("The matter is already closed."))
	update_matter_totals(name)
	doc.reload()
	if flt(doc.trust_balance) > 0:
		frappe.throw(
			_(
				"{0} of the client's money is still held in trust. Refund it or apply it to an invoice first."
			).format(frappe.format(doc.trust_balance, "Currency")),
			title=_("Client Money Held"),
		)
	if flt(doc.unbilled_amount) > 0:
		frappe.throw(
			_("{0} of work is unbilled. Bill it or write it off first.").format(
				frappe.format(doc.unbilled_amount, "Currency")
			),
			title=_("Unbilled Work"),
		)
	open_deadlines = frappe.get_all(
		"Legal Deadline", filters={"matter": name, "status": "Open"}, pluck="name"
	)
	scheduled = frappe.get_all("Legal Hearing", filters={"matter": name, "status": "Scheduled"}, pluck="name")
	if (open_deadlines or scheduled) and not force:
		frappe.throw(
			_("{0} open deadlines and {1} scheduled hearings remain. Close anyway to cancel them.").format(
				len(open_deadlines), len(scheduled)
			),
			title=_("Still Open"),
		)
	from legal_desk.utils.diary import cancel_hearing, set_deadline_status

	for deadline in open_deadlines:
		set_deadline_status(deadline, "Cancelled", _("Matter closed"))
	for hearing in scheduled:
		cancel_hearing(hearing, _("Matter closed"))
	_set_status(doc, "Closed", close_date=nowdate(), close_reason=outcome or "Completed")
	if flt(doc.outstanding_amount) > 0:
		frappe.msgprint(
			_("The client still owes {0} on this matter.").format(
				frappe.format(doc.outstanding_amount, "Currency")
			),
			indicator="orange",
			alert=True,
		)
	update_client_summary(doc.client)
	return doc


def reopen_matter(name: str):
	if not is_managing_partner():
		frappe.throw(_("Only a managing partner can reopen a closed matter."), frappe.PermissionError)
	doc = frappe.get_doc(MATTER, name)
	if doc.status != "Closed":
		frappe.throw(_("Only a closed matter can be reopened."))
	_set_status(doc, "Open", close_date=None, close_reason=None)
	update_client_summary(doc.client)
	return doc


# ---------------------------------------------------------------------------------------------- totals
def _sum(sql: str, values) -> float:
	result = frappe.db.sql(sql, values)
	return flt(result[0][0]) if result and result[0][0] is not None else 0.0


def update_matter_totals(matter: str | None):
	if not matter or not frappe.db.exists(MATTER, matter):
		return
	values = (matter,)
	hours = _sum("select sum(hours) from `tabLegal Time Entry` where matter = %s", values)
	unbilled = _sum(
		"select sum(amount) from `tabLegal Time Entry` where matter = %s and status = 'Unbilled' and billable = 1",
		values,
	) + _sum(
		"select sum(amount) from `tabLegal Expense` where matter = %s and status = 'Unbilled' and billable = 1",
		values,
	)
	invoices = frappe.db.sql(
		"""select coalesce(sum(grand_total), 0), coalesce(sum(paid_amount + trust_applied), 0), coalesce(sum(outstanding_amount), 0),
			coalesce(sum(fees_total - discount_amount), 0)
		from `tabLegal Invoice` where matter = %s and docstatus = 1""",
		values,
	)[0]
	trust = _sum(
		"""select sum(case when entry_type = 'Deposit' then amount else -amount end)
		from `tabLegal Trust Entry` where matter = %s and docstatus = 1""",
		values,
	)
	last = frappe.db.sql(
		"""select max(d) from (
			select max(entry_date) as d from `tabLegal Time Entry` where matter = %(m)s
			union all select max(expense_date) from `tabLegal Expense` where matter = %(m)s
			union all select max(hearing_date) from `tabLegal Hearing` where matter = %(m)s and hearing_date <= %(today)s
			union all select max(date(update_date)) from `tabLegal Matter Update` where matter = %(m)s
		) activity""",
		{"m": matter, "today": nowdate()},
	)[0][0]
	budget, alert_sent = frappe.db.get_value(MATTER, matter, ["budget_amount", "budget_alert_sent"])
	fees_spent = flt(invoices[3]) + _sum(
		"select sum(amount) from `tabLegal Time Entry` where matter = %s and status = 'Unbilled' and billable = 1",
		values,
	)
	used = calc.budget_used(fees_spent, budget) if flt(budget) else 0
	frappe.db.set_value(
		MATTER,
		matter,
		{
			"total_hours": round(hours, 2),
			"unbilled_amount": calc.money(unbilled),
			"billed_amount": calc.money(invoices[0]),
			"collected_amount": calc.money(invoices[1]),
			"outstanding_amount": calc.money(invoices[2]),
			"trust_balance": calc.money(trust),
			"budget_used_percent": used,
			"last_activity": last,
		},
		update_modified=False,
	)
	_budget_alert(matter, used, alert_sent)
	client = frappe.db.get_value(MATTER, matter, "client")
	update_client_summary(client)


def _budget_alert(matter: str, used: float, alert_sent):
	limit = flt(setting("budget_alert_percent", 80))
	if not limit:
		return
	if used >= limit and not cint(alert_sent):
		info = frappe.db.get_value(MATTER, matter, ["matter_title", "responsible_user"], as_dict=True)
		notify(
			[info.responsible_user],
			_("{0} has used {1}% of its fee budget").format(info.matter_title, used),
			doctype=MATTER,
			name=matter,
		)
		frappe.db.set_value(MATTER, matter, "budget_alert_sent", 1, update_modified=False)
	elif used < limit and cint(alert_sent):
		frappe.db.set_value(MATTER, matter, "budget_alert_sent", 0, update_modified=False)


def update_client_summary(client: str | None):
	if not client or not frappe.db.exists("Legal Client", client):
		return
	rows = frappe.get_all(
		MATTER,
		filters={"client": client},
		fields=["status", "unbilled_amount", "outstanding_amount", "trust_balance"],
	)
	open_count = len([r for r in rows if r.status in ("Open", "On Hold")])
	if open_count:
		status = "Active"
	elif any(r.status == "Closed" for r in rows):
		status = "Former Client"
	else:
		status = "Prospect"
	frappe.db.set_value(
		"Legal Client",
		client,
		{
			"status": status,
			"open_matters": open_count,
			"unbilled_amount": calc.money(sum(flt(r.unbilled_amount) for r in rows)),
			"outstanding_amount": calc.money(sum(flt(r.outstanding_amount) for r in rows)),
			"trust_balance": calc.money(sum(flt(r.trust_balance) for r in rows)),
		},
		update_modified=False,
	)


def refresh_next_dates(matter: str | None):
	if not matter or not frappe.db.exists(MATTER, matter):
		return
	hearing = frappe.db.get_value(
		"Legal Hearing",
		{"matter": matter, "status": "Scheduled", "starts_at": (">=", now_datetime())},
		"starts_at",
		order_by="starts_at asc",
	)
	deadline = frappe.db.get_value(
		"Legal Deadline", {"matter": matter, "status": "Open"}, "due_date", order_by="due_date asc"
	)
	frappe.db.set_value(
		MATTER,
		matter,
		{"next_hearing": getdate(hearing) if hearing else None, "next_deadline": deadline},
		update_modified=False,
	)


def matter_dashboard(name: str) -> dict:
	"""Figures for the matter form: money, hours by person and what is coming up."""
	require_matter_access(name, billing=True)
	update_matter_totals(name)
	doc = frappe.get_doc(MATTER, name)
	hours = frappe.db.sql(
		"""select t.timekeeper, k.full_name, sum(t.hours) as hours, sum(t.amount) as amount,
			sum(case when t.status = 'Unbilled' and t.billable = 1 then t.amount else 0 end) as unbilled
		from `tabLegal Time Entry` t join `tabLegal Timekeeper` k on k.name = t.timekeeper
		where t.matter = %s group by t.timekeeper, k.full_name order by hours desc""",
		name,
		as_dict=True,
	)
	upcoming = frappe.get_all(
		"Legal Hearing",
		filters={"matter": name, "status": "Scheduled", "hearing_date": (">=", getdate(nowdate()))},
		fields=["name", "hearing_date", "start_time", "hearing_type", "court"],
		order_by="starts_at asc",
		limit=5,
	)
	for row in upcoming:
		row.start_time = calc.short_time(row.start_time)
	deadlines = frappe.get_all(
		"Legal Deadline",
		filters={"matter": name, "status": "Open"},
		fields=["name", "title", "due_date", "priority"],
		order_by="due_date asc",
		limit=5,
	)
	return {
		"status": doc.status,
		"billing_type": doc.billing_type,
		"total_hours": doc.total_hours,
		"unbilled": doc.unbilled_amount,
		"billed": doc.billed_amount,
		"collected": doc.collected_amount,
		"outstanding": doc.outstanding_amount,
		"trust": doc.trust_balance,
		"budget": doc.budget_amount,
		"budget_used": doc.budget_used_percent,
		"fee_cap": doc.fee_cap if doc.billing_type == "Capped Fee" else None,
		"hours_by_person": hours,
		"hearings": upcoming,
		"deadlines": deadlines,
	}
