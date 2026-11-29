"""The diary: hearings and deadlines.

Hearings carry the matter's court details; recording an outcome closes the hearing, schedules the next one
(adjournments), posts a Matter Update the client can see, and fires deadline rules. Deadline rules turn
events (matter opened, hearing scheduled, judgment delivered, order made) into dated deadlines counted in
calendar or court days, off each court's weekends and holidays. Reminders go out before hearings and
deadlines, and every lawyer can get a morning digest of their day.
"""

from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import add_days, cint, date_diff, get_datetime, getdate, now_datetime, nowdate

from legal_desk.utils import calculations as calc
from legal_desk.utils.matters import refresh_next_dates, update_matter_totals
from legal_desk.utils.notify import diary_changed, notify, notify_managers
from legal_desk.utils.permissions import require_matter_access
from legal_desk.utils.settings import court_calendar, setting

HEARING, DEADLINE = "Legal Hearing", "Legal Deadline"
HEARING_COLORS = {
	"Trial": "#dc2626",
	"Judgment": "#7c3aed",
	"Evidence": "#ea580c",
	"Arguments": "#d97706",
	"Motion": "#0891b2",
	"Mediation": "#16a34a",
	"Arbitration Session": "#0d9488",
}
TRIGGERS = {"Judgment Delivered": "Judgment Delivered", "Order Made": "Order Made"}


# ---------------------------------------------------------------------------------------------- hearings
def hearing_times(doc):
	doc.end_time = calc.add_minutes(doc.start_time, doc.duration or 60)
	doc.starts_at = calc.combine(doc.hearing_date, doc.start_time)
	doc.ends_at = doc.starts_at + timedelta(minutes=cint(doc.duration) or 60)
	matter_title = (
		doc.matter_title or frappe.db.get_value("Legal Matter", doc.matter, "matter_title") or doc.matter
	)
	doc.title = f"{matter_title} · {_(doc.hearing_type)}"
	doc.color = HEARING_COLORS.get(doc.hearing_type, "#2563eb")


def validate_hearing(doc):
	before = doc.get_doc_before_save()
	if before and before.status != doc.status and not doc.flags.status_change:
		frappe.throw(_("Use Record Outcome or Cancel Hearing to change the status."))
	if not 5 <= cint(doc.duration or 60) <= 600:
		frappe.throw(_("A hearing lasts between 5 and 600 minutes."))
	matter = frappe.db.get_value(
		"Legal Matter",
		doc.matter,
		["status", "court", "case_number", "judge", "responsible_lawyer"],
		as_dict=True,
	)
	if doc.status == "Scheduled" and (doc.is_new() or (before and before.hearing_date != doc.hearing_date)):
		if matter.status == "Intake":
			frappe.throw(_("Open the matter before scheduling hearings."))
		if matter.status == "Closed":
			frappe.throw(_("The matter is closed."))
	if not doc.court:
		doc.court = matter.court
	if not doc.court:
		frappe.throw(_("Choose the court (or set it on the matter)."))
	doc.case_number = doc.case_number or matter.case_number
	doc.judge = doc.judge or matter.judge
	doc.appearing_lawyer = doc.appearing_lawyer or matter.responsible_lawyer
	hearing_times(doc)
	if doc.status == "Scheduled" and doc.appearing_lawyer:
		clash = frappe.db.sql(
			"""select name, matter_title, court from `tabLegal Hearing`
			where appearing_lawyer = %(lawyer)s and status = 'Scheduled' and name != %(name)s
				and starts_at < %(ends)s and ends_at > %(starts)s limit 1""",
			{
				"lawyer": doc.appearing_lawyer,
				"name": doc.name or "",
				"starts": doc.starts_at,
				"ends": doc.ends_at,
			},
			as_dict=True,
		)
		if clash:
			frappe.msgprint(
				_("The appearing lawyer is also due at {0} ({1}) at that time.").format(
					clash[0].court, clash[0].matter_title
				),
				indicator="orange",
				alert=True,
			)


def after_hearing_insert(doc):
	if doc.status == "Scheduled":
		apply_rules(
			"Hearing Scheduled",
			frappe.get_doc("Legal Matter", doc.matter),
			doc.hearing_date,
			hearing=doc.name,
			court=doc.court,
		)
	refresh_next_dates(doc.matter)
	diary_changed(doc.matter)


