app_name = "legal_desk"
app_title = "LegalDesk"
app_publisher = "Usama Abdullah"
app_description = "Law firm practice management on Frappe: matters with per-matter access and ethical walls, conflict of interest checks, hearing calendar with reminders and court-day deadlines, billable time and LEDES invoices, client trust accounting, a versioned document vault and a client portal (ERPNext optional)"
app_email = "uabdullah425@gmail.com"
app_license = "MIT"
required_apps = ["frappe"]

add_to_apps_screen = [
	{
		"name": "legal_desk",
		"logo": "/assets/legal_desk/images/legaldesk-logo.svg",
		"title": "LegalDesk",
		"route": "/desk/legaldesk",
		"has_permission": "legal_desk.utils.permissions.has_app_permission",
	}
]

# Assets
app_include_css = "/assets/legal_desk/css/legal_desk.css"
app_include_js = "/assets/legal_desk/js/legal_desk.js"
web_include_css = "/assets/legal_desk/css/legal_desk_web.css"

# Installation
after_install = "legal_desk.install.after_install"
after_migrate = "legal_desk.install.after_migrate"
before_uninstall = "legal_desk.install.before_uninstall"
before_tests = "legal_desk.install.before_tests"

# Client portal: clients land on their cases after logging in
role_home_page = {"Legal Client": "my-cases"}
portal_menu_items = [{"title": "My Cases", "route": "/my-cases", "role": "Legal Client"}]

calendars = ["Legal Hearing", "Legal Deadline"]

# Matters are need-to-know: team, confidential matters and ethical walls (see utils/permissions.py)
_P = "legal_desk.utils.permissions."
permission_query_conditions = {
	"Legal Matter": _P + "matter_query",
	"Legal Hearing": _P + "hearing_query",
	"Legal Deadline": _P + "deadline_query",
	"Legal Matter Update": _P + "update_query",
	"Legal Document": _P + "document_query",
	"Legal Time Entry": _P + "time_entry_query",
	"Legal Expense": _P + "expense_query",
	"Legal Invoice": _P + "invoice_query",
	"Legal Payment": _P + "payment_query",
	"Legal Trust Entry": _P + "trust_query",
}
has_permission = {
	"Legal Matter": _P + "matter_permission",
	"Legal Hearing": _P + "linked_permission",
	"Legal Deadline": _P + "linked_permission",
	"Legal Matter Update": _P + "linked_permission",
	"Legal Document": _P + "linked_permission",
	"Legal Time Entry": _P + "linked_permission",
	"Legal Expense": _P + "linked_permission",
	"Legal Invoice": _P + "linked_permission",
	"Legal Payment": _P + "linked_permission",
	"Legal Trust Entry": _P + "linked_permission",
}
# clients may read and print their own submitted invoices
has_website_permission = {"Legal Invoice": _P + "invoice_website_permission"}

# Optional ERPNext accounting: a cancelled / deleted Journal Entry frees its payment or trust entry
doc_events = {
	"Journal Entry": {
		"on_cancel": "legal_desk.utils.accounting.on_journal_entry_cancel",
		"on_trash": "legal_desk.utils.accounting.on_journal_entry_trash",
	},
}

scheduler_events = {
	"cron": {
		# each lawyer's diary for the day, first thing in the morning
		"0 7 * * *": ["legal_desk.tasks.morning_digest"],
	},
	"daily": [
		# missed deadlines, hearing and deadline reminders, overdue invoices
		"legal_desk.tasks.daily_maintenance",
	],
}

jinja = {
	"methods": [
		"legal_desk.utils.jinja.firm",
		"legal_desk.utils.jinja.money_in_words",
		"legal_desk.utils.jinja.short_time",
		"legal_desk.utils.jinja.timekeeper_name",
		"legal_desk.utils.jinja.invoice_summary",
		"legal_desk.utils.jinja.matter_people",
		"legal_desk.utils.jinja.matter_activity",
		"legal_desk.utils.jinja.trust_ledger",
		"legal_desk.utils.jinja.activity_codes",
	],
}
