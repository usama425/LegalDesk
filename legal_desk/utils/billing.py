"""Billing: time entries, expenses, write-offs, invoices built from unbilled work, payments, LEDES export,
and the data behind the Timesheet and Billing pages.

Time is recorded in hours worked and billed in increments (0.1 h by default). The rate comes from the
matter (a rate for that timekeeper, else the matter's own rate) or the timekeeper's standard rate. An
invoice takes a matter's unbilled time and expenses; fixed-fee matters bill the fee once, capped-fee
matters get an automatic adjustment that keeps them within the cap. Submitting the invoice marks the work
as billed; cancelling it puts the work back.
"""

import json

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, get_link_to_form, getdate, nowdate

from legal_desk.utils import calculations as calc
from legal_desk.utils.matters import update_matter_totals
from legal_desk.utils.messages import throw_problems
from legal_desk.utils.notify import time_changed
from legal_desk.utils.permissions import has_any, matter_condition, require_matter_access, timekeeper_for_user
from legal_desk.utils.settings import billing_rules, get_settings, setting, tax_rules

TIME, EXPENSE, INVOICE, PAYMENT = "Legal Time Entry", "Legal Expense", "Legal Invoice", "Legal Payment"
CAP_MARK = "Legal Matter"  # reference_doctype of the automatic fee cap adjustment line


def can_manage_billing(user=None) -> bool:
	return has_any("Legal Accounts", user=user)


def _locked(doc, label):
	before = doc.get_doc_before_save()
	if not before or doc.flags.billing:
		return before
	if before.status != "Unbilled":
		frappe.throw(_("This {0} is {1} and cannot be changed.").format(label, _(before.status)))
	if before.status != doc.status:
		frappe.throw(_("The status changes when the work is billed or written off."))
	return before


# ---------------------------------------------------------------------------------------------- time entries
def validate_time_entry(doc):
	_locked(doc, _("time entry"))
	if doc.flags.billing:
		return
	if not doc.timekeeper:
		doc.timekeeper = timekeeper_for_user()
	if not doc.timekeeper:
		frappe.throw(_("Choose the timekeeper: your login has no Legal Timekeeper record."))
	keeper = frappe.get_cached_doc("Legal Timekeeper", doc.timekeeper)
	if not keeper.is_active:
		frappe.throw(_("{0} is not an active timekeeper.").format(keeper.full_name))
	if keeper.user != frappe.session.user and not can_manage_billing() and not frappe.flags.in_legal_demo:
		frappe.throw(_("You can only record your own time."), frappe.PermissionError)
	matter = frappe.get_doc("Legal Matter", doc.matter)
	if matter.status != "Open":
		frappe.throw(
			_("Time can only be recorded on an open matter ({0} is {1}).").format(
				matter.matter_title, _(matter.status)
			)
		)
	settings = get_settings()
	today, day = getdate(nowdate()), getdate(doc.entry_date)
	if day > today and not cint(settings.allow_future_time):
		frappe.throw(_("Time cannot be recorded for a future date."))
	lock = cint(settings.lock_time_after_days)
	if lock and (today - day).days > lock and not can_manage_billing():
		frappe.throw(_("Time older than {0} days is locked. Ask accounts to record it.").format(lock))
	hours = flt(doc.hours)
	limit = flt(settings.max_hours_per_day) or 24
	if hours <= 0 or hours > limit:
		frappe.throw(_("Hours must be more than 0 and at most {0}.").format(limit))
	others = frappe.db.sql(
		"select coalesce(sum(hours), 0) from `tabLegal Time Entry` where timekeeper = %s and entry_date = %s and name != %s",
		(doc.timekeeper, day, doc.name or ""),
	)[0][0]
	if flt(others) + hours > limit:
		frappe.throw(
			_("{0} would have {1} hours on {2}; the limit is {3}.").format(
				keeper.full_name, round(flt(others) + hours, 2), frappe.format(day, "Date"), limit
			)
		)
	if matter.billing_type in ("Contingency", "Pro Bono"):
		doc.billable = 0
	overrides = {row.timekeeper: row.rate for row in matter.rate_overrides}
	doc.rate, _source = calc.resolve_rate(
		doc.timekeeper, keeper.standard_rate, matter.default_rate, overrides, settings.default_hourly_rate
	)
	increment, method = billing_rules()
	doc.billable_hours, doc.amount = calc.entry_value(hours, doc.billable, doc.rate, increment, method)
	doc.standard_value = calc.money(
		doc.billable_hours * flt(keeper.standard_rate or settings.default_hourly_rate)
	)
	if doc.status != "Written Off":
		doc.write_off_reason = None


