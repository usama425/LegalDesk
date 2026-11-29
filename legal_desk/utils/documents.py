"""Document vault.

Each Legal Document holds one current file plus its earlier versions. Replacing the file keeps the old
one in the version history; every version carries a SHA-256 fingerprint and its size, so the firm can
show a file has not changed since it was stored. A document can be checked out so two people do not
revise it at once. Letters and court papers can be generated from Jinja templates as PDFs, a whole matter
can be downloaded as one ZIP, and clients can upload files from the portal.
"""

import base64
import hashlib
import io
import os
import re
import zipfile

import frappe
from frappe import _
from frappe.utils import cint, flt, now_datetime, nowdate

from legal_desk.utils.notify import notify
from legal_desk.utils.permissions import is_managing_partner, require_matter_access
from legal_desk.utils.settings import get_settings, setting

DOCUMENT = "Legal Document"
CLIENT_EXTENSIONS = {
	"pdf",
	"doc",
	"docx",
	"xls",
	"xlsx",
	"ppt",
	"pptx",
	"odt",
	"ods",
	"rtf",
	"txt",
	"csv",
	"jpg",
	"jpeg",
	"png",
	"heic",
	"zip",
}
MAX_ZIP_BYTES = 200 * 1024 * 1024


def safe_name(name: str, limit: int = 120) -> str:
	name = re.sub(r"[^\w\s.\-()]+", "", name or "", flags=re.UNICODE).strip()
	return re.sub(r"\s+", " ", name)[:limit] or "document"


def _file_doc(file_url: str, attached_to: str | None = None):
	filters = {"file_url": file_url}
	if attached_to:
		named = frappe.db.get_value(
			"File", {**filters, "attached_to_doctype": DOCUMENT, "attached_to_name": attached_to}, "name"
		)
		if named:
			return frappe.get_doc("File", named)
	name = frappe.db.get_value("File", filters, "name")
	return frappe.get_doc("File", name) if name else None


def file_content(file_url: str, attached_to: str | None = None) -> bytes:
	file_doc = _file_doc(file_url, attached_to)
	if not file_doc:
		frappe.throw(_("The file {0} is missing.").format(file_url))
	content = file_doc.get_content()
	return content.encode() if isinstance(content, str) else content


def file_facts(file_url: str, attached_to: str | None = None) -> tuple[str, int, str]:
	"""(file name, size in bytes, SHA-256) of a stored file."""
	file_doc = _file_doc(file_url, attached_to)
	if not file_doc:
		return os.path.basename(file_url or ""), 0, ""
	content = file_doc.get_content()
	content = content.encode() if isinstance(content, str) else content
	return file_doc.file_name, len(content or b""), hashlib.sha256(content or b"").hexdigest()


def validate_document(doc):
	before = doc.get_doc_before_save()
	if doc.confidentiality == "Privileged" and doc.shared_with_client:
		frappe.throw(_("A privileged document cannot be shared with the client."))
	if (
		before
		and before.checked_out_by
		and before.checked_out_by != frappe.session.user
		and not doc.flags.checkout
	):
		if not is_managing_partner():
			frappe.throw(
				_("{0} has checked this document out. Wait until it is checked in.").format(
					before.checked_out_by
				),
				title=_("Checked Out"),
			)
	if not doc.file:
		frappe.throw(_("Attach the file."))
	if not before:
		doc.version = 1
		doc.file_name, doc.file_size, doc.sha256 = file_facts(doc.file, doc.name)
	elif before.file != doc.file:
		doc.append(
			"versions",
			{
				"version": before.version,
				"file": before.file,
				"file_name": before.file_name,
				"sha256": before.sha256,
				"file_size": before.file_size,
				"uploaded_by": before.modified_by,
				"uploaded_on": before.modified,
				"note": (doc.flags.version_note or "")[:140],
			},
		)
		doc.version = cint(before.version) + 1
		doc.file_name, doc.file_size, doc.sha256 = file_facts(doc.file, doc.name)


def new_version(name: str, file_url: str, note: str | None = None):
	doc = frappe.get_doc(DOCUMENT, name)
	require_matter_access(doc.matter)
	doc.check_permission("write")
	if file_url == doc.file:
		frappe.throw(_("Upload a different file for the new version."))
	doc.file = file_url
	doc.flags.version_note = note
	doc.save()
	return doc


