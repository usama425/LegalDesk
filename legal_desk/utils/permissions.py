"""Who sees what.

Matters are need-to-know:
- A lawyer or staff member sees a matter, and everything in it (hearings, deadlines, updates, documents,
  time, expenses, invoices, trust money), when they are on its team or are its responsible or
  originating lawyer. Their own time entries and expenses always stay visible to them.
- Managing partners see every matter except confidential ones they are not on the team of.
- Accounts staff see the billing side (matters, time, expenses, invoices, payments, trust) of every matter.
- A screened user (ethical wall) never sees the matter or anything in it, whatever their role.
- System Managers (and Administrator) see everything, so the site can be administered.
Clients never use the desk: the portal finds their matters from the logged-in user (``portal_clients``).

The same rule is applied twice: as SQL for lists, reports and link searches
(``permission_query_conditions``) and per document (``has_permission``).
"""

import frappe
from frappe import _

MANAGING = {"Legal Managing Partner"}
ACCOUNTS = {"Legal Accounts"}
LAWYERS = {"Legal Lawyer"}
STAFF = {"Legal Staff"}
STAFF_ROLES = MANAGING | ACCOUNTS | LAWYERS | STAFF
CLIENT_ROLE = "Legal Client"
BILLING_DOCTYPES = (
	"Legal Matter",
	"Legal Time Entry",
	"Legal Expense",
	"Legal Invoice",
	"Legal Payment",
	"Legal Trust Entry",
)
OWN_DOCTYPES = ("Legal Time Entry", "Legal Expense")


def roles(user=None) -> set:
	return set(frappe.get_roles(user or frappe.session.user))


def is_admin(user=None) -> bool:
	user = user or frappe.session.user
	return user == "Administrator" or "System Manager" in roles(user)


def is_managing_partner(user=None) -> bool:
	user = user or frappe.session.user
	return is_admin(user) or bool(roles(user) & MANAGING)


def has_any(*wanted, user=None) -> bool:
	user = user or frappe.session.user
	return is_managing_partner(user) or bool(roles(user) & set(wanted))


def require_roles(*wanted, action: str = ""):
	if not has_any(*wanted):
		frappe.throw(_("You are not allowed to {0}.").format(action or _("do this")), frappe.PermissionError)


def has_app_permission() -> bool:
	return frappe.session.user == "Administrator" or bool(roles() & (STAFF_ROLES | {"System Manager"}))


def timekeeper_for_user(user=None) -> str | None:
	user = user or frappe.session.user
	if user in (None, "Guest"):
		return None
	return frappe.db.get_value("Legal Timekeeper", {"user": user, "is_active": 1}, "name")


# ---------------------------------------------------------------------------------------------- matter access
def _team_sql(user_sql: str) -> str:
	return (
		f"select parent from `tabLegal Matter Team` where parenttype = 'Legal Matter' and user = {user_sql} "
		f"union select name from `tabLegal Matter` where responsible_user = {user_sql} or originating_user = {user_sql}"
	)


def matter_condition(column: str, user=None, billing: bool = False) -> str:
	"""SQL that keeps only rows whose matter (``column``) the user may see; "" when they see everything."""
	user = user or frappe.session.user
	if is_admin(user):
		return ""
	user_sql = frappe.db.escape(user)
	user_roles = roles(user)
	walled = (
		f"{column} not in (select parent from `tabLegal Matter Wall` "
		f"where parenttype = 'Legal Matter' and user = {user_sql})"
	)
	if billing and user_roles & ACCOUNTS:
		return walled
	if user_roles & MANAGING:
		visible = (
			f"({column} in (select name from `tabLegal Matter` where coalesce(confidential, 0) = 0) "
			f"or {column} in ({_team_sql(user_sql)}))"
		)
	else:
		visible = f"{column} in ({_team_sql(user_sql)})"
	return f"({visible} and {walled})"


