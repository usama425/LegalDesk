import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from legal_desk.utils.settings import erpnext_installed

ROLES = (
	("Legal Managing Partner", 1),
	("Legal Lawyer", 1),
	("Legal Staff", 1),
	("Legal Accounts", 1),
	("Legal Client", 0),
)

PRACTICE_AREAS = [
	# name, code, usual billing, colour
	("Litigation", "LIT", "Hourly", "#dc2626"),
	("Corporate and Commercial", "CORP", "Hourly", "#2563eb"),
	("Employment", "EMP", "Hourly", "#0891b2"),
	("Family", "FAM", "Hourly", "#db2777"),
	("Intellectual Property", "IP", "Hourly", "#7c3aed"),
	("Real Estate", "RE", "Fixed Fee", "#16a34a"),
	("Criminal Defence", "CRIM", "Fixed Fee", "#475569"),
	("Arbitration", "ARB", "Capped Fee", "#ea580c"),
	("Personal Injury", "PI", "Contingency", "#ca8a04"),
]

ACTIVITIES = [
	# name, UTBMS activity code, UTBMS task code, billable
	("Case Assessment and Strategy", "A101", "L110", 1),
	("Legal Research", "A102", "L120", 1),
	("Drafting and Revising", "A103", "L210", 1),
	("Reviewing and Analysing", "A104", "L310", 1),
	("Meetings and Calls with the Client", "A106", "L120", 1),
	("Correspondence with the Other Side", "A107", "L160", 1),
	("Settlement and Mediation", "A108", "L160", 1),
	("Court Appearance", "A109", "L450", 1),
	("Travel", "A111", "L450", 1),
	("Transaction Work", "A103", None, 1),
	("File and Document Management", "A110", "L110", 0),
	("Internal Meeting", "A105", None, 0),
]

EXPENSE_TYPES = [
	# name, UTBMS expense code, unit, default unit cost, markup %
	("Photocopying", "E101", "page", 0.15, 0),
	("Online Research", "E106", "search", 0, 0),
	("Courier", "E107", "delivery", 0, 0),
	("Postage", "E108", "item", 0, 0),
	("Local Travel", "E109", "km", 0.5, 0),
	("Court Fees", "E112", "filing", 0, 0),
	("Expert Fees", "E119", "invoice", 0, 0),
	("Mediator Fees", "E121", "session", 0, 0),
	("Translation", "E123", "page", 25, 0),
]

PAYMENT_MODES = [
	("Bank Transfer", "Bank Transfer", 1, 1),
	("Cheque", "Cheque", 1, 2),
	("Card", "Card", 1, 3),
	("Cash", "Cash", 0, 4),
]

DEADLINE_RULES = [
	{
		"rule_name": "Appeal After Judgment",
		"trigger": "Judgment Delivered",
		"deadline_title": "File the notice of appeal (or advise the client not to)",
		"deadline_type": "Appeal",
		"days": 30,
		"count": "Calendar Days",
		"direction": "After",
		"priority": "Critical",
		"description": "Check the court's own rules: some appeal periods are shorter.",
	},
	{
		"rule_name": "Comply With Court Order",
		"trigger": "Order Made",
		"deadline_title": "Comply with the court's order",
		"deadline_type": "Court Filing",
		"days": 14,
		"count": "Calendar Days",
		"direction": "After",
		"priority": "High",
	},
	{
		"rule_name": "Written Submissions Before Hearing",
		"trigger": "Hearing Scheduled",
		"deadline_title": "File written submissions",
		"deadline_type": "Hearing Preparation",
		"days": 7,
		"count": "Court Days",
		"direction": "Before",
		"priority": "High",
		"practice_area": "Litigation",
	},
	{
		"rule_name": "Brief the Client Before Hearing",
		"trigger": "Hearing Scheduled",
		"deadline_title": "Brief the client on the hearing",
		"deadline_type": "Hearing Preparation",
		"days": 2,
		"count": "Court Days",
		"direction": "Before",
		"priority": "Medium",
	},
	{
		"rule_name": "Engagement Letter",
		"trigger": "Matter Opened",
		"deadline_title": "Send the engagement letter",
		"deadline_type": "Internal",
		"days": 3,
		"count": "Calendar Days",
		"direction": "After",
		"priority": "Medium",
	},
	{
		"rule_name": "Limitation Check",
		"trigger": "Matter Opened",
		"deadline_title": "Check limitation periods and record them as deadlines",
		"deadline_type": "Limitation Period",
		"days": 7,
		"count": "Calendar Days",
		"direction": "After",
		"priority": "High",
		"practice_area": "Litigation",
	},
]

