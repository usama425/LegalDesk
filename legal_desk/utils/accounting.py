"""Optional ERPNext accounting.

With ERPNext installed and "Post to ERPNext" ticked in LegalDesk Settings, each submitted client payment
and each trust movement becomes a draft Journal Entry for the accountant:
- payment: the payment mode's account is debited; fee income, recovered expenses and tax are credited in
  the same proportions as on the invoice
- trust deposit: trust bank debited, client trust liability credited
- transfer from trust to an invoice: trust liability debited and trust bank credited; operating bank
  debited and income (and tax) credited
- refund or payment to a third party: trust liability debited, trust bank credited
Without ERPNext none of this runs: the fields do not exist and the hooks do nothing.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, get_link_to_form

from legal_desk.utils import calculations as calc
from legal_desk.utils.settings import erpnext_installed, get_settings, settings_link


def _require(value, label, where=None):
	if not value:
		frappe.throw(
			_("Set {0} in {1}.").format(
				frappe.bold(_(label)), where or (settings_link() + " (" + _("Accounting tab") + ")")
			),
			title=_("Setup Required"),
		)
	return value


def posting_enabled(doctype: str) -> bool:
	return (
		erpnext_installed()
		and frappe.get_meta(doctype).has_field("journal_entry")
		and bool(cint(get_settings().get("post_to_erpnext")))
	)


def _income_split(invoice: str, amount) -> list[tuple[str, float]]:
	"""Share an amount paid on an invoice between fee income, recovered expenses and tax."""
	settings = get_settings()
	values = frappe.db.get_value(
		"Legal Invoice",
		invoice,
		["fees_total", "discount_amount", "expenses_total", "tax_amount", "grand_total"],
		as_dict=True,
	)
	total = flt(values.grand_total)
	if not total:
		return []
	share = flt(amount) / total
	parts = [
		(
			settings.get("fee_income_account"),
			"Fee Income Account",
			(flt(values.fees_total) - flt(values.discount_amount)) * share,
		),
		(
			settings.get("expense_recovery_account") or settings.get("fee_income_account"),
			"Expense Recovery Account",
			flt(values.expenses_total) * share,
		),
		(settings.get("tax_account"), "Tax Account", flt(values.tax_amount) * share),
	]
	rows = [
		(_require(account, label), calc.money(value)) for account, label, value in parts if calc.money(value)
	]
	difference = calc.money(flt(amount) - sum(v for _a, v in rows))
	if difference and rows:
		rows[0] = (rows[0][0], calc.money(rows[0][1] + difference))
	return rows


def _journal(doc, posting_date, remark, rows) -> str:
	settings = get_settings()
	company = _require(settings.get("company"), "Company")
	cost_center = settings.get("cost_center") or frappe.get_cached_value("Company", company, "cost_center")
	je = frappe.new_doc("Journal Entry")
	je.update(
		{
			"voucher_type": "Journal Entry",
			"company": company,
			"posting_date": posting_date,
			"user_remark": remark,
		}
	)
	for account, debit, credit in rows:
		if debit or credit:
			je.append(
				"accounts",
				{
					"account": account,
					"debit_in_account_currency": calc.money(debit),
					"credit_in_account_currency": calc.money(credit),
					"cost_center": cost_center,
				},
			)
	je.flags.ignore_permissions = True
	je.insert()
	doc.db_set("journal_entry", je.name)
	return je.name


def payment_journal_entry(payment) -> str | None:
	if not posting_enabled("Legal Payment"):
		return None
	account = _require(
		frappe.db.get_value("Legal Payment Mode", payment.payment_mode, "account"),
		_("the account of payment mode {0}").format(payment.payment_mode),
		get_link_to_form("Legal Payment Mode", payment.payment_mode),
	)
	rows = [(account, payment.amount, 0)] + [
		(a, 0, v) for a, v in _income_split(payment.invoice, payment.amount)
	]
	return _journal(
		payment,
		payment.payment_date,
		_("Payment {0} from {1}").format(payment.name, payment.client_name),
		rows,
	)


def trust_journal_entry(entry) -> str | None:
	if not posting_enabled("Legal Trust Entry"):
		return None
	settings = get_settings()
	bank = _require(settings.get("trust_bank_account"), "Trust Bank Account")
	liability = _require(settings.get("trust_liability_account"), "Client Trust Liability Account")
	amount = flt(entry.amount)
	if entry.entry_type == "Deposit":
		rows = [(bank, amount, 0), (liability, 0, amount)]
	elif entry.entry_type == "Transfer to Invoice":
		operating = _require(settings.get("operating_bank_account"), "Operating Bank Account")
		rows = [(liability, amount, 0), (bank, 0, amount), (operating, amount, 0)]
		rows += [(a, 0, v) for a, v in _income_split(entry.invoice, amount)]
	else:
		rows = [(liability, amount, 0), (bank, 0, amount)]
	remark = _("Trust {0}: {1} for {2}").format(_(entry.entry_type).lower(), entry.name, entry.client_name)
	return _journal(entry, entry.entry_date, remark, rows)


def before_cancel(doc):
	"""A draft entry goes with the document; a submitted one must be cancelled by the accountant first."""
	name = doc.get("journal_entry")
	if not name or not frappe.db.exists("Journal Entry", name):
		return
	if frappe.db.get_value("Journal Entry", name, "docstatus") == 1:
		frappe.throw(
			_("Cancel Journal Entry {0} in accounts first.").format(get_link_to_form("Journal Entry", name)),
			title=_("Booked in Accounts"),
		)
	doc.db_set("journal_entry", None)
	frappe.delete_doc("Journal Entry", name, ignore_permissions=True)


def on_journal_entry_cancel(doc, method=None):
	doc.ignore_linked_doctypes = (
		*tuple(doc.get("ignore_linked_doctypes") or ()),
		"Legal Payment",
		"Legal Trust Entry",
	)
	_unlink(doc)


def on_journal_entry_trash(doc, method=None):
	_unlink(doc)


def _unlink(doc):
	for doctype in ("Legal Payment", "Legal Trust Entry"):
		if frappe.db.has_column(doctype, "journal_entry"):
			frappe.db.sql(
				f"update `tab{doctype}` set journal_entry = null where journal_entry = %s", doc.name
			)
