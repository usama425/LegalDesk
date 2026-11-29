// Copyright (c) 2026, Usama Abdullah and contributors
// For license information, please see license.txt

frappe.ui.form.on("Legal Conflict Check", {
	refresh(frm) {
		if (frm.is_new()) {
			frm.set_intro(__("List everyone involved, save, then run the check against all clients and parties of the firm."));
			return;
		}
		const doc = frm.doc;
		const decided = ["Cleared", "Waived", "Declined"].includes(doc.status);
		if (!decided) {
			frm.add_custom_button(__("Run Check"), () => frm.call("run_check").then(() => frm.reload_doc())).addClass("btn-primary");
		}
		if (["Possible Conflict", "No Conflict Found"].includes(doc.status)) {
			const decide = (decision) =>
				frappe.prompt(
					{ fieldname: "notes", fieldtype: "Small Text", label: __("Reasons"), default: doc.decision_notes, reqd: decision !== "Cleared" || doc.hit_count > 0 },
					(v) => frm.call("decide", { decision, notes: v.notes }).then(() => frm.reload_doc()),
					__(decision === "Cleared" ? "Clear the Check" : decision === "Waived" ? "Waive the Conflict" : "Decline the Instruction"),
					__("Confirm")
				);
			frm.add_custom_button(__("Clear"), () => decide("Cleared"), __("Decide"));
			if (doc.hit_count) frm.add_custom_button(__("Waive With Consent"), () => decide("Waived"), __("Decide"));
			frm.add_custom_button(__("Decline"), () => decide("Declined"), __("Decide"));
		}
		if (decided && legal.can()) {
			frm.add_custom_button(__("Reopen"), () => frm.call("reopen").then(() => frm.reload_doc()));
		}
		if (["Cleared", "Waived"].includes(doc.status) && !doc.matter) {
			frm.add_custom_button(__("Create Matter"), () => {
				frappe.prompt(
					[
						{ fieldname: "matter_title", fieldtype: "Data", label: __("Matter Title"), default: doc.prospective_client },
						{ fieldname: "practice_area", fieldtype: "Link", options: "Legal Practice Area", label: __("Practice Area"), reqd: 1, default: doc.practice_area },
						{ fieldname: "responsible_lawyer", fieldtype: "Link", options: "Legal Timekeeper", label: __("Responsible Lawyer"), reqd: 1, get_query: () => ({ filters: { is_active: 1 } }) },
					],
					(v) => frm.call("create_matter", v).then((r) => frappe.set_route("Form", "Legal Matter", r.message)),
					__("Create Matter"),
					__("Create")
				);
			}).addClass("btn-primary");
		}
		if (doc.status !== "Draft") {
			const counts = {};
			(doc.results || []).forEach((r) => (counts[r.conflict_type] = (counts[r.conflict_type] || 0) + 1));
			const parts = Object.entries(counts).map(([type, n]) => `${legal.pill(type)} ${n}`);
			frm.dashboard.add_comment(parts.length ? parts.join(" &nbsp; ") : __("No matches at all."), doc.status === "Possible Conflict" ? "red" : "green", true);
		}
	},
});

frappe.ui.form.on("Legal Conflict Hit", {
	form_render(frm, cdt, cdn) {
		const row = locals[cdt][cdn];
		if (row.conflict_type === "Direct Conflict") frm.fields_dict.results.grid.grid_rows_by_docname[cdn].wrapper.addClass("legal-hit--direct");
	},
});