def work_changed(doc):
	update_matter_totals(doc.matter)
	if doc.doctype == TIME:
		time_changed(doc.timekeeper)


def before_work_trash(doc):
	if doc.status == "Billed":
		frappe.throw(_("Billed work cannot be deleted. Cancel invoice {0} first.").format(doc.invoice))


# ---------------------------------------------------------------------------------------------- expenses
def validate_expense(doc):
	_locked(doc, _("expense"))
	if doc.flags.billing:
		return
	status = frappe.db.get_value("Legal Matter", doc.matter, "status")
	if status not in ("Open", "On Hold"):
		frappe.throw(_("Expenses can only be recorded on an open matter."))
	kind = frappe.get_cached_doc("Legal Expense Type", doc.expense_type)
	if doc.is_new():
		if not flt(doc.unit_cost):
			doc.unit_cost = kind.default_unit_cost
		if not flt(doc.markup_percent):
			doc.markup_percent = kind.markup_percent
	if flt(doc.quantity) <= 0 or flt(doc.unit_cost) < 0:
		frappe.throw(_("Enter a quantity and a unit cost."))
	doc.incurred_by = doc.incurred_by or timekeeper_for_user()
	doc.cost_amount, doc.amount = calc.expense_amount(doc.quantity, doc.unit_cost, doc.markup_percent)
	if doc.status != "Written Off":
		doc.write_off_reason = None


def write_off_work(doctype: str, names, reason: str) -> int:
	if doctype not in (TIME, EXPENSE):
		frappe.throw(_("Only time entries and expenses can be written off."))
	if not can_manage_billing():
		frappe.throw(_("Only accounts and managing partners can write off work."), frappe.PermissionError)
	if not (reason or "").strip():
		frappe.throw(_("Give a reason."))
	names = json.loads(names) if isinstance(names, str) else names
	matters = set()
	for name in names or []:
		doc = frappe.get_doc(doctype, name)
		if doc.status != "Unbilled":
			continue
		doc.status = "Written Off"
		doc.write_off_reason = reason.strip()[:140]
		doc.flags.billing = True
		doc.save()
		matters.add(doc.matter)
	for matter in matters:
		update_matter_totals(matter)
	return len(names or [])


# ---------------------------------------------------------------------------------------------- unbilled work
def unbilled_work(matter: str, up_to=None) -> dict:
	up_to = getdate(up_to or nowdate())
	time_entries = frappe.get_all(
		TIME,
		filters={"matter": matter, "status": "Unbilled", "billable": 1, "entry_date": ("<=", up_to)},
		fields=[
			"name",
			"entry_date",
			"timekeeper",
			"timekeeper_name",
			"hours",
			"billable_hours",
			"rate",
			"amount",
			"description",
			"activity",
		],
		order_by="entry_date asc, creation asc",
	)
	expenses = frappe.get_all(
		EXPENSE,
		filters={"matter": matter, "status": "Unbilled", "billable": 1, "expense_date": ("<=", up_to)},
		fields=["name", "expense_date", "expense_type", "description", "quantity", "unit_cost", "amount"],
		order_by="expense_date asc, creation asc",
	)
	for row in time_entries:
		row.entry_date = str(row.entry_date)
	for row in expenses:
		row.expense_date = str(row.expense_date)
	return {"time": time_entries, "expenses": expenses}