def after_hearing_update(doc):
	before = doc.get_doc_before_save()
	if before and doc.status == "Scheduled" and getdate(before.hearing_date) != getdate(doc.hearing_date):
		weekend, holidays = court_calendar(doc.court)
		for row in frappe.get_all(
			DEADLINE,
			filters={"hearing": doc.name, "status": "Open", "source": "Rule"},
			fields=["name", "rule"],
		):
			rule = frappe.get_cached_doc("Legal Deadline Rule", row.rule)
			due = calc.deadline_due(
				doc.hearing_date,
				rule.days,
				rule.count,
				rule.direction,
				weekend,
				holidays,
				cint(rule.roll_to_court_day),
			)
			frappe.db.set_value(DEADLINE, row.name, {"due_date": due, "trigger_date": doc.hearing_date})
	refresh_next_dates(doc.matter)
	diary_changed(doc.matter)


def _set_hearing_status(doc, status: str, **values):
	doc.status = status
	doc.update(values)
	doc.flags.status_change = True
	doc.save()


def record_outcome(
	name: str,
	outcome_type: str,
	outcome: str | None = None,
	next_date=None,
	next_time=None,
	next_type: str | None = None,
	share: int = 1,
	notify_client: int = 0,
):
	doc = frappe.get_doc(HEARING, name)
	require_matter_access(doc.matter)
	if doc.status != "Scheduled":
		frappe.throw(_("This hearing is already {0}.").format(_(doc.status)))
	if getdate(doc.hearing_date) > getdate(nowdate()):
		frappe.throw(_("The hearing has not happened yet."))
	if outcome_type not in doc.meta.get_options("outcome_type").split("\n") or not outcome_type:
		frappe.throw(_("Choose what happened."))
	if outcome_type == "Adjourned" and not next_date:
		frappe.throw(_("Give the date the hearing was adjourned to."))
	if next_date and getdate(next_date) <= getdate(doc.hearing_date):
		frappe.throw(_("The next hearing must be after this one."))
	_set_hearing_status(
		doc,
		"Adjourned" if outcome_type == "Adjourned" else "Held",
		outcome_type=outcome_type,
		outcome=outcome,
		share_outcome_with_client=cint(share),
	)
	next_hearing = None
	if next_date:
		next_hearing = frappe.get_doc(
			{
				"doctype": HEARING,
				"matter": doc.matter,
				"hearing_date": next_date,
				"start_time": next_time or doc.start_time,
				"duration": doc.duration,
				"hearing_type": next_type or doc.hearing_type,
				"court": doc.court,
				"courtroom": doc.courtroom,
				"judge": doc.judge,
				"case_number": doc.case_number,
				"appearing_lawyer": doc.appearing_lawyer,
				"notify_client": doc.notify_client,
				"previous_hearing": doc.name,
				"agenda": _("Continued from {0}").format(frappe.format(doc.hearing_date, "Date")),
			}
		)
		next_hearing.insert()
		doc.db_set("next_hearing", next_hearing.name)
	# preparation deadlines of an adjourned hearing are replaced by the next hearing's own
	for row in frappe.get_all(
		DEADLINE, filters={"hearing": doc.name, "status": "Open", "source": "Rule"}, pluck="name"
	):
		if outcome_type == "Adjourned":
			set_deadline_status(row, "Cancelled", _("Hearing adjourned"))
	matter = frappe.get_doc("Legal Matter", doc.matter)
	if outcome_type in TRIGGERS:
		apply_rules(TRIGGERS[outcome_type], matter, doc.hearing_date, hearing=doc.name, court=doc.court)
	if outcome_type == "Judgment Delivered" and matter.stage not in ("Judgment", "Appeal", "Enforcement"):
		frappe.db.set_value("Legal Matter", matter.name, "stage", "Judgment", update_modified=False)
	summary = _("{0} on {1}: {2}").format(
		_(doc.hearing_type), frappe.format(doc.hearing_date, "Date"), _(outcome_type)
	)
	if next_hearing:
		summary += " · " + _("next hearing {0}").format(frappe.format(next_date, "Date"))
	update = frappe.get_doc(
		{
			"doctype": "Legal Matter Update",
			"matter": doc.matter,
			"title": summary,
			"details": outcome or summary,
			"visibility": "Client" if cint(share) else "Internal",
			"notify_client": cint(notify_client) if cint(share) else 0,
		}
	)
	update.insert(ignore_permissions=True)
	update_matter_totals(doc.matter)
	refresh_next_dates(doc.matter)
	diary_changed(doc.matter)
	return {"hearing": doc.name, "next_hearing": next_hearing.name if next_hearing else None}


