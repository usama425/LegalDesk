from frappe import _


def get_data():
	return {
		"fieldname": "party",
		"non_standard_fieldnames": {"Legal Matter": "party"},
		"transactions": [{"label": _("On Matters"), "items": ["Legal Matter"]}],
	}
