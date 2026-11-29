"""Emails (templates in templates/emails). Nothing is sent without an outgoing email account, and a mail
problem never stops the action that sends it (see utils/notify.send_email)."""

from urllib.parse import quote

import frappe
from frappe import _
from frappe.utils import cint, get_url

from legal_desk.utils import calculations as calc
from legal_desk.utils.notify import can_send_email, send_email
from legal_desk.utils.settings import get_settings


def firm_context() -> dict:
	settings = get_settings()
	return {
		"name": settings.firm_name or "LegalDesk",
		"phone": settings.phone,
		"email": settings.email,
		"portal": get_url("/my-cases"),
		"portal_on": cint(settings.enable_client_portal),
		"desk": get_url("/desk/legaldesk"),
	}


def case_link(matter: str) -> str:
	return get_url(f"/my-case?matter={quote(matter or '')}")


def user_emails(users) -> list[str]:
	emails = []
	for user in users or []:
		if not user or user in ("Administrator", "Guest"):
			continue
		email = frappe.db.get_value("User", {"name": user, "enabled": 1}, "email")
		if email:
			emails.append(email)
	return emails


def client_recipients(client: str, invoices: bool = False) -> list[str]:
	"""Portal users who get updates; for invoices the billing email (or the client's email) as well."""
	users = frappe.get_all(
		"Legal Client User",
		filters={"parent": client, "parenttype": "Legal Client", "receives_updates": 1},
		pluck="user",
	)
	emails = user_emails(users)
	if invoices or not emails:
		values = frappe.db.get_value(
			"Legal Client", client, ["billing_email", "email", "contact_email"], as_dict=True
		)
		extra = (values.billing_email if invoices else None) or values.contact_email or values.email
		if extra:
			emails.append(extra)
	return sorted(set(emails))


def send_hearing_reminder(hearing, users, days_left: int, for_client: bool = False) -> bool:
	recipients = client_recipients(hearing.client) if for_client else user_emails(users)
	when = (
		_("today")
		if days_left == 0
		else (_("tomorrow") if days_left == 1 else _("in {0} days").format(days_left))
	)
	return send_email(
		recipients,
		_("Hearing {0}: {1}").format(when, hearing.matter_title),
		"legal_hearing_reminder",
		{
			"doc": hearing,
			"when": when,
			"start": calc.short_time(hearing.start_time),
			"for_client": for_client,
			"firm": firm_context(),
			"link": case_link(hearing.matter)
			if for_client
			else get_url(f"/desk/legal-hearing/{hearing.name}"),
		},
		reference=("Legal Hearing", hearing.name),
	)


def send_deadline_reminder(deadline, users, days_left: int) -> bool:
	if days_left < 0:
		subject = _("Missed deadline: {0}").format(deadline.title)
	elif days_left == 0:
		subject = _("Due today: {0}").format(deadline.title)
	else:
		subject = _("Due in {0} days: {1}").format(days_left, deadline.title)
	return send_email(
		user_emails(users),
		subject,
		"legal_deadline_reminder",
		{
			"doc": deadline,
			"days_left": days_left,
			"firm": firm_context(),
			"link": get_url(f"/desk/legal-deadline/{deadline.name}"),
		},
		reference=("Legal Deadline", deadline.name),
	)


def send_daily_digest(keeper, hearings, deadlines, today) -> bool:
	return send_email(
		user_emails([keeper.user]),
		_("Your diary for {0}").format(frappe.format(today, "Date")),
		"legal_daily_digest",
		{
			"keeper": keeper,
			"hearings": hearings,
			"deadlines": deadlines,
			"today": today,
			"firm": firm_context(),
			"diary": get_url("/desk/legal-diary"),
		},
	)


def send_matter_update(update) -> bool:
	client = frappe.db.get_value("Legal Matter", update.matter, "client")
	return send_email(
		client_recipients(client),
		_("Update on your matter: {0}").format(update.title),
		"legal_matter_update",
		{"doc": update, "firm": firm_context(), "link": case_link(update.matter)},
		reference=("Legal Matter Update", update.name),
	)


def _invoice_pdf(invoice):
	if frappe.flags.in_legal_demo:
		return None
	try:
		return [
			frappe.attach_print(
				"Legal Invoice", invoice.name, print_format="LegalDesk Invoice", file_name=invoice.name
			)
		]
	except Exception:
		frappe.log_error(title="LegalDesk: invoice PDF failed")
		return None


def send_invoice(invoice) -> bool:
	recipients = client_recipients(invoice.client, invoices=True)
	if not recipients:
		frappe.throw(_("The client has no billing email, email or portal user."))
	if not can_send_email():
		frappe.throw(_("Set up an outgoing email account first."))
	sent = send_email(
		recipients,
		_("Invoice {0} from {1}").format(invoice.name, firm_context()["name"]),
		"legal_invoice",
		{"doc": invoice, "firm": firm_context(), "link": case_link(invoice.matter)},
		reference=("Legal Invoice", invoice.name),
		attachments=_invoice_pdf(invoice),
	)
	if sent:
		invoice.add_comment("Info", _("Emailed to {0}").format(", ".join(recipients)))
	return sent


def send_invoice_reminder(invoice, overdue_days: int) -> bool:
	return send_email(
		client_recipients(invoice.client, invoices=True),
		_("Reminder: invoice {0} is {1} days overdue").format(invoice.name, overdue_days),
		"legal_invoice_reminder",
		{
			"doc": invoice,
			"overdue_days": overdue_days,
			"firm": firm_context(),
			"link": case_link(invoice.matter),
		},
		reference=("Legal Invoice", invoice.name),
		attachments=_invoice_pdf(invoice),
	)
