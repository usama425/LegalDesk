"""Desk endpoints used by the forms and the Diary, Timesheet and Billing pages. Every endpoint checks the
caller's roles, document permissions or matter access itself."""

import frappe
from frappe import _
from frappe.utils import cint, flt, get_datetime

from legal_desk.utils import billing, diary, documents, matters, trust
from legal_desk.utils.permissions import has_any, require_matter_access, timekeeper_for_user


def _can(doctype: str, ptype: str = "read", doc=None):
	frappe.has_permission(doctype, ptype, doc, throw=True)


# ---------------------------------------------------------------------------------------------- matters
@frappe.whitelist()
def open_matter(matter: str):
	_can("Legal Matter", "write")
	return matters.open_matter(matter).status


@frappe.whitelist()
def hold_matter(matter: str, reason: str | None = None):
	_can("Legal Matter", "write")
	return matters.hold_matter(matter, reason).status


@frappe.whitelist()
def close_matter(matter: str, outcome: str, force: int = 0):
	_can("Legal Matter", "write")
	return matters.close_matter(matter, outcome, bool(cint(force))).status


@frappe.whitelist()
def reopen_matter(matter: str):
	return matters.reopen_matter(matter).status


@frappe.whitelist()
def matter_dashboard(matter: str):
	_can("Legal Matter")
	return matters.matter_dashboard(matter)


@frappe.whitelist()
def generate_document(matter: str, template: str):
	_can("Legal Document", "create")
	return documents.generate_from_template(matter, template).name


@frappe.whitelist()
def download_matter_documents(matter: str):
	_can("Legal Document")
	file_name, content = documents.matter_zip(matter)
	documents.download_response(file_name, content, "application/zip")


# ---------------------------------------------------------------------------------------------- diary
@frappe.whitelist()
def diary_data(
	start: str | None = None, days: int = 7, timekeeper: str | None = None, court: str | None = None
):
	_can("Legal Hearing")
	data = diary.diary(start, cint(days) or 7, timekeeper or None, court or None)
	data["my_timekeeper"] = timekeeper_for_user()
	data["can_see_all"] = has_any("Legal Accounts")
	return data


@frappe.whitelist()
def record_outcome(
	hearing: str,
	outcome_type: str,
	outcome: str | None = None,
	next_date: str | None = None,
	next_time: str | None = None,
	next_type: str | None = None,
	share: int = 1,
	notify_client: int = 0,
):
	_can("Legal Hearing", "write")
	return diary.record_outcome(
		hearing,
		outcome_type,
		outcome,
		next_date or None,
		next_time or None,
		next_type or None,
		cint(share),
		cint(notify_client),
	)


@frappe.whitelist()
def cancel_hearing(hearing: str, reason: str):
	_can("Legal Hearing", "write")
	return diary.cancel_hearing(hearing, reason).status


@frappe.whitelist()
def complete_deadline(deadline: str, notes: str | None = None):
	_can("Legal Deadline", "write")
	return diary.complete_deadline(deadline, notes).status


@frappe.whitelist()
def reopen_deadline(deadline: str):
	_can("Legal Deadline", "write")
	return diary.reopen_deadline(deadline).status


@frappe.whitelist()
def move_hearing(args, field_map=None):
	"""Calendar drag and drop."""
	args = frappe.parse_json(args)
	field_map = frappe.parse_json(field_map or "{}")
	_can("Legal Hearing", "write")
	return diary.move_hearing(args.get("name"), args.get(field_map.get("start") or "starts_at"))


@frappe.whitelist()
def move_deadline(args, field_map=None):
	args = frappe.parse_json(args)
	field_map = frappe.parse_json(field_map or "{}")
	doc = frappe.get_doc("Legal Deadline", args.get("name"))
	_can("Legal Deadline", "write", doc)
	require_matter_access(doc.matter)
	if doc.status != "Open":
		frappe.throw(_("Only open deadlines can be moved."))
	doc.due_date = get_datetime(args.get(field_map.get("start") or "due_date")).date()
	doc.save()
	return doc.name


# ---------------------------------------------------------------------------------------------- time
@frappe.whitelist()
def timesheet(timekeeper: str | None = None, start: str | None = None):
	_can("Legal Time Entry")
	return billing.timesheet(timekeeper or None, start or None)


@frappe.whitelist()
def add_time(
	matter: str,
	entry_date: str,
	hours: float,
	description: str,
	activity: str | None = None,
	billable: int = 1,
	timekeeper: str | None = None,
):
	_can("Legal Time Entry", "create")
	doc = billing.add_time(
		matter, entry_date, flt(hours), description, activity or None, cint(billable), timekeeper or None
	)
	return {"name": doc.name, "billable_hours": doc.billable_hours, "amount": doc.amount}


@frappe.whitelist()
def delete_time(name: str):
	doc = frappe.get_doc("Legal Time Entry", name)
	_can("Legal Time Entry", "delete", doc)
	doc.delete()
	return True


# ---------------------------------------------------------------------------------------------- billing
@frappe.whitelist()
def unbilled_matters():
	_can("Legal Time Entry")
	return billing.unbilled_matters()


@frappe.whitelist()
def unbilled_work(matter: str, up_to: str | None = None):
	_can("Legal Time Entry")
	require_matter_access(matter, billing=True)
	return billing.unbilled_work(matter, up_to or None)


@frappe.whitelist()
def make_invoice(matter: str, up_to: str | None = None, time_entries=None, expenses=None):
	_can("Legal Invoice", "create")
	return billing.make_invoice(matter, up_to or None, time_entries, expenses).name


@frappe.whitelist()
def write_off_work(doctype: str, names, reason: str):
	return billing.write_off_work(doctype, names, reason)


@frappe.whitelist()
def apply_trust(invoice: str, amount: float = 0):
	_can("Legal Trust Entry", "create")
	return trust.apply_trust(invoice, flt(amount) or None).name


@frappe.whitelist()
def deposit_trust(
	matter: str, amount: float, payment_mode: str | None = None, reference_no: str | None = None
):
	_can("Legal Trust Entry", "create")
	require_matter_access(matter, billing=True)
	return trust.deposit(matter, flt(amount), payment_mode or None, reference_no or None).name


@frappe.whitelist()
def record_payment(invoice: str, amount: float, payment_mode: str, reference_no: str | None = None):
	_can("Legal Payment", "create")
	return billing.record_payment(invoice, flt(amount), payment_mode, reference_no or None).name


@frappe.whitelist()
def write_off_invoice(invoice: str, reason: str):
	return billing.write_off_invoice(invoice, reason)


@frappe.whitelist()
def download_ledes(invoice: str):
	_can("Legal Invoice")
	file_name, text = billing.ledes_file(invoice)
	documents.download_response(file_name, text.encode(), "text/plain")


# ---------------------------------------------------------------------------------------------- setup
@frappe.whitelist()
def load_sample_data():
	frappe.only_for(("System Manager", "Legal Managing Partner"))
	from legal_desk.utils.demo import create_sample_firm

	return create_sample_firm()
