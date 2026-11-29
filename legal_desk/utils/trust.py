"""Client trust money (retainers held for the client).

Every movement is a submitted Legal Trust Entry: deposits add to a matter's trust balance; transfers to an
invoice, refunds and payments to third parties take money out. A matter's trust balance can never go
below zero: the matter row is locked while an entry is submitted, so two transfers cannot both spend the
same money, and a deposit cannot be cancelled once its money has been used.
"""

import frappe
from frappe import _
from frappe.utils import flt, get_link_to_form

from legal_desk.utils import calculations as calc
from legal_desk.utils.messages import throw_problems
from legal_desk.utils.permissions import has_any, require_matter_access

TRUST = "Legal Trust Entry"


def matter_balance(matter: str, exclude: str | None = None) -> float:
	value = frappe.db.sql(
		"""select coalesce(sum(case when entry_type = 'Deposit' then amount else -amount end), 0)
		from `tabLegal Trust Entry` where matter = %s and docstatus = 1 and name != %s""",
		(matter, exclude or ""),
	)
	return calc.money(value[0][0] if value else 0)


def validate_trust_entry(doc):
	matter = frappe.db.get_value("Legal Matter", doc.matter, ["client", "status"], as_dict=True)
	if not matter or matter.client != doc.client:
		frappe.throw(_("Matter {0} belongs to another client.").format(doc.matter))
	if flt(doc.amount) <= 0:
		frappe.throw(_("The amount must be more than zero."))
	if doc.entry_type == "Deposit" and matter.status == "Closed" and doc.is_new():
		frappe.throw(_("The matter is closed."))
	if doc.entry_type == "Transfer to Invoice":
		invoice = (
			frappe.db.get_value("Legal Invoice", doc.invoice, ["matter", "docstatus"], as_dict=True)
			if doc.invoice
			else None
		)
		if not invoice or invoice.docstatus != 1 or invoice.matter != doc.matter:
			frappe.throw(_("Choose a submitted invoice of this matter."))
		doc.payment_mode = None
	else:
		doc.invoice = None
	if doc.payment_mode:
		mode = frappe.get_cached_doc("Legal Payment Mode", doc.payment_mode)
		if mode.requires_reference and not (doc.reference_no or "").strip():
			frappe.throw(_("Enter the reference number for {0}.").format(doc.payment_mode))


def before_trust_submit(doc):
	frappe.db.sql("select name from `tabLegal Matter` where name = %s for update", doc.matter)
	outstanding = None
	if doc.entry_type == "Transfer to Invoice":
		frappe.db.sql("select name from `tabLegal Invoice` where name = %s for update", doc.invoice)
		outstanding = flt(frappe.db.get_value("Legal Invoice", doc.invoice, "outstanding_amount"))
	balance = matter_balance(doc.matter, exclude=doc.name)
	problem = calc.trust_problem(balance, doc.entry_type, doc.amount, outstanding)
	throw_problems([problem] if problem else [], title=_("Trust Money"))
	doc.balance_after = calc.money(balance + calc.trust_effect(doc.entry_type, doc.amount))


def after_trust_change(doc):
	from legal_desk.utils.billing import refresh_invoice
	from legal_desk.utils.matters import update_matter_totals

	if doc.invoice:
		refresh_invoice(doc.invoice)
	update_matter_totals(doc.matter)


def before_trust_cancel(doc):
	if doc.entry_type == "Deposit" and matter_balance(doc.matter, exclude=doc.name) < 0:
		frappe.throw(
			_("This money has already been used. Cancel the later transfers or refunds first."),
			title=_("Trust Money"),
		)


def apply_trust(invoice: str, amount=None):
	"""Pay an invoice from the matter's trust balance (all of it, or ``amount``)."""
	if not has_any("Legal Accounts"):
		frappe.throw(_("Only accounts and managing partners can move trust money."), frappe.PermissionError)
	doc = frappe.get_doc("Legal Invoice", invoice)
	require_matter_access(doc.matter, billing=True)
	if doc.docstatus != 1 or flt(doc.outstanding_amount) <= 0:
		frappe.throw(_("Only a submitted invoice with something outstanding can be paid from trust."))
	balance = matter_balance(doc.matter)
	if balance <= 0:
		frappe.throw(
			_("Nothing is held in trust for {0}.").format(get_link_to_form("Legal Matter", doc.matter))
		)
	amount = calc.money(amount) if flt(amount) else min(balance, flt(doc.outstanding_amount))
	entry = frappe.get_doc(
		{
			"doctype": TRUST,
			"client": doc.client,
			"matter": doc.matter,
			"entry_type": "Transfer to Invoice",
			"invoice": invoice,
			"amount": amount,
			"description": _("Applied to invoice {0}").format(invoice),
		}
	)
	entry.insert()
	entry.submit()
	return entry


def deposit(
	matter: str,
	amount,
	payment_mode: str | None = None,
	reference_no: str | None = None,
	entry_date=None,
	description=None,
):
	client = frappe.db.get_value("Legal Matter", matter, "client")
	entry = frappe.get_doc(
		{
			"doctype": TRUST,
			"client": client,
			"matter": matter,
			"entry_type": "Deposit",
			"amount": calc.money(amount),
			"payment_mode": payment_mode,
			"reference_no": reference_no,
			"entry_date": entry_date,
			"description": description or _("Retainer received"),
		}
	)
	entry.insert()
	entry.submit()
	return entry


def client_ledger(client: str) -> list[dict]:
	"""Every submitted trust movement of a client, oldest first, with a running balance per matter."""
	rows = frappe.get_all(
		TRUST,
		filters={"client": client, "docstatus": 1},
		fields=[
			"name",
			"entry_date",
			"matter",
			"matter_title",
			"entry_type",
			"amount",
			"invoice",
			"reference_no",
			"description",
		],
		order_by="entry_date asc, creation asc",
	)
	balances = {}
	for row in rows:
		effect = calc.trust_effect(row.entry_type, row.amount)
		balances[row.matter] = calc.money(balances.get(row.matter, 0) + effect)
		row.deposit = row.amount if effect > 0 else 0
		row.withdrawal = row.amount if effect < 0 else 0
		row.balance = balances[row.matter]
	return rows