def cancel_hearing(name: str, reason: str):
	doc = frappe.get_doc(HEARING, name)
	require_matter_access(doc.matter)
	if doc.status != "Scheduled":
		frappe.throw(_("Only a scheduled hearing can be cancelled."))
	if not (reason or "").strip():
		frappe.throw(_("Give a reason."))
	_set_hearing_status(doc, "Cancelled", cancellation_reason=reason.strip()[:500])
	for row in frappe.get_all(
		DEADLINE, filters={"hearing": doc.name, "status": "Open", "source": "Rule"}, pluck="name"
	):
		set_deadline_status(row, "Cancelled", _("Hearing cancelled"))
	refresh_next_dates(doc.matter)
	diary_changed(doc.matter)
	return doc


# ---------------------------------------------------------------------------------------------- deadline rules
def apply_rules(
	trigger: str, matter, trigger_date, hearing: str | None = None, court: str | None = None
) -> list[str]:
	"""Create the deadlines that ``trigger`` sets off on a matter (skipping ones that already exist)."""
	rules = frappe.get_all(
		"Legal Deadline Rule",
		filters={"trigger": trigger, "is_active": 1},
		or_filters=[["practice_area", "is", "not set"], ["practice_area", "=", matter.practice_area]],
		pluck="name",
	)
	if not rules:
		return []
	weekend, holidays = court_calendar(court or matter.court)
	created = []
	for name in rules:
		rule = frappe.get_cached_doc("Legal Deadline Rule", name)
		filters = {
			"matter": matter.name,
			"rule": name,
			"trigger_date": getdate(trigger_date),
			"status": ("!=", "Cancelled"),
		}
		if hearing:
			filters["hearing"] = hearing
		if frappe.db.exists(DEADLINE, filters):
			continue
		due = calc.deadline_due(
			trigger_date,
			rule.days,
			rule.count,
			rule.direction,
			weekend,
			holidays,
			cint(rule.roll_to_court_day),
		)
		doc = frappe.get_doc(
			{
				"doctype": DEADLINE,
				"title": rule.deadline_title,
				"matter": matter.name,
				"due_date": due,
				"deadline_type": rule.deadline_type,
				"priority": rule.priority or "High",
				"assigned_to": matter.responsible_user,
				"source": "Rule",
				"rule": name,
				"trigger_date": getdate(trigger_date),
				"hearing": hearing,
				"notes": rule.description,
			}
		)
		doc.flags.from_rule = True
		doc.insert(ignore_permissions=True)
		created.append(doc.name)
	return created


# ---------------------------------------------------------------------------------------------- deadlines
def validate_deadline(doc):
	before = doc.get_doc_before_save()
	if before and before.status != doc.status and not doc.flags.status_change:
		frappe.throw(_("Use Mark Done or Reopen to change the status."))
	if not before and not doc.flags.from_rule:
		doc.source = "Manual"
	if not doc.assigned_to:
		doc.assigned_to = frappe.db.get_value("Legal Matter", doc.matter, "responsible_user")
	if doc.is_new() and frappe.db.get_value("Legal Matter", doc.matter, "status") == "Closed":
		frappe.throw(_("The matter is closed."))
	if doc.status == "Done" and not doc.completed_on:
		doc.completed_on = now_datetime()
		doc.completed_by = frappe.session.user
	if doc.status == "Open":
		doc.completed_on = doc.completed_by = None


def after_deadline_change(doc):
	refresh_next_dates(doc.matter)
	diary_changed(doc.matter)


def set_deadline_status(name: str, status: str, note: str | None = None):
	doc = frappe.get_doc(DEADLINE, name)
	doc.status = status
	if note:
		doc.notes = ((doc.notes or "") + "\n" + note).strip()
	doc.flags.status_change = True
	doc.flags.ignore_permissions = True
	doc.save()
	return doc


def complete_deadline(name: str, notes: str | None = None):
	doc = frappe.get_doc(DEADLINE, name)
	require_matter_access(doc.matter)
	if doc.status not in ("Open", "Missed"):
		frappe.throw(_("This deadline is already {0}.").format(_(doc.status)))
	return set_deadline_status(name, "Done", notes)