def unbilled_matters() -> list[dict]:
	"""Matters with unbilled work, for the Billing page (only matters the user may see)."""
	condition = matter_condition("m.name", billing=True)
	rows = frappe.db.sql(
		f"""select m.name, m.matter_title, m.client, m.client_name, m.billing_type, m.responsible_lawyer, m.status,
			coalesce(t.hours, 0) as hours, coalesce(t.amount, 0) as time_amount, t.oldest as time_oldest,
			coalesce(e.amount, 0) as expense_amount, e.oldest as expense_oldest, m.outstanding_amount, m.trust_balance
		from `tabLegal Matter` m
		left join (select matter, sum(billable_hours) as hours, sum(amount) as amount, min(entry_date) as oldest
			from `tabLegal Time Entry` where status = 'Unbilled' and billable = 1 group by matter) t on t.matter = m.name
		left join (select matter, sum(amount) as amount, min(expense_date) as oldest
			from `tabLegal Expense` where status = 'Unbilled' and billable = 1 group by matter) e on e.matter = m.name
		where (coalesce(t.hours, 0) > 0 or coalesce(e.amount, 0) > 0) {"and " + condition if condition else ""}
		order by (coalesce(t.amount, 0) + coalesce(e.amount, 0)) desc""",
		as_dict=True,
	)
	lawyers = {r.name: r.full_name for r in frappe.get_all("Legal Timekeeper", fields=["name", "full_name"])}
	today = getdate(nowdate())
	for row in rows:
		oldest = min([d for d in (row.time_oldest, row.expense_oldest) if d] or [today])
		row.oldest = str(oldest)
		row.age_days = (today - getdate(oldest)).days
		row.total = calc.money(flt(row.time_amount) + flt(row.expense_amount))
		row.lawyer = lawyers.get(row.responsible_lawyer)
	return rows


# ---------------------------------------------------------------------------------------------- invoices
def billed_fees(matter: str, exclude: str | None = None) -> float:
	return flt(
		frappe.db.sql(
			"select coalesce(sum(fees_total), 0) from `tabLegal Invoice` where matter = %s and docstatus = 1 and name != %s",
			(matter, exclude or ""),
		)[0][0]
	)


def billed_fixed_fee(matter: str, exclude: str | None = None) -> float:
	return flt(
		frappe.db.sql(
			"""select coalesce(sum(l.amount), 0) from `tabLegal Invoice Line` l
			join `tabLegal Invoice` i on i.name = l.parent and l.parenttype = 'Legal Invoice'
			where i.matter = %s and i.docstatus = 1 and i.name != %s and l.line_type = 'Fixed Fee'""",
			(matter, exclude or ""),
		)[0][0]
	)


def _as_list(value):
	if value is None:
		return None
	if isinstance(value, str):
		value = json.loads(value) if value.strip().startswith("[") else [v for v in value.split(",") if v]
	return list(value)


def make_invoice(matter: str, up_to=None, time_entries=None, expenses=None, invoice_date=None):
	"""A draft invoice with the matter's unbilled work (or the entries chosen on the Billing page)."""
	require_matter_access(matter, billing=True)
	if not has_any("Legal Lawyer", "Legal Accounts"):
		frappe.throw(_("You are not allowed to prepare invoices."), frappe.PermissionError)
	doc = frappe.get_doc("Legal Matter", matter)
	if doc.status == "Intake":
		frappe.throw(_("Open the matter before billing it."))
	work = unbilled_work(matter, up_to)
	chosen_time, chosen_expenses = _as_list(time_entries), _as_list(expenses)
	if chosen_time is not None:
		work["time"] = [row for row in work["time"] if row.name in chosen_time]
	if chosen_expenses is not None:
		work["expenses"] = [row for row in work["expenses"] if row.name in chosen_expenses]
	client = frappe.db.get_value("Legal Client", doc.client, ["discount_percent"], as_dict=True)
	invoice = frappe.new_doc(INVOICE)
	invoice.update(
		{
			"client": doc.client,
			"matter": matter,
			"invoice_date": getdate(invoice_date or nowdate()),
			"period_to": getdate(up_to or nowdate()),
			"discount_percent": flt(doc.discount_percent) or flt(client.discount_percent),
			"notes": setting("invoice_notes"),
		}
	)
	fixed = doc.billing_type == "Fixed Fee"
	if fixed:
		remaining = calc.fixed_fee_remaining(doc.fixed_fee, billed_fixed_fee(matter))
		if remaining:
			invoice.append(
				"lines",
				{
					"line_type": "Fixed Fee",
					"entry_date": invoice.invoice_date,
					"description": _("Agreed fixed fee: {0}").format(doc.matter_title),
					"amount": remaining,
					"standard_amount": remaining,
				},
			)
	for row in work["time"]:
		amount = 0 if fixed else row.amount
		invoice.append(
			"lines",
			{
				"line_type": "Fee",
				"entry_date": row.entry_date,
				"timekeeper": row.timekeeper,
				"description": row.description,
				"hours": row.billable_hours,
				"rate": 0 if fixed else row.rate,
				"amount": amount,
				"standard_amount": amount,
				"activity": row.activity,
				"reference_doctype": TIME,
				"reference_name": row.name,
			},
		)
	for row in work["expenses"]:
		invoice.append(
			"lines",
			{
				"line_type": "Expense",
				"entry_date": row.expense_date,
				"description": row.description,
				"hours": 0,
				"rate": 0,
				"amount": row.amount,
				"standard_amount": row.amount,
				"expense_type": row.expense_type,
				"reference_doctype": EXPENSE,
				"reference_name": row.name,
			},
		)
	if not invoice.lines:
		frappe.throw(_("There is nothing to bill on this matter."), title=_("Nothing to Bill"))
	dates = [getdate(row.entry_date) for row in invoice.lines if row.entry_date]
	invoice.period_from = min(dates) if dates else invoice.invoice_date
	invoice.insert()
	return invoice