TEMPLATES = [
	(
		"Engagement Letter",
		"Correspondence",
		"{{ matter.name }} Engagement Letter",
		"""<p style="text-align:right">{{ today }}</p>
<p><b>{{ client.client_name }}</b><br>{{ (client.address or '') | replace('\\n', '<br>') }}</p>
<p>Dear {{ client.contact_person or client.client_name }},</p>
<h3>Engagement: {{ matter.matter_title }}</h3>
<p>Thank you for instructing {{ firm.firm_name }}. This letter confirms the terms on which we will act for you.</p>
<p><b>Scope of work.</b> {{ matter.description or 'As discussed with you.' }}</p>
<p><b>Who will work on your matter.</b> {{ team | map(attribute='full_name') | join(', ') }}, with the matter led by
{% for member in team if member.role == 'Lead' %}{{ member.full_name }}{% endfor %}.</p>
<p><b>Fees.</b>
{% if matter.billing_type == 'Fixed Fee' %}We will charge a fixed fee of {{ frappe.format(matter.fixed_fee, 'Currency') }}.
{% elif matter.billing_type == 'Capped Fee' %}We charge for the time spent at our hourly rates, up to a cap of {{ frappe.format(matter.fee_cap, 'Currency') }}.
{% elif matter.billing_type == 'Contingency' %}Our fee is {{ matter.contingency_percent }}% of any amount recovered for you.
{% elif matter.billing_type == 'Pro Bono' %}We are acting for you without charge.
{% else %}We charge for the time spent, recorded in units of six minutes, at the hourly rates of the people working on your matter.{% endif %}
Expenses such as court fees are charged at cost.</p>
<p><b>Conflicts.</b> We have checked that we have no conflict of interest in acting for you.</p>
<p>Please sign and return a copy of this letter to confirm your instructions.</p>
<p>Yours sincerely,<br><br>{{ user }}<br>{{ firm.firm_name }}</p>""",
	),
	(
		"Letter Before Action",
		"Correspondence",
		"{{ matter.name }} Letter Before Action",
		"""<p style="text-align:right">{{ today }}</p>
<p><b>{% for party in adverse_parties %}{{ party.party_name }}{% if not loop.last %}, {% endif %}{% endfor %}</b></p>
<p>Dear Sirs,</p>
<h3>{{ matter.matter_title }}</h3>
<p>We act for {{ client.client_name }} in connection with the above matter.</p>
<p>{{ matter.description or '' }}</p>
<p>Unless we receive your proposals to resolve this matter within 14 days of the date of this letter, our client may issue proceedings without further notice.</p>
<p>Yours faithfully,<br><br>{{ firm.firm_name }}</p>""",
	),
	(
		"Hearing Notice to Client",
		"Correspondence",
		"{{ matter.name }} Hearing Notice",
		"""<p style="text-align:right">{{ today }}</p>
<p>Dear {{ client.contact_person or client.client_name }},</p>
<h3>{{ matter.matter_title }}{% if matter.case_number %} ({{ matter.case_number }}){% endif %}</h3>
{% if next_hearing %}
<p>The next hearing is on <b>{{ frappe.format(next_hearing.hearing_date, 'Date') }} at {{ short_time(next_hearing.start_time) }}</b>
before {{ next_hearing.court }}{% if next_hearing.courtroom %}, {{ next_hearing.courtroom }}{% endif %}.</p>
<p>Purpose: {{ next_hearing.agenda or next_hearing.hearing_type }}</p>
{% else %}<p>No hearing is scheduled at the moment. We will let you know as soon as a date is fixed.</p>{% endif %}
<p>Please contact us if you have any questions.</p>
<p>Yours sincerely,<br><br>{{ user }}<br>{{ firm.firm_name }}</p>""",
	),
]


