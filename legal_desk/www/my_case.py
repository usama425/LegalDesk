from urllib.parse import quote

import frappe
from frappe import _

from legal_desk.portal_api import case_detail
from legal_desk.utils.documents import CLIENT_EXTENSIONS

no_cache = 1


def size_label(size) -> str:
	size = int(size or 0)
	if size >= 1024 * 1024:
		return f"{size / 1024 / 1024:.1f} MB"
	return f"{max(size // 1024, 1)} KB" if size else ""


def get_context(context):
	matter = frappe.form_dict.matter
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=" + quote(
			f"/my-case?matter={matter or ''}", safe=""
		)
		raise frappe.Redirect
	if not matter:
		frappe.local.flags.redirect_location = "/my-cases"
		raise frappe.Redirect
	context.no_cache = 1
	context.show_sidebar = True
	context.parents = [{"route": "my-cases", "title": _("My Cases")}]
	try:
		context.update(case_detail(matter))
	except frappe.PermissionError:
		frappe.clear_messages()
		context.title = _("Not Available")
		context.not_available = True
		return context
	context.title = context.matter.matter_title
	for row in context.documents:
		row.size_label = size_label(row.file_size)
	context.accept = ",".join(f".{ext}" for ext in sorted(CLIENT_EXTENSIONS))
	return context