def reopen_deadline(name: str):
	doc = frappe.get_doc(DEADLINE, name)
	require_matter_access(doc.matter)
	if doc.status == "Open":
		return doc
	return set_deadline_status(name, "Open", _("Reopened by {0}").format(frappe.session.user))


# ---------------------------------------------------------------------------------------------- reminders
def _sent(text) -> dict:
	parts = {}
	for part in (text or "").split("|"):
		if ":" in part:
			key, value = part.split(":", 1)
			parts[key] = value
	return parts


def _sent_text(parts: dict) -> str:
	return "|".join(f"{k}:{v}" for k, v in parts.items() if v)


def team_users(matter: str) -> list[str]:
	users = set(
		frappe.get_all(
			"Legal Matter Team", filters={"parent": matter, "parenttype": "Legal Matter"}, pluck="user"
		)
	)
	users.add(frappe.db.get_value("Legal Matter", matter, "responsible_user"))
	return sorted(u for u in users if u)


def send_hearing_reminders(today=None) -> int:
	from legal_desk.utils import emails

	today = getdate(today or nowdate())
	team_days = calc.parse_day_list(setting("hearing_reminder_days"))
	client_days = calc.parse_day_list(setting("client_hearing_reminder_days"))
	horizon = max([*team_days, *client_days, 0])
	sent = 0
	for row in frappe.get_all(
		HEARING,
		filters={"status": "Scheduled", "hearing_date": ("between", (today, add_days(today, horizon)))},
		fields=["name", "matter", "hearing_date", "notify_client", "reminders_sent"],
	):
		days_left = date_diff(row.hearing_date, today)
		parts = _sent(row.reminders_sent)
		changed = False
		due = calc.reminder_due(days_left, team_days, parts.get("team", ""))
		if due:
			emails.send_hearing_reminder(frappe.get_doc(HEARING, row.name), team_users(row.matter), days_left)
			parts["team"] = calc.add_sent(parts.get("team", ""), due)
			changed = True
		due = (
			calc.reminder_due(days_left, client_days, parts.get("client", "")) if row.notify_client else None
		)
		if due:
			emails.send_hearing_reminder(frappe.get_doc(HEARING, row.name), None, days_left, for_client=True)
			parts["client"] = calc.add_sent(parts.get("client", ""), due)
			changed = True
		if changed:
			frappe.db.set_value(HEARING, row.name, "reminders_sent", _sent_text(parts), update_modified=False)
			sent += 1
	return sent


def send_deadline_reminders(today=None) -> int:
	from legal_desk.utils import emails

	today = getdate(today or nowdate())
	days = calc.parse_day_list(setting("deadline_reminder_days"))
	sent = 0
	for row in frappe.get_all(
		DEADLINE,
		filters={"status": "Open", "due_date": ("<=", add_days(today, max([*days, 0])))},
		fields=["name", "matter", "due_date", "assigned_to", "reminders_sent", "title"],
	):
		days_left = date_diff(row.due_date, today)
		if days_left < 0:
			doc = set_deadline_status(row.name, "Missed", _("Not done by the due date"))
			recipients = team_users(row.matter)
			notify(recipients, _("Deadline missed: {0}").format(row.title), doctype=DEADLINE, name=row.name)
			notify_managers(
				_("Deadline missed on {0}: {1}").format(row.matter, row.title),
				doctype=DEADLINE,
				name=row.name,
			)
			emails.send_deadline_reminder(doc, recipients, days_left)
			sent += 1
			continue
		due = calc.reminder_due(days_left, days, row.reminders_sent)
		if not due:
			continue
		recipients = sorted(
			{row.assigned_to, frappe.db.get_value("Legal Matter", row.matter, "responsible_user")} - {None}
		)
		emails.send_deadline_reminder(frappe.get_doc(DEADLINE, row.name), recipients, days_left)
		frappe.db.set_value(
			DEADLINE,
			row.name,
			"reminders_sent",
			calc.add_sent(row.reminders_sent, due),
			update_modified=False,
		)
		sent += 1
	return sent


