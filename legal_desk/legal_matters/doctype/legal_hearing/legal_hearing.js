// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Legal Hearing", {
	setup(frm) {
		frm.set_query("matter", () => ({ filters: { status: ["in", ["Open", "On Hold"]] } }));
		frm.set_query("appearing_lawyer", () => ({ filters: { is_active: 1 } }));
	},
	matter(frm) {
		if (!frm.doc.matter) return;
		frappe.db.get_value("Legal Matter", frm.doc.matter, ["court", "case_number", "judge", "responsible_lawyer"]).then(({ message }) => {
			if (!frm.doc.court && message.court) frm.set_value("court", message.court);
			if (!frm.doc.case_number) frm.set_value("case_number", message.case_number);
			if (!frm.doc.judge) frm.set_value("judge", message.judge);
			if (!frm.doc.appearing_lawyer) frm.set_value("appearing_lawyer", message.responsible_lawyer);
		});
	},
	refresh(frm) {
		if (frm.is_new()) return;
		const doc = frm.doc;
		if (doc.status === "Scheduled") {
			if (doc.hearing_date <= frappe.datetime.get_today()) {
				frm.add_custom_button(__("Record Outcome"), () => legal.record_outcome_dialog(doc.name, () => frm.reload_doc())).addClass("btn-primary");
			}
			frm.add_custom_button(__("Cancel Hearing"), () => legal.cancel_hearing_dialog(doc.name, () => frm.reload_doc()));
		}
		if (doc.next_hearing) frm.add_custom_button(__("Next Hearing"), () => frappe.set_route("Form", "Legal Hearing", doc.next_hearing));
		frm.add_custom_button(__("Diary"), () => frappe.set_route("legal-diary"));
	},
});
