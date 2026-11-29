// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Legal Deadline", {
	setup(frm) {
		frm.set_query("matter", () => ({ filters: { status: ["in", ["Open", "On Hold", "Intake"]] } }));
	},
	refresh(frm) {
		if (frm.is_new()) return;
		if (["Open", "Missed"].includes(frm.doc.status)) {
			frm.add_custom_button(__("Mark Done"), () =>
				frappe.prompt({ fieldname: "notes", fieldtype: "Small Text", label: __("Notes") }, (v) =>
					frappe.xcall("legal_desk.api.complete_deadline", { deadline: frm.doc.name, notes: v.notes || null }).then(() => frm.reload_doc()),
				__("Mark Done"))
			).addClass("btn-primary");
		} else if (["Done", "Cancelled"].includes(frm.doc.status)) {
			frm.add_custom_button(__("Reopen"), () => frappe.xcall("legal_desk.api.reopen_deadline", { deadline: frm.doc.name }).then(() => frm.reload_doc()));
		}
		const days = frappe.datetime.get_day_diff(frm.doc.due_date, frappe.datetime.get_today());
		if (frm.doc.status === "Open") {
			frm.dashboard.add_comment(days < 0 ? __("{0} days overdue", [-days]) : days === 0 ? __("Due today") : __("Due in {0} days", [days]), days <= 1 ? "red" : days <= 7 ? "orange" : "blue", true);
		}
	},
});
