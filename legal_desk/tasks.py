"""Scheduled jobs (see scheduler_events in hooks.py)."""

import frappe

from legal_desk.utils import billing, diary
from legal_desk.utils.matters import refresh_next_dates


def _step(label: str, method, *args):
	"""Run one step of a job; a failure is logged and rolled back without stopping the next steps."""
	frappe.db.savepoint("legal_step")
	try:
		return method(*args)
	except Exception:
		frappe.db.rollback(save_point="legal_step")
		frappe.log_error(title=f"LegalDesk: {label} failed")
		return None


def refresh_matter_dates():
	"""Next hearing / next deadline on open matters move on as days pass."""
	for name in frappe.get_all("Legal Matter", filters={"status": ("in", ("Open", "On Hold"))}, pluck="name"):
		refresh_next_dates(name)


def daily_maintenance():
	steps = (
		("deadline reminders and missed deadlines", diary.send_deadline_reminders),
		("hearing reminders", diary.send_hearing_reminders),
		("overdue invoices", billing.refresh_overdue),
		("matter dates", refresh_matter_dates),
	)
	for label, method in steps:
		_step(label, method)
		frappe.db.commit()


def morning_digest():
	_step("morning digest", diary.send_daily_digests)
