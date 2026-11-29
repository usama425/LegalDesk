// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Legal Time Entry", {
	setup(frm) {
		frm.set_query("matter", () => ({ filters: { status: "Open" } }));
		frm.set_query("timekeeper", () => ({ filters: { is_active: 1 } }));
		frm.set_query("activity", () => ({ filters: { is_active: 1 } }));
	},
	onload(frm) {
		if (frm.is_new() && !frm.doc.timekeeper) {
			frappe.db.get_value("Legal Timekeeper", { user: frappe.session.user, is_active: 1 }, "name").then(({ message }) => message && message.name && frm.set_value("timekeeper", message.name));
		}
	},
	activity(frm) {
		if (!frm.doc.activity) return;
		frappe.db.get_value("Legal Activity", frm.doc.activity, "billable_by_default").then(({ message }) => frm.set_value("billable", message.billable_by_default ? 1 : 0));
	},
	matter(frm) {
		if (!frm.doc.matter) return;
		frappe.db.get_value("Legal Matter", frm.doc.matter, "billing_type").then(({ message }) => {
			if (["Contingency", "Pro Bono"].includes(message.billing_type)) frm.set_value("billable", 0);
		});
	},
	refresh(frm) {
		if (frm.doc.status === "Billed") frm.set_intro(__("Billed on {0}: cancel the invoice to change it.", [frm.doc.invoice]));
		if (!frm.is_new() && frm.doc.matter && frm.doc.status === "Unbilled") {
			frm.add_custom_button(__("Start Timer"), () => legal.timer.start(frm.doc.matter, frm.doc.matter_title));
		}
	},
});