def validate_invoice(doc):
	matter = frappe.db.get_value(
		"Legal Matter", doc.matter, ["client", "billing_type", "fee_cap", "matter_title"], as_dict=True
	)
	if doc.client != matter.client:
		frappe.throw(_("Matter {0} belongs to another client.").format(doc.matter))
	if not doc.due_date:
		terms = cint(frappe.db.get_value("Legal Client", doc.client, "payment_terms_days")) or cint(
			setting("payment_terms_days", 30)
		)
		doc.due_date = add_days(doc.invoice_date, terms)
	if getdate(doc.due_date) < getdate(doc.invoice_date):
		frappe.throw(_("The due date is before the invoice date."))
	seen = set()
	for row in doc.lines:
		if row.reference_name and row.reference_doctype != CAP_MARK:
			key = (row.reference_doctype, row.reference_name)
			if key in seen:
				frappe.throw(_("Row {0}: {1} is on the invoice twice.").format(row.idx, row.reference_name))
			seen.add(key)
			values = frappe.db.get_value(
				row.reference_doctype, row.reference_name, ["status", "invoice", "matter"], as_dict=True
			)
			if not values or values.matter != doc.matter:
				frappe.throw(_("Row {0}: {1} belongs to another matter.").format(row.idx, row.reference_name))
			if values.status != "Unbilled" and values.invoice != doc.name:
				frappe.throw(
					_("Row {0}: {1} is already {2}.").format(row.idx, row.reference_name, _(values.status)),
					title=_("Already Billed"),
				)
		if flt(row.amount) < 0 and row.line_type != "Adjustment":
			frappe.throw(_("Row {0}: only adjustment lines can be negative.").format(row.idx))
		if row.line_type == "Fee" and not row.standard_amount and flt(row.hours) and flt(row.rate):
			row.standard_amount = calc.money(flt(row.hours) * flt(row.rate))
	if matter.billing_type == "Capped Fee":
		_apply_fee_cap(doc, matter)
	rate, on_expenses = tax_rules()
	doc.update(
		calc.invoice_totals(
			[{"line_type": r.line_type, "hours": r.hours, "amount": r.amount} for r in doc.lines],
			doc.discount_percent,
			rate,
			on_expenses,
		)
	)
	time_refs = [r.reference_name for r in doc.lines if r.reference_doctype == TIME and r.reference_name]
	doc.standard_value = (
		calc.money(
			sum(
				flt(v)
				for v in frappe.get_all(TIME, filters={"name": ("in", time_refs)}, pluck="standard_value")
			)
		)
		if time_refs
		else 0
	)
	if doc.docstatus == 0:
		doc.trust_applied = doc.paid_amount = doc.written_off_amount = 0
		doc.outstanding_amount = doc.grand_total
	doc.status = calc.invoice_status(
		doc.docstatus,
		doc.grand_total,
		flt(doc.trust_applied) + flt(doc.paid_amount),
		doc.written_off_amount,
		doc.due_date,
		nowdate(),
	)


