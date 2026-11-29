// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.views.calendar["Legal Hearing"] = {
	field_map: { start: "starts_at", end: "ends_at", id: "name", title: "title", color: "color" },
	gantt: false,
	order_by: "starts_at",
	filters: [
		{ fieldtype: "Link", fieldname: "court", options: "Legal Court", label: __("Court") },
		{ fieldtype: "Link", fieldname: "appearing_lawyer", options: "Legal Timekeeper", label: __("Lawyer") },
		{ fieldtype: "Link", fieldname: "matter", options: "Legal Matter", label: __("Matter") },
	],
	update_event_method: "legal_desk.api.move_hearing",
	get_events_method: "frappe.desk.calendar.get_events",
};
