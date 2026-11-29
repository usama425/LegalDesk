from urllib.parse import quote

import frappe
from frappe import _

from legal_desk.portal_api import cases_overview

no_cache = 1


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=" + quote("/my-cases")
		raise frappe.Redirect
	context.title = _("My Cases")
	context.no_cache = 1
	context.show_sidebar = True
	try:
		context.update(cases_overview())
	except frappe.PermissionError:
		frappe.clear_messages()
		context.portal_off = True
	return context