def send_daily_digests(today=None) -> int:
	from legal_desk.utils import emails

	if not cint(setting("send_daily_digest", 1)):
		return 0
	today = getdate(today or nowdate())
	tomorrow = add_days(today, 1)
	sent = 0
	for keeper in frappe.get_all(
		"Legal Timekeeper", filters={"is_active": 1}, fields=["name", "user", "full_name"]
	):
		if not keeper.user:
			continue
		hearings = frappe.db.sql(
			"""select h.name, h.matter_title, h.hearing_date, h.start_time, h.court, h.courtroom, h.hearing_type
			from `tabLegal Hearing` h
			where h.status = 'Scheduled' and h.hearing_date between %(today)s and %(tomorrow)s
				and (h.appearing_lawyer = %(keeper)s or h.matter in (
					select parent from `tabLegal Matter Team` where parenttype = 'Legal Matter' and user = %(user)s))
			order by h.starts_at""",
			{"today": today, "tomorrow": tomorrow, "keeper": keeper.name, "user": keeper.user},
			as_dict=True,
		)
		deadlines = frappe.db.sql(
			"""select d.name, d.title, d.matter_title, d.due_date, d.priority, d.status
			from `tabLegal Deadline` d
			where d.status in ('Open', 'Missed') and d.due_date <= %(tomorrow)s and d.assigned_to = %(user)s
			order by d.due_date""",
			{"tomorrow": tomorrow, "user": keeper.user},
			as_dict=True,
		)
		if not hearings and not deadlines:
			continue
		for row in hearings:
			row.start_time = calc.short_time(row.start_time)
		if emails.send_daily_digest(keeper, hearings, deadlines, today):
			sent += 1
	return sent


# ---------------------------------------------------------------------------------------------- the diary page
def diary(start=None, days: int = 7, timekeeper: str | None = None, court: str | None = None) -> dict:
	start = getdate(start or nowdate())
	days = min(max(cint(days) or 7, 1), 62)
	end = add_days(start, days - 1)
	hearing_filters = {"hearing_date": ("between", (start, end))}
	deadline_filters = {"due_date": ("between", (start, end)), "status": ("in", ("Open", "Missed", "Done"))}
	if court:
		hearing_filters["court"] = court
	if timekeeper:
		user = frappe.db.get_value("Legal Timekeeper", timekeeper, "user")
		matters = frappe.get_all(
			"Legal Matter Team",
			filters={"user": user, "parenttype": "Legal Matter"},
			pluck="parent",
			distinct=True,
		)
		hearing_filters["matter"] = ("in", matters or [""])
		deadline_filters["matter"] = ("in", matters or [""])
	hearings = frappe.get_list(
		HEARING,
		filters=hearing_filters,
		fields=[
			"name",
			"matter",
			"matter_title",
			"hearing_date",
			"start_time",
			"end_time",
			"hearing_type",
			"status",
			"court",
			"courtroom",
			"judge",
			"appearing_lawyer",
			"color",
			"outcome_type",
		],
		order_by="starts_at asc",
		limit_page_length=500,
	)
	deadlines = frappe.get_list(
		DEADLINE,
		filters=deadline_filters,
		fields=[
			"name",
			"title",
			"matter",
			"matter_title",
			"due_date",
			"due_time",
			"priority",
			"status",
			"deadline_type",
			"assigned_to",
		],
		order_by="due_date asc",
		limit_page_length=500,
	)
	overdue = frappe.get_list(
		DEADLINE,
		filters={**{k: v for k, v in deadline_filters.items() if k == "matter"}, "status": "Missed"},
		fields=["name", "title", "matter", "matter_title", "due_date", "priority"],
		order_by="due_date asc",
		limit_page_length=50,
	)
	lawyers = {r.name: r.full_name for r in frappe.get_all("Legal Timekeeper", fields=["name", "full_name"])}
	for row in hearings:
		row.hearing_date = str(row.hearing_date)
		row.start_time = calc.short_time(row.start_time)
		row.end_time = calc.short_time(row.end_time)
		row.lawyer = lawyers.get(row.appearing_lawyer)
	for row in deadlines + overdue:
		row.due_date = str(row.due_date)
		row.due_time = calc.short_time(row.get("due_time"))
	return {
		"start": str(start),
		"end": str(end),
		"hearings": hearings,
		"deadlines": deadlines,
		"overdue": overdue,
	}


def move_hearing(name: str, start) -> str:
	doc = frappe.get_doc(HEARING, name)
	require_matter_access(doc.matter)
	if doc.status != "Scheduled":
		frappe.throw(_("Only scheduled hearings can be moved."))
	start = get_datetime(start)
	doc.hearing_date = start.date()
	doc.start_time = start.strftime("%H:%M:%S")
	doc.save()
	return doc.name
