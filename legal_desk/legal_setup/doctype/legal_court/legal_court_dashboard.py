from frappe import _


def get_data():
	return {
		"fieldname": "court",
		"transactions": [{"label": _("Cases"), "items": ["Legal Matter", "Legal Hearing"]}],
	}
