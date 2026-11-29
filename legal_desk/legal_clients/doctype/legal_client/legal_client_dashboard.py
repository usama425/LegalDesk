from frappe import _


def get_data():
	return {
		"fieldname": "client",
		"transactions": [
			{"label": _("Matters"), "items": ["Legal Matter", "Legal Conflict Check"]},
			{"label": _("Billing"), "items": ["Legal Invoice", "Legal Payment", "Legal Trust Entry"]},
			{"label": _("Work"), "items": ["Legal Time Entry", "Legal Hearing", "Legal Document"]},
		],
	}