def _apply_fee_cap(doc, matter):
	"""Keep exactly one automatic adjustment line that holds the matter to its fee cap."""
	doc.lines = [
		r for r in doc.lines if not (r.line_type == "Adjustment" and r.reference_doctype == CAP_MARK)
	]
	fees_now = sum(flt(r.amount) for r in doc.lines if r.line_type in calc.FEE_LINES)
	adjustment = calc.cap_adjustment(matter.fee_cap, billed_fees(doc.matter, exclude=doc.name), fees_now)
	if adjustment:
		doc.append(
			"lines",
			{
				"line_type": "Adjustment",
				"entry_date": doc.invoice_date,
				"description": _("Fee cap of {0} reached: amount above the cap not charged").format(
					frappe.format(matter.fee_cap, "Currency")
				),
				"amount": adjustment,
				"reference_doctype": CAP_MARK,
				"reference_name": doc.matter,
			},
		)
	for index, row in enumerate(doc.lines, start=1):
		row.idx = index


def on_invoice_submit(doc):
	for row in doc.lines:
		if row.reference_doctype in (TIME, EXPENSE) and row.reference_name:
			frappe.db.set_value(
				row.reference_doctype,
				row.reference_name,
				{"status": "Billed", "invoice": doc.name},
				update_modified=False,
			)
	refresh_invoice(doc.name)


def before_invoice_cancel(doc):
	payment = frappe.db.get_value(PAYMENT, {"invoice": doc.name, "docstatus": 1}, "name")
	if payment:
		frappe.throw(_("Cancel payment {0} first.").format(get_link_to_form(PAYMENT, payment)))
	transfer = frappe.db.get_value("Legal Trust Entry", {"invoice": doc.name, "docstatus": 1}, "name")
	if transfer:
		frappe.throw(
			_("Cancel the trust transfer {0} first.").format(get_link_to_form("Legal Trust Entry", transfer))
		)


def on_invoice_cancel(doc):
	for row in doc.lines:
		if row.reference_doctype in (TIME, EXPENSE) and row.reference_name:
			frappe.db.set_value(
				row.reference_doctype,
				row.reference_name,
				{"status": "Unbilled", "invoice": None},
				update_modified=False,
			)
	doc.db_set("status", "Cancelled", update_modified=False)
	update_matter_totals(doc.matter)


def refresh_invoice(name: str):
	values = frappe.db.get_value(
		INVOICE, name, ["docstatus", "grand_total", "written_off_amount", "due_date", "matter"], as_dict=True
	)
	if not values:
		return
	trust = flt(
		frappe.db.sql(
			"""select coalesce(sum(amount), 0) from `tabLegal Trust Entry`
			where invoice = %s and docstatus = 1 and entry_type = 'Transfer to Invoice'""",
			name,
		)[0][0]
	)
	paid = flt(
		frappe.db.sql(
			"select coalesce(sum(amount), 0) from `tabLegal Payment` where invoice = %s and docstatus = 1",
			name,
		)[0][0]
	)
	outstanding = calc.money(flt(values.grand_total) - trust - paid - flt(values.written_off_amount))
	frappe.db.set_value(
		INVOICE,
		name,
		{
			"trust_applied": calc.money(trust),
			"paid_amount": calc.money(paid),
			"outstanding_amount": outstanding,
			"status": calc.invoice_status(
				values.docstatus,
				values.grand_total,
				trust + paid,
				values.written_off_amount,
				values.due_date,
				nowdate(),
			),
		},
		update_modified=False,
	)
	update_matter_totals(values.matter)


