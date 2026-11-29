from frappe import _


def get_data():
	return {
		"fieldname": "matter",
		"transactions": [
			{"label": _("Diary"), "items": ["Legal Hearing", "Legal Deadline", "Legal Matter Update"]},
			{"label": _("Work"), "items": ["Legal Time Entry", "Legal Expense", "Legal Document"]},
			{"label": _("Billing"), "items": ["Legal Invoice", "Legal Payment", "Legal Trust Entry"]},
		],
	}