def can_access_matter(matter: str | None, user=None, billing: bool = False) -> bool:
	user = user or frappe.session.user
	if not matter or is_admin(user):
		return True
	info = frappe.db.get_value(
		"Legal Matter", matter, ["confidential", "responsible_user", "originating_user"], as_dict=True
	)
	if not info:
		return True
	if frappe.db.exists("Legal Matter Wall", {"parent": matter, "parenttype": "Legal Matter", "user": user}):
		return False
	if user in (info.responsible_user, info.originating_user) or frappe.db.exists(
		"Legal Matter Team", {"parent": matter, "parenttype": "Legal Matter", "user": user}
	):
		return True
	user_roles = roles(user)
	if billing and user_roles & ACCOUNTS:
		return True
	return bool(user_roles & MANAGING) and not info.confidential


def require_matter_access(matter: str, billing: bool = False):
	if not can_access_matter(matter, billing=billing):
		frappe.throw(_("You do not have access to matter {0}.").format(matter), frappe.PermissionError)


def _linked_condition(doctype: str, user, billing: bool, own: bool) -> str:
	user = user or frappe.session.user
	condition = matter_condition(f"`tab{doctype}`.`matter`", user, billing)
	if condition and own:
		condition = f"({condition} or `tab{doctype}`.`owner` = {frappe.db.escape(user)})"
	return condition


# permission_query_conditions (hooks.py)
def matter_query(user=None, doctype=None):
	return matter_condition("`tabLegal Matter`.`name`", user, billing=True)


def hearing_query(user=None, doctype=None):
	return _linked_condition("Legal Hearing", user, False, False)


def deadline_query(user=None, doctype=None):
	return _linked_condition("Legal Deadline", user, False, False)


def update_query(user=None, doctype=None):
	return _linked_condition("Legal Matter Update", user, False, False)


def document_query(user=None, doctype=None):
	return _linked_condition("Legal Document", user, False, False)


def time_entry_query(user=None, doctype=None):
	return _linked_condition("Legal Time Entry", user, True, True)


def expense_query(user=None, doctype=None):
	return _linked_condition("Legal Expense", user, True, True)


def invoice_query(user=None, doctype=None):
	return _linked_condition("Legal Invoice", user, True, False)


def payment_query(user=None, doctype=None):
	return _linked_condition("Legal Payment", user, True, False)


def trust_query(user=None, doctype=None):
	return _linked_condition("Legal Trust Entry", user, True, False)


# has_permission (hooks.py): controllers can only take permission away, so return True when allowed
def matter_permission(doc, ptype=None, user=None):
	if doc.is_new():
		return True
	return can_access_matter(doc.name, user, billing=True)


def linked_permission(doc, ptype=None, user=None):
	user = user or frappe.session.user
	if doc.is_new() and not doc.get("matter"):
		return True
	if doc.doctype in OWN_DOCTYPES and doc.get("owner") == user:
		return True
	return can_access_matter(doc.get("matter"), user, billing=doc.doctype in BILLING_DOCTYPES)


# ---------------------------------------------------------------------------------------------- client portal
def portal_clients(user=None) -> list[str]:
	"""Legal Clients the logged-in website user may see (a general counsel can act for several companies)."""
	user = user or frappe.session.user
	if user in (None, "Guest"):
		return []
	return frappe.get_all(
		"Legal Client User",
		filters={"user": user, "parenttype": "Legal Client"},
		pluck="parent",
		distinct=True,
	)


def portal_matters(user=None) -> list[str]:
	clients = portal_clients(user)
	if not clients:
		return []
	return frappe.get_all(
		"Legal Matter",
		filters={"client": ("in", clients), "show_on_portal": 1, "status": ("!=", "Intake")},
		pluck="name",
		ignore_permissions=True,
	)


def require_portal_matter(matter: str) -> str:
	if not matter or matter not in portal_matters():
		frappe.throw(_("This matter is not available to you."), frappe.PermissionError)
	return matter


def invoice_website_permission(doc, ptype=None, user=None, verbose=False):
	"""Clients may read and print their own submitted invoices (used by /printview and portal downloads)."""
	from frappe.utils import cint

	from legal_desk.utils.settings import setting

	if ptype not in (None, "read", "print"):
		return False
	return (
		doc.docstatus == 1
		and bool(cint(setting("show_invoices_on_portal", 1)))
		and doc.client in portal_clients(user or frappe.session.user)
	)
