from frappe import _


def get_data():
	return {
		"fieldname": "invoice",
		"transactions": [
			{"label": _("Settled By"), "items": ["Legal Payment", "Legal Trust Entry"]},
			{"label": _("Billed Work"), "items": ["Legal Time Entry", "Legal Expense"]},
		],
	}