def check_out(name: str):
	doc = frappe.get_doc(DOCUMENT, name)
	require_matter_access(doc.matter)
	doc.check_permission("write")
	if doc.checked_out_by and doc.checked_out_by != frappe.session.user:
		frappe.throw(_("{0} has already checked this document out.").format(doc.checked_out_by))
	doc.checked_out_by = frappe.session.user
	doc.checked_out_on = now_datetime()
	doc.flags.checkout = True
	doc.save()
	return doc


def check_in(name: str, file_url: str | None = None, note: str | None = None):
	doc = frappe.get_doc(DOCUMENT, name)
	require_matter_access(doc.matter)
	if doc.checked_out_by and doc.checked_out_by != frappe.session.user and not is_managing_partner():
		frappe.throw(_("Only {0} (or a managing partner) can check it in.").format(doc.checked_out_by))
	if file_url and file_url != doc.file:
		doc.file = file_url
		doc.flags.version_note = note
	doc.checked_out_by = None
	doc.checked_out_on = None
	doc.flags.checkout = True
	doc.save()
	return doc


def _save_file(file_name: str, content: bytes, private: int = 1) -> str:
	file_doc = frappe.get_doc(
		{"doctype": "File", "file_name": file_name, "content": content, "is_private": private}
	)
	file_doc.flags.ignore_permissions = True
	file_doc.insert()
	return file_doc.file_url


def create_document(
	matter: str, title: str, file_name: str, content: bytes, ignore_permissions=False, **values
):
	"""Store bytes as a private file and file them as a Legal Document of the matter."""
	url = _save_file(safe_name(file_name), content)
	doc = frappe.get_doc({"doctype": DOCUMENT, "matter": matter, "title": title, "file": url, **values})
	doc.insert(ignore_permissions=bool(ignore_permissions or frappe.flags.in_legal_demo))
	frappe.db.set_value(
		"File",
		{"file_url": url, "attached_to_name": ("is", "not set")},
		{"attached_to_doctype": DOCUMENT, "attached_to_name": doc.name, "attached_to_field": "file"},
		update_modified=False,
	)
	return doc


# ---------------------------------------------------------------------------------------------- templates
def template_context(matter_name: str) -> dict:
	matter = frappe.get_doc("Legal Matter", matter_name)
	client = frappe.get_doc("Legal Client", matter.client)
	parties = [
		frappe._dict(
			party_name=row.party_name or frappe.db.get_value("Legal Party", row.party, "party_name"),
			role=row.role,
			adverse=row.adverse,
		)
		for row in matter.parties
	]
	next_hearing = frappe.db.get_value(
		"Legal Hearing", {"matter": matter.name, "status": "Scheduled"}, "name", order_by="starts_at asc"
	)
	user = frappe.db.get_value("User", frappe.session.user, "full_name") or frappe.session.user
	return {
		"matter": matter,
		"client": client,
		"firm": get_settings(),
		"parties": parties,
		"adverse_parties": [p for p in parties if p.adverse],
		"team": [frappe._dict(full_name=row.full_name, role=row.team_role) for row in matter.team],
		"court": frappe.get_doc("Legal Court", matter.court) if matter.court else None,
		"next_hearing": frappe.get_doc("Legal Hearing", next_hearing) if next_hearing else None,
		"today": frappe.format(nowdate(), "Date"),
		"user": user,
	}