def write_off_invoice(name: str, reason: str):
	if not can_manage_billing():
		frappe.throw(_("Only accounts and managing partners can write off invoices."), frappe.PermissionError)
	doc = frappe.get_doc(INVOICE, name)
	if doc.docstatus != 1 or flt(doc.outstanding_amount) <= 0:
		frappe.throw(_("Only a submitted invoice with something outstanding can be written off."))
	if not (reason or "").strip():
		frappe.throw(_("Give a reason."))
	doc.db_set(
		{
			"written_off_amount": calc.money(flt(doc.written_off_amount) + flt(doc.outstanding_amount)),
			"write_off_reason": reason.strip()[:500],
		}
	)
	refresh_invoice(name)
	return frappe.db.get_value(INVOICE, name, "status")


def refresh_overdue(today=None) -> int:
	"""Daily: invoices past their due date become Overdue; clients get reminders on the configured days."""
	from legal_desk.utils import emails

	today = getdate(today or nowdate())
	days = calc.parse_day_list(setting("invoice_reminder_days"))
	count = 0
	for row in frappe.get_all(
		INVOICE,
		filters={"docstatus": 1, "outstanding_amount": (">", 0), "due_date": ("<", today)},
		fields=["name", "status", "due_date", "reminder_days_sent"],
	):
		if row.status != "Overdue":
			refresh_invoice(row.name)
		overdue = (today - getdate(row.due_date)).days
		due = max([d for d in days if d <= overdue] or [0])
		if due and due > cint(row.reminder_days_sent):
			emails.send_invoice_reminder(frappe.get_doc(INVOICE, row.name), overdue)
			frappe.db.set_value(INVOICE, row.name, "reminder_days_sent", due, update_modified=False)
			count += 1
	return count


def ledes_file(name: str) -> tuple[str, str]:
	"""(file name, LEDES 1998B text) of a submitted invoice."""
	doc = frappe.get_doc(INVOICE, name)
	require_matter_access(doc.matter, billing=True)
	matter = frappe.db.get_value(
		"Legal Matter", doc.matter, ["client_reference", "matter_title"], as_dict=True
	)
	client_code = frappe.db.get_value("Legal Client", doc.client, "client_code")
	keepers = {
		r.name: r
		for r in frappe.get_all(
			"Legal Timekeeper", fields=["name", "full_name", "initials", "classification"]
		)
	}
	activities = {
		r.name: r for r in frappe.get_all("Legal Activity", fields=["name", "activity_code", "task_code"])
	}
	expense_codes = dict(frappe.get_all("Legal Expense Type", fields=["name", "expense_code"], as_list=True))
	lines = []
	for row in doc.lines:
		keeper = keepers.get(row.timekeeper) if row.timekeeper else None
		activity = activities.get(row.activity) if row.activity else None
		lines.append(
			{
				"line_type": row.line_type,
				"hours": row.hours,
				"rate": row.rate,
				"amount": row.amount,
				"entry_date": row.entry_date,
				"description": row.description,
				"task_code": activity.task_code if activity else None,
				"activity_code": activity.activity_code if activity else None,
				"expense_code": expense_codes.get(row.expense_type) if row.expense_type else None,
				"timekeeper_id": keeper.initials if keeper else None,
				"timekeeper_name": keeper.full_name if keeper else None,
				"classification": keeper.classification if keeper else None,
			}
		)
	text = calc.ledes_1998b(
		{
			"invoice_date": doc.invoice_date,
			"invoice_number": doc.name,
			"client_id": client_code or doc.client,
			"matter_id": doc.matter,
			"period_from": doc.period_from,
			"period_to": doc.period_to,
			"description": _("Legal services: {0}").format(matter.matter_title),
			"law_firm_id": setting("firm_id") or setting("firm_name"),
			"client_matter_id": matter.client_reference,
			"discount_amount": doc.discount_amount,
			"discount_percent": doc.discount_percent,
		},
		lines,
	)
	return f"{doc.name}-LEDES1998B.txt", text


