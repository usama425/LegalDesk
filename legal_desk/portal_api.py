"""Client portal endpoints (/my-cases, /my-case).

Every endpoint finds the client's matters from the logged-in user (``portal_matters``), never from a
parameter alone, and only ever returns what the firm chose to share: matters shown on the portal, updates
marked for the client, hearing outcomes the lawyer shared, documents marked visible (never privileged
ones) and submitted invoices.
"""

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import cint, escape_html, now_datetime, nowdate

from legal_desk.utils import calculations as calc
from legal_desk.utils import documents
from legal_desk.utils.notify import notify
from legal_desk.utils.permissions import portal_clients, portal_matters, require_portal_matter
from legal_desk.utils.settings import get_settings


def _portal_on():
	if not cint(get_settings().enable_client_portal):
		frappe.throw(_("The client portal is switched off."), frappe.PermissionError)


def cases_overview(user=None) -> dict:
	_portal_on()
	settings = get_settings()
	names = portal_matters(user)
	matters = frappe.get_all(
		"Legal Matter",
		filters={"name": ("in", names or [""])},
		fields=[
			"name",
			"matter_title",
			"client_name",
			"status",
			"stage",
			"practice_area",
			"next_hearing",
			"client_status",
			"responsible_lawyer",
			"outstanding_amount",
			"trust_balance",
			"modified",
		],
		order_by="modified desc",
	)
	lawyers = {r.name: r for r in frappe.get_all("Legal Timekeeper", fields=["name", "full_name", "email"])}
	for row in matters:
		lawyer = lawyers.get(row.responsible_lawyer)
		row.lawyer = lawyer.full_name if lawyer else ""
		row.lawyer_email = lawyer.email if lawyer else ""
	invoices = []
	if cint(settings.show_invoices_on_portal):
		invoices = frappe.get_all(
			"Legal Invoice",
			filters={
				"client": ("in", portal_clients(user) or [""]),
				"docstatus": 1,
				"outstanding_amount": (">", 0),
			},
			fields=[
				"name",
				"matter",
				"matter_title",
				"invoice_date",
				"due_date",
				"grand_total",
				"outstanding_amount",
				"status",
			],
			order_by="due_date asc",
		)
	return {
		"matters": matters,
		"invoices": invoices,
		"show_trust": cint(settings.show_trust_on_portal),
		"owed": calc.money(sum(i.outstanding_amount for i in invoices)),
	}


def case_detail(matter: str) -> dict:
	_portal_on()
	require_portal_matter(matter)
	settings = get_settings()
	doc = frappe.get_doc("Legal Matter", matter)
	lawyer = frappe.db.get_value(
		"Legal Timekeeper", doc.responsible_lawyer, ["full_name", "email", "phone"], as_dict=True
	)
	hearings = frappe.get_all(
		"Legal Hearing",
		filters={"matter": matter, "status": ("!=", "Cancelled")},
		fields=[
			"name",
			"hearing_date",
			"start_time",
			"hearing_type",
			"status",
			"court",
			"courtroom",
			"outcome_type",
			"outcome",
			"share_outcome_with_client",
		],
		order_by="starts_at desc",
	)
	upcoming = [h for h in hearings if h.status == "Scheduled"]
	past = [h for h in hearings if h.status != "Scheduled"]
	for row in hearings:
		row.start_time = calc.short_time(row.start_time)
		if not cint(row.share_outcome_with_client):
			row.outcome = None
			row.outcome_type = None
	updates = frappe.get_all(
		"Legal Matter Update",
		filters={"matter": matter, "visibility": ("in", ("Client", "From Client"))},
		fields=["name", "update_date", "title", "details", "visibility"],
		order_by="update_date desc",
		limit=50,
	)
	shared = frappe.get_all(
		"Legal Document",
		filters={"matter": matter, "shared_with_client": 1, "confidentiality": ("!=", "Privileged")},
		fields=["name", "title", "category", "document_date", "version", "file_size", "uploaded_by_client"],
		order_by="document_date desc, modified desc",
	)
	invoices = (
		frappe.get_all(
			"Legal Invoice",
			filters={"matter": matter, "docstatus": 1},
			fields=["name", "invoice_date", "due_date", "grand_total", "outstanding_amount", "status"],
			order_by="invoice_date desc",
		)
		if cint(settings.show_invoices_on_portal)
		else []
	)
	client_user = frappe.db.get_value(
		"Legal Client User",
		{"parent": doc.client, "parenttype": "Legal Client", "user": frappe.session.user},
		"can_upload",
	)
	return {
		"matter": doc,
		"lawyer": lawyer,
		"upcoming": list(reversed(upcoming)),
		"past": past,
		"updates": updates,
		"documents": shared,
		"invoices": invoices,
		"show_trust": cint(settings.show_trust_on_portal),
		"can_upload": cint(settings.allow_client_uploads) and cint(client_user),
		"max_upload_mb": cint(settings.max_upload_mb) or 10,
	}


@frappe.whitelist()
def download_document(name: str):
	_portal_on()
	doc = frappe.get_doc("Legal Document", name)
	require_portal_matter(doc.matter)
	if not doc.shared_with_client or doc.confidentiality == "Privileged":
		frappe.throw(_("This document is not shared with you."), frappe.PermissionError)
	documents.download_response(
		doc.file_name or documents.safe_name(doc.title), documents.file_content(doc.file, doc.name)
	)


@frappe.whitelist()
def download_invoice(name: str):
	_portal_on()
	invoice = frappe.get_doc("Legal Invoice", name)
	if invoice.docstatus != 1 or invoice.client not in portal_clients():
		frappe.throw(_("This invoice is not available to you."), frappe.PermissionError)
	pdf = frappe.get_print("Legal Invoice", name, "LegalDesk Invoice", as_pdf=True)
	documents.download_response(f"{name}.pdf", pdf, "application/pdf")


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=20, seconds=60 * 60)
def upload_document(matter: str, title: str, file_name: str, data: str):
	_portal_on()
	require_portal_matter(matter)
	client = frappe.db.get_value("Legal Matter", matter, "client")
	if not cint(
		frappe.db.get_value(
			"Legal Client User",
			{"parent": client, "parenttype": "Legal Client", "user": frappe.session.user},
			"can_upload",
		)
	):
		frappe.throw(_("Uploads are not enabled for your login."), frappe.PermissionError)
	doc = documents.client_upload(matter, title, file_name, data, frappe.session.user)
	return {"name": doc.name, "title": doc.title}


@frappe.whitelist(methods=["POST"])
@rate_limit(limit=30, seconds=60 * 60)
def send_message(matter: str, message: str):
	_portal_on()
	require_portal_matter(matter)
	text = (message or "").strip()
	if not text:
		frappe.throw(_("Write a message first."))
	if len(text) > 5000:
		frappe.throw(_("Please keep messages under 5,000 characters."))
	name = frappe.db.get_value("User", frappe.session.user, "full_name") or frappe.session.user
	update = frappe.get_doc(
		{
			"doctype": "Legal Matter Update",
			"matter": matter,
			"title": _("Message from {0}").format(name)[:140],
			"details": escape_html(text).replace("\n", "<br>"),
			"visibility": "From Client",
			"update_date": now_datetime(),
		}
	)
	update.insert(ignore_permissions=True)
	from legal_desk.utils.diary import team_users

	notify(
		team_users(matter),
		_("{0} sent a message on {1}").format(name, matter),
		text[:300],
		"Legal Matter Update",
		update.name,
	)
	return {"name": update.name, "date": str(nowdate())}