def generate_from_template(matter: str, template: str):
	"""Render a Document Template for a matter as a PDF (or HTML when no PDF engine is available) and
	file it in the matter's vault."""
	require_matter_access(matter)
	tpl = frappe.get_doc("Legal Document Template", template)
	if not tpl.is_active:
		frappe.throw(_("Template {0} is not active.").format(template))
	context = template_context(matter)
	html = frappe.render_template(tpl.body, context)
	base = frappe.render_template(
		tpl.file_name or "{{ matter.name }} {{ template_name }}", {**context, "template_name": tpl.name}
	)
	page = (
		'<!DOCTYPE html><html><head><meta charset="utf-8"><style>body{font-family:Arial,sans-serif;font-size:12px;'
		"line-height:1.5;color:#111}h1,h2,h3{color:#1e293b}</style></head><body>" + html + "</body></html>"
	)
	try:
		from frappe.utils.pdf import get_pdf

		content, extension = get_pdf(page), "pdf"
	except Exception:
		frappe.log_error(title="LegalDesk: PDF generation failed, saved as HTML")
		content, extension = page.encode(), "html"
	return create_document(
		matter,
		tpl.name,
		f"{safe_name(base)}.{extension}",
		content,
		category=tpl.category,
		template=tpl.name,
		description=_("Generated from template {0}").format(tpl.name),
	)


# ---------------------------------------------------------------------------------------------- downloads and uploads
def matter_zip(matter: str) -> tuple[str, bytes]:
	"""(file name, ZIP bytes) with the current version of every document of a matter and a manifest."""
	require_matter_access(matter)
	docs = frappe.get_all(
		DOCUMENT,
		filters={"matter": matter},
		fields=["name", "title", "file", "file_name", "version", "category", "sha256", "confidentiality"],
		order_by="category asc, title asc",
	)
	if not docs:
		frappe.throw(_("This matter has no documents yet."))
	buffer, total = io.BytesIO(), 0
	manifest = ["document,title,category,version,confidentiality,sha256,path"]
	used = set()
	with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
		for doc in docs:
			content = file_content(doc.file, doc.name)
			total += len(content)
			if total > MAX_ZIP_BYTES:
				frappe.throw(_("The documents are too large for one download (over 200 MB)."))
			extension = os.path.splitext(doc.file_name or doc.file)[1]
			path = f"{safe_name(doc.category)}/{safe_name(doc.title)} v{doc.version}{extension}"
			while path in used:
				path = (
					path.replace(extension, f" ({doc.name}){extension}", 1)
					if extension
					else f"{path} ({doc.name})"
				)
			used.add(path)
			archive.writestr(path, content)
			manifest.append(
				",".join(
					f'"{str(v).replace(chr(34), chr(39))}"'
					for v in (
						doc.name,
						doc.title,
						doc.category,
						doc.version,
						doc.confidentiality,
						doc.sha256,
						path,
					)
				)
			)
		archive.writestr("manifest.csv", "\n".join(manifest) + "\n")
	return f"{matter}-documents.zip", buffer.getvalue()


def client_upload(matter: str, title: str, file_name: str, data: str, user: str | None = None):
	"""A file uploaded by the client from the portal (base64), filed and shared on the matter."""
	settings = get_settings()
	if not cint(settings.allow_client_uploads):
		frappe.throw(_("Uploads are switched off. Please email your documents to your lawyer."))
	extension = (file_name.rsplit(".", 1)[-1] if "." in (file_name or "") else "").lower()
	if extension not in CLIENT_EXTENSIONS:
		frappe.throw(_("This type of file cannot be uploaded ({0}).").format(extension or _("no extension")))
	if "," in (data or "")[:100]:
		data = data.split(",", 1)[1]
	try:
		content = base64.b64decode(data, validate=True)
	except Exception:
		frappe.throw(_("The file could not be read."))
	limit = (cint(settings.max_upload_mb) or 10) * 1024 * 1024
	if not content or len(content) > limit:
		frappe.throw(_("Files can be up to {0} MB.").format(cint(settings.max_upload_mb) or 10))
	doc = create_document(
		matter,
		(title or file_name).strip()[:140],
		file_name,
		content,
		category="Other",
		shared_with_client=1,
		uploaded_by_client=1,
		description=_("Uploaded by {0} on the client portal").format(user or frappe.session.user),
		ignore_permissions=True,
	)
	from legal_desk.utils.diary import team_users

	notify(
		team_users(matter), _("The client uploaded {0}").format(doc.title), doctype=DOCUMENT, name=doc.name
	)
	return doc


def download_response(file_name: str, content: bytes, content_type: str | None = None):
	frappe.local.response.filename = file_name
	frappe.local.response.filecontent = content
	frappe.local.response.type = "download"
	if content_type:
		frappe.local.response.content_type = content_type
