// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.views.calendar["Legal Deadline"] = {
	field_map: { start: "due_date", end: "due_date", id: "name", title: "title", allDay: "all_day" },
	gantt: false,
	order_by: "due_date",
	filters: [
		{ fieldtype: "Link", fieldname: "matter", options: "Legal Matter", label: __("Matter") },
		{ fieldtype: "Link", fieldname: "assigned_to", options: "User", label: __("Assigned To") },
	],
	update_event_method: "legal_desk.api.move_deadline",
	get_events_method: "frappe.desk.calendar.get_events",
};
