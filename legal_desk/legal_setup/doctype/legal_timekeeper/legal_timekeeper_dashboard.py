from frappe import _


def get_data():
	return {
		"fieldname": "timekeeper",
		"non_standard_fieldnames": {
			"Legal Matter": "responsible_lawyer",
			"Legal Hearing": "appearing_lawyer",
		},
		"transactions": [
			{"label": _("Work"), "items": ["Legal Time Entry", "Legal Matter", "Legal Hearing"]},
		],
	}