# ---------------------------------------------------------------------------------------------- payments
def validate_payment(doc):
	invoice = frappe.db.get_value(INVOICE, doc.invoice, ["client", "docstatus", "matter"], as_dict=True)
	if not invoice or invoice.docstatus != 1:
		frappe.throw(_("Submit the invoice before taking a payment for it."))
	if invoice.client != doc.client:
		frappe.throw(_("Invoice {0} belongs to another client.").format(doc.invoice))
	doc.matter = invoice.matter
	if flt(doc.amount) <= 0:
		frappe.throw(_("The amount must be more than zero."))
	mode = frappe.get_cached_doc("Legal Payment Mode", doc.payment_mode)
	if not mode.is_active:
		frappe.throw(_("Payment mode {0} is not active.").format(doc.payment_mode))
	if mode.requires_reference and not (doc.reference_no or "").strip():
		frappe.throw(_("Enter the reference number for {0} payments.").format(doc.payment_mode))


def before_payment_submit(doc):
	frappe.db.sql("select name from `tabLegal Invoice` where name = %s for update", doc.invoice)
	outstanding = flt(frappe.db.get_value(INVOICE, doc.invoice, "outstanding_amount"))
	throw_problems(
		[("TOO_MUCH", "The invoice only owes {0}.", (calc.money(outstanding),))]
		if calc.money(doc.amount) > calc.money(outstanding) + 0.005
		else [],
		title=_("Overpayment"),
	)


def record_payment(
	invoice: str, amount, payment_mode: str, reference_no: str | None = None, payment_date=None
):
	client = frappe.db.get_value(INVOICE, invoice, "client")
	doc = frappe.get_doc(
		{
			"doctype": PAYMENT,
			"client": client,
			"invoice": invoice,
			"amount": calc.money(amount),
			"payment_mode": payment_mode,
			"reference_no": reference_no,
			"payment_date": payment_date or nowdate(),
		}
	)
	doc.insert()
	doc.submit()
	return doc


# ---------------------------------------------------------------------------------------------- timesheet
def week_start(day=None):
	day = getdate(day or nowdate())
	return add_days(day, -day.weekday())


def timesheet(timekeeper: str | None = None, start=None) -> dict:
	own = timekeeper_for_user()
	timekeeper = timekeeper or own
	if not timekeeper:
		return {"timekeeper": None}
	if timekeeper != own and not can_manage_billing():
		frappe.throw(_("You can only see your own timesheet."), frappe.PermissionError)
	keeper = frappe.get_cached_doc("Legal Timekeeper", timekeeper)
	start = getdate(week_start(start))
	end = add_days(start, 6)
	entries = frappe.get_all(
		TIME,
		filters={"timekeeper": timekeeper, "entry_date": ("between", (start, end))},
		fields=[
			"name",
			"matter",
			"matter_title",
			"entry_date",
			"hours",
			"billable",
			"billable_hours",
			"amount",
			"status",
			"description",
			"activity",
		],
		order_by="entry_date asc, creation asc",
	)
	for row in entries:
		row.entry_date = str(row.entry_date)
	recent = frappe.db.sql(
		"""select m.name, m.matter_title, m.client_name from `tabLegal Matter` m
		where m.status = 'Open' and m.name in (
			select parent from `tabLegal Matter Team` where parenttype = 'Legal Matter' and user = %s)
		order by m.last_activity desc limit 20""",
		keeper.user,
		as_dict=True,
	)
	total = round(sum(flt(r.hours) for r in entries), 2)
	billable = round(sum(flt(r.hours) for r in entries if r.billable), 2)
	return {
		"timekeeper": timekeeper,
		"timekeeper_name": keeper.full_name,
		"is_own": timekeeper == own,
		"start": str(start),
		"end": str(end),
		"entries": entries,
		"recent_matters": recent,
		"total": total,
		"billable": billable,
		"target": calc.target_hours(keeper.annual_target_hours, start, end),
		"activities": frappe.get_all(
			"Legal Activity",
			filters={"is_active": 1},
			fields=["name", "billable_by_default"],
			order_by="name",
		),
	}


def add_time(
	matter: str,
	entry_date,
	hours,
	description: str,
	activity: str | None = None,
	billable: int = 1,
	timekeeper: str | None = None,
):
	doc = frappe.get_doc(
		{
			"doctype": TIME,
			"matter": matter,
			"entry_date": entry_date,
			"hours": flt(hours),
			"description": description,
			"activity": activity,
			"billable": cint(billable),
			"timekeeper": timekeeper or timekeeper_for_user(),
		}
	)
	doc.insert()
	return doc