def get_custom_fields() -> dict:
	"""Accounting fields added to LegalDesk's own DocTypes when ERPNext is installed."""

	def account(fieldname, label, after, description=None):
		field = {
			"fieldname": fieldname,
			"fieldtype": "Link",
			"label": label,
			"options": "Account",
			"insert_after": after,
		}
		if description:
			field["description"] = description
		return field

	link = {
		"fieldtype": "Link",
		"options": "Journal Entry",
		"read_only": 1,
		"no_copy": 1,
		"allow_on_submit": 1,
	}
	return {
		"LegalDesk Settings": [
			{
				"fieldname": "accounting_tab",
				"fieldtype": "Tab Break",
				"label": "Accounting",
				"insert_after": "show_trust_on_portal",
			},
			{
				"fieldname": "accounting_section",
				"fieldtype": "Section Break",
				"label": "ERPNext",
				"insert_after": "accounting_tab",
				"description": "Client payments and trust movements become draft Journal Entries for your accountant to review.",
			},
			{
				"fieldname": "post_to_erpnext",
				"fieldtype": "Check",
				"label": "Post to ERPNext",
				"insert_after": "accounting_section",
			},
			{
				"fieldname": "company",
				"fieldtype": "Link",
				"label": "Company",
				"options": "Company",
				"insert_after": "post_to_erpnext",
			},
			{
				"fieldname": "cost_center",
				"fieldtype": "Link",
				"label": "Cost Center",
				"options": "Cost Center",
				"insert_after": "company",
			},
			account(
				"operating_bank_account",
				"Operating Bank Account",
				"cost_center",
				"Receives fees paid from trust.",
			),
			{
				"fieldname": "accounting_column",
				"fieldtype": "Column Break",
				"insert_after": "operating_bank_account",
			},
			account("fee_income_account", "Fee Income Account", "accounting_column"),
			account(
				"expense_recovery_account",
				"Expense Recovery Account",
				"fee_income_account",
				"Expenses recharged to clients. Empty = fee income.",
			),
			account("tax_account", "Tax Account", "expense_recovery_account"),
			{"fieldname": "trust_column", "fieldtype": "Column Break", "insert_after": "tax_account"},
			account(
				"trust_bank_account",
				"Trust Bank Account",
				"trust_column",
				"The separate bank account holding clients' money.",
			),
			account(
				"trust_liability_account",
				"Client Trust Liability Account",
				"trust_bank_account",
				"What the firm owes clients for money it holds.",
			),
		],
		"Legal Payment Mode": [
			account("account", "Account", "requires_reference", "Debited with payments taken this way.")
		],
		"Legal Payment": [
			{"fieldname": "journal_entry", "label": "Journal Entry", "insert_after": "received_by", **link}
		],
		"Legal Trust Entry": [
			{"fieldname": "journal_entry", "label": "Journal Entry", "insert_after": "balance_after", **link}
		],
	}


def sync_custom_fields():
	if erpnext_installed():
		create_custom_fields(get_custom_fields(), update=True)


def after_install():
	create_roles()
	create_masters()
	setup_settings()
	sync_custom_fields()
	frappe.db.commit()
	print(_("LegalDesk installed. Open /desk/legaldesk to get started."))


def after_migrate():
	# ERPNext may be installed after LegalDesk, so (re)apply the accounting fields on every migrate.
	sync_custom_fields()


def before_tests():
	frappe.clear_cache()
	after_install()


def before_uninstall():
	for doctype, fields in get_custom_fields().items():
		for field in fields:
			frappe.db.delete("Custom Field", {"dt": doctype, "fieldname": field["fieldname"]})


def create_roles():
	for role, desk_access in ROLES:
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": desk_access}).insert(
				ignore_permissions=True
			)


def _insert(doctype: str, name: str, values: dict):
	if not frappe.db.exists(doctype, name):
		frappe.get_doc({"doctype": doctype, **values}).insert(ignore_permissions=True)


def create_masters():
	for name, code, billing, colour in PRACTICE_AREAS:
		_insert(
			"Legal Practice Area",
			name,
			{"practice_area": name, "code": code, "default_billing_type": billing, "color": colour},
		)
	for name, activity_code, task_code, billable in ACTIVITIES:
		_insert(
			"Legal Activity",
			name,
			{
				"activity_name": name,
				"activity_code": activity_code,
				"task_code": task_code,
				"billable_by_default": billable,
			},
		)
	for name, code, unit, cost, markup in EXPENSE_TYPES:
		_insert(
			"Legal Expense Type",
			name,
			{
				"expense_type": name,
				"expense_code": code,
				"unit": unit,
				"default_unit_cost": cost,
				"markup_percent": markup,
			},
		)
	for name, mode_type, reference, order in PAYMENT_MODES:
		_insert(
			"Legal Payment Mode",
			name,
			{"mode_name": name, "mode_type": mode_type, "requires_reference": reference, "sort_order": order},
		)
	for rule in DEADLINE_RULES:
		_insert("Legal Deadline Rule", rule["rule_name"], rule)
	for name, category, file_name, body in TEMPLATES:
		_insert(
			"Legal Document Template",
			name,
			{"template_name": name, "category": category, "file_name": file_name, "body": body},
		)


def setup_settings():
	settings = frappe.get_single("LegalDesk Settings")
	for df in settings.meta.fields:
		if (
			df.default
			and df.fieldtype not in ("Section Break", "Column Break", "Tab Break", "Check")
			and settings.get(df.fieldname) in (None, "", 0)
		):
			settings.set(df.fieldname, df.default)
	settings.flags.ignore_mandatory = True
	settings.flags.ignore_permissions = True
	settings.save()
